import asyncio
import secrets
from datetime import date, datetime, timezone
from decimal import Decimal

import httpx
import pytest
from sqlalchemy.orm import Session

from app.database import get_db
from app.main import app
from app.models import Membership, PurchaseOrder, PurchaseOrderItem, Quotation, QuotationItem, RiskAssessment, Supplier, User, Workspace
from app.services.auth_service import hash_password

URL = "/api/v1/suppliers"
ORIGIN = "http://127.0.0.1:5173"


@pytest.fixture(scope="session")
def comparison_password():
    password = secrets.token_urlsafe(24)
    return password, hash_password(password)


@pytest.fixture
def comparison_data(test_engine, comparison_password):
    with Session(test_engine) as db:
        home, other = Workspace(name="Demo Comparison"), Workspace(name="Private Comparison")
        db.add_all([home, other])
        db.flush()
        for role in ("admin", "buyer", "viewer"):
            user = User(name=f"Demo {role}", email=f"{role}@procureai.example", password_hash=comparison_password[1])
            db.add(user)
            db.flush()
            db.add(Membership(user_id=user.id, workspace_id=home.id, role=role))
        suppliers = []
        for name, lead, score, workspace in [("Atlas Demo", 9, 80, home), ("Northstar Demo", 19, 100, home),
                ("Meridian Demo", None, None, home), ("Summit Demo", None, None, home),
                ("Cobalt Demo", None, None, home), ("Private Demo", 1, 99, other)]:
            supplier = Supplier(workspace_id=workspace.id, name=name, category="Parts", lead_days=lead, score=score)
            db.add(supplier)
            db.flush()
            suppliers.append(supplier)
        quotes = []
        for index, (supplier_index, description, quantity, unit, currency, price) in enumerate([
            (0, "Bracket", "2", "pcs", "USD", 100), (1, "Bracket", "2", "pcs", "USD", 200),
            (2, "Bracket", "3", "pcs", "USD", 50), (3, "Bracket", "2", "pcs", "EUR", 30),
            (5, "Bracket", "2", "pcs", "USD", 1),
        ]):
            s = suppliers[supplier_index]
            quote = Quotation(workspace_id=s.workspace_id, supplier_id=s.id, reference=f"QT-C-{index}",
                              date=date(2026, 1, 1), status="accepted", currency=currency)
            db.add(quote)
            db.flush()
            db.add(QuotationItem(quotation_id=quote.id, description=description, quantity=Decimal(quantity),
                                 unit=unit, unit_price_minor=price))
            quotes.append(quote)
        for supplier, level in [(suppliers[0], "low"), (suppliers[1], "high"), (suppliers[2], "unknown")]:
            db.add(RiskAssessment(supplier_id=supplier.id, rule_code="demo", level=level, reason="Demo assessment"))
        order = PurchaseOrder(workspace_id=home.id, supplier_id=suppliers[0].id, quotation_id=quotes[0].id,
                              reference="PO-DEMO", date=date(2026, 1, 2), status="received", currency="USD")
        db.add(order)
        db.flush()
        db.add(PurchaseOrderItem(purchase_order_id=order.id, description="Bracket", quantity=3, unit_price_minor=125))
        db.commit()
        return home.id, other.id, [s.id for s in suppliers], [q.id for q in quotes]


@pytest.fixture
def comparison_clients(test_engine, comparison_password):
    def override_db():
        with Session(test_engine) as db:
            yield db
    app.dependency_overrides[get_db] = override_db
    clients = []
    class Client:
        def __init__(self, role):
            self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                base_url="http://127.0.0.1:8000", headers={"Origin": ORIGIN})
            if role:
                response = asyncio.run(self.client.post("/api/v1/auth/login", json={
                    "email": f"{role}@procureai.example", "password": comparison_password[0]}))
                assert response.status_code == 200
        def get(self, path, **params):
            return asyncio.run(self.client.get(path, params=params))
    def make(role=None):
        client = Client(role)
        clients.append(client)
        return client
    try:
        yield make
    finally:
        for client in clients:
            asyncio.run(client.client.aclose())
        app.dependency_overrides.pop(get_db, None)


