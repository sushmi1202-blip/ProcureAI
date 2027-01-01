import asyncio
import secrets
from datetime import date
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.main import app
from app.models import Membership, Quotation, RiskAssessment, Supplier, User, Workspace
from app.services.auth_service import hash_password
from app.services.risk_service import evaluate_rules

TODAY = date(2026, 6, 15)
URL = "/api/v1/risks"
ORIGIN = "http://127.0.0.1:5173"


def supplier(days=10, score=95, status="active", category="Parts"):
    return SimpleNamespace(name="Demo", category=category, lead_days=days, score=score, status=status)


def evaluate(s, quotes=(), orders=()):
    level, rules = evaluate_rules(s, quotes, orders, TODAY)
    return level, {r.code: r for r in rules}


@pytest.mark.parametrize("days,score,expected", [(14, 90, "low"), (15, 89, "medium"),
    (30, 75, "medium"), (31, 74, "high"), (0, 0, "high")])
def test_thresholds_and_highest_severity(days, score, expected):
    level, rules = evaluate(supplier(days, score))
    assert level == expected
    assert all(r.explanation for r in rules.values())
    assert evaluate(supplier(days, score, "inactive"))[0] == "high"


def test_missing_data_and_transaction_rules():
    level, rules = evaluate(supplier(None, None, category=None))
    assert level == "unknown" and rules["completeness"].level == "unknown"
    assert rules["lead_time"].evidence["days"] is None
    open_quote = SimpleNamespace(status="received", valid_until=date(2026, 6, 14))
    assert evaluate(supplier(), [open_quote])[0] == "medium"
    open_quote.valid_until = None
    assert evaluate(supplier(), [open_quote])[1]["quotation_validity"].level == "unknown"
    open_quote.valid_until = TODAY
    assert evaluate(supplier(), [open_quote])[1]["quotation_validity"].level == "low"
    for statuses, expected in [(["received"] * 3, "low"),
            (["cancelled", "received", "ordered", "received"], "medium"),
            (["cancelled", "received", "cancelled"], "high"), (["cancelled"], "unknown")]:
        _, rules = evaluate(supplier(), orders=[SimpleNamespace(status=s) for s in statuses])
        assert rules["order_cancellations"].level == expected


@pytest.fixture(scope="session")
def risk_password():
    password = secrets.token_urlsafe(24)
    return password, hash_password(password)


@pytest.fixture
def risk_data(test_engine, risk_password):
    with Session(test_engine) as db:
        home, other = Workspace(name="Demo Risks"), Workspace(name="Private Risks")
        db.add_all([home, other])
        db.flush()
        for role in ("admin", "buyer", "viewer"):
            user = User(name=f"Demo {role}", email=f"{role}@procureai.example", password_hash=risk_password[1])
            db.add(user)
            db.flush()
            db.add(Membership(user_id=user.id, workspace_id=home.id, role=role))
        suppliers = [Supplier(workspace_id=home.id, name="Atlas Demo", category="Parts", lead_days=12, score=95),
                     Supplier(workspace_id=home.id, name="Summit Demo", category="Parts", lead_days=40, score=70),
                     Supplier(workspace_id=other.id, name="Private Demo", category="Parts")]
        db.add_all(suppliers)
        db.commit()
        return home.id, other.id, [s.id for s in suppliers]


@pytest.fixture
def risk_clients(test_engine, risk_password):
    def override_db():
        with Session(test_engine) as db:
            yield db
    app.dependency_overrides[get_db] = override_db
    clients = []
    class Client:
        def __init__(self, role):
            self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                base_url="http://127.0.0.1:8000", headers={"Origin": ORIGIN})
            self.headers = {}
            if role:
                response = self.request("POST", "/api/v1/auth/login", json={
                    "email": f"{role}@procureai.example", "password": risk_password[0]})
                assert response.status_code == 200
                self.headers["X-CSRF-Token"] = response.json()["csrf_token"]
        def request(self, method, path, **kwargs):
            kwargs.setdefault("headers", self.headers)
            return asyncio.run(self.client.request(method, path, **kwargs))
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


def test_store_refresh_filter_and_permissions(risk_clients, risk_data, test_engine):
    home, other, ids = risk_data
    buyer, viewer, admin = (risk_clients(role) for role in ("buyer", "viewer", "admin"))
    params = {"workspace_id": home}
    def assess(client, supplier_id, **kwargs):
        return client.request("POST", URL + "/assess", params=params, json={"supplier_id": supplier_id}, **kwargs)
    low = assess(buyer, ids[0])
    assert low.status_code == 201, low.text
    low = low.json()
    assert low["level"] == "low" and len(low["details"]["rules"]) == 6
    high = assess(admin, ids[1]).json()
    assert high["level"] == "high"
    refreshed = assess(buyer, ids[0]).json()
    assert refreshed["id"] != low["id"]
    assert viewer.request("GET", f"{URL}/{low['id']}", params=params).json() == low
    filtered = viewer.request("GET", URL, params={**params, "supplier_id": ids[0], "level": "low"}).json()
    assert filtered["total"] == 2
    assert viewer.request("GET", URL, params={**params, "level": "high"}).json()["total"] == 1
    assert assess(viewer, ids[0]).status_code == 403
    assert assess(buyer, ids[0], headers={"Origin": ORIGIN}).status_code == 403
    assert assess(buyer, ids[2]).status_code == 404
    assert assess(buyer, 99999).status_code == 404
    assert buyer.request("GET", URL, params={"workspace_id": other}).status_code == 404
    assert buyer.request("GET", f"{URL}/{low['id']}", params={"workspace_id": other}).status_code == 404
    assert risk_clients().request("GET", URL, params=params).status_code == 401
    with Session(test_engine) as db:
        row = db.get(RiskAssessment, low["id"])
        assert row.details["version"] == "rules_v1" and row.details["requested_by"] > 0
        assert len(db.scalars(select(RiskAssessment)).all()) == 3