def test_scores_prices_and_history(comparison_clients, comparison_data):
    home, _, ids, quotes = comparison_data
    client = comparison_clients("buyer")
    response = client.get(URL + "/comparison", workspace_id=home, quotation_id=quotes[0])
    assert response.status_code == 200, response.text
    result = response.json()
    rows = {r["supplier_id"]: r for r in result["items"]}
    assert result["method"]["lowest_comparable_price_minor"] == 200
    assert rows[ids[0]]["overall_score"] == "95.00"
    assert rows[ids[1]]["overall_score"] == "59.50"
    assert rows[ids[1]]["components"]["lead_time"]["score"] == "50.00"
    assert rows[ids[1]]["components"]["performance"]["score"] == "100.00"
    assert rows[ids[0]]["historical_spend_minor"] == {"USD": 375}
    assert rows[ids[2]]["price_unavailable_reason"] == "items_or_quantities_or_units_mismatch"
    assert rows[ids[3]]["price_unavailable_reason"] == "currency_mismatch"
    assert rows[ids[2]]["overall_score"] is None and rows[ids[2]]["coverage_percent"] == 0
    assert rows[ids[4]]["price_unavailable_reason"] == "no_eligible_quotation"
    detail = client.get(f"{URL}/{ids[0]}/comparison", workspace_id=home, quotation_id=quotes[0]).json()
    assert detail["supplier"] == rows[ids[0]]


def test_sort_filter_and_missing_anchor(comparison_clients, comparison_data):
    home, _, ids, quotes = comparison_data
    client = comparison_clients("viewer")
    params = dict(workspace_id=home, quotation_id=quotes[0])
    assert client.get(URL + "/comparison", **params, sort="price").json()["items"][0]["supplier_id"] == ids[0]
    assert client.get(URL + "/comparison", **params, sort="performance").json()["items"][0]["supplier_id"] == ids[1]
    assert client.get(URL + "/comparison", **params, sort="lead_time", risk="high").json()["total"] == 1
    assert client.get(URL + "/comparison", **params, q="atlas", category="parts").json()["total"] == 1
    assert client.get(URL + "/comparison", **params, limit=2, offset=2).json()["total"] == 5
    no_anchor = client.get(URL + "/comparison", workspace_id=home).json()
    assert all(r["price"] is None for r in no_anchor["items"])
    atlas = next(r for r in no_anchor["items"] if r["supplier_id"] == ids[0])
    assert atlas["coverage_percent"] == 60 and atlas["overall_score"] == "91.67"
    assert client.get(URL + "/comparison", **params, sort="bad").status_code == 422


@pytest.mark.parametrize("role", ["admin", "buyer", "viewer"])
def test_workspace_access(comparison_clients, comparison_data, role):
    home, other, ids, quotes = comparison_data
    client = comparison_clients(role)
    assert client.get(URL + "/comparison", workspace_id=home).status_code == 200
    assert client.get(URL + "/comparison", workspace_id=other).status_code == 404
    assert client.get(URL + "/comparison", workspace_id=home, quotation_id=quotes[4]).status_code == 404
    assert client.get(f"{URL}/{ids[5]}/comparison", workspace_id=home).status_code == 404
    assert comparison_clients().get(URL + "/comparison", workspace_id=home).status_code == 401


def test_units_and_draft_quotes_are_not_comparable(comparison_clients, comparison_data, test_engine):
    home, _, _, quotes = comparison_data
    with Session(test_engine) as db:
        quote = db.get(Quotation, quotes[1])
        quote.items[0].unit = "box"
        db.get(Quotation, quotes[3]).status = "draft"
        db.commit()
    rows = comparison_clients("buyer").get(URL + "/comparison", workspace_id=home, quotation_id=quotes[0]).json()["items"]
    assert next(r for r in rows if r["name"] == "Northstar Demo")["price"] is None
    assert next(r for r in rows if r["name"] == "Summit Demo")["price_unavailable_reason"] == "no_eligible_quotation"
