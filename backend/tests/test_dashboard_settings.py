import asyncio
import secrets
from datetime import date, datetime, timezone
from decimal import Decimal

import httpx
import pytest
from sqlalchemy.orm import Session

from app.database import get_db
from app.main import app
from app.models import (AuditEvent, Bom, BomItem, Membership, PurchaseOrder, PurchaseOrderItem, Quotation,
                        QuotationItem, RiskAssessment, Supplier, User, Workspace)
from app.services.auth_service import hash_password

ORIGIN = "http://127.0.0.1:5173"
STAMP = datetime(2026, 6, 1, tzinfo=timezone.utc)


@pytest.fixture(scope="session")
def settings_password():
    password = secrets.token_urlsafe(24)
    return password, hash_password(password)


@pytest.fixture
def dashboard_data(test_engine, settings_password):
    with Session(test_engine) as db:
        home, other, empty = [Workspace(name=n) for n in ("Demo Home", "Private Demo", "Empty Demo")]
        db.add_all([home, other, empty])
        db.flush()
        users = []
        for role in ("admin", "buyer", "viewer"):
            user = User(name=f"Demo {role}", email=f"{role}@procureai.example", password_hash=settings_password[1])
            db.add(user)
            db.flush()
            db.add(Membership(user_id=user.id, workspace_id=home.id, role=role))
            users.append(user.id)
        db.add(Membership(user_id=users[0], workspace_id=empty.id, role="admin"))
        suppliers = []
        for workspace, name, status in [(home, "Atlas Demo", "active"), (home, "Northstar Demo", "active"),
                (home, "Cobalt Demo", "inactive"), (other, "Private Demo", "active")]:
            s = Supplier(workspace_id=workspace.id, name=name, category="Parts", status=status)
            db.add(s)
            db.flush()
            suppliers.append(s.id)
        bom = Bom(workspace_id=home.id, created_by=users[0], name="Demo BOM")
        db.add(bom)
        db.flush()
        db.add_all([BomItem(bom_id=bom.id, name="Bracket", quantity=1), BomItem(bom_id=bom.id, name="Bolt", quantity=2)])
        quotes = []
        for i, (workspace, supplier, status) in enumerate([(home, suppliers[0], "accepted"),
                (home, suppliers[1], "accepted"), (home, suppliers[0], "accepted"),
                (home, suppliers[1], "received"), (other, suppliers[3], "draft")]):
            q = Quotation(workspace_id=workspace.id, supplier_id=supplier, reference=f"QT-D-{i}",
                          date=date(2026, 6, 1), status=status, created_at=STAMP)
            db.add(q)
            db.flush()
            db.add(QuotationItem(quotation_id=q.id, description="Demo", quantity=1, unit_price_minor=50))
            quotes.append(q.id)
        for i, (supplier, status, currency, lines) in enumerate([
                (suppliers[0], "received", "USD", [("1.005", 100), ("2.5", 199)]),
                (suppliers[1], "cancelled", "EUR", [("2", 100)]),
                (suppliers[0], "pending_approval", "USD", [("1", 50)])]):
            order = PurchaseOrder(workspace_id=home.id, supplier_id=supplier, quotation_id=quotes[i],
                                  reference=f"PO-D-{i}", date=date(2026, 6, 1), status=status, currency=currency, created_at=STAMP)
            db.add(order)
            db.flush()
            for quantity, price in lines:
                db.add(PurchaseOrderItem(purchase_order_id=order.id, description="Demo", quantity=Decimal(quantity), unit_price_minor=price))
        for supplier, level, stamp in [(suppliers[0], "high", STAMP),
                (suppliers[0], "medium", datetime(2026, 6, 2, tzinfo=timezone.utc)), (suppliers[1], "low", STAMP),
                (suppliers[3], "high", STAMP)]:
            db.add(RiskAssessment(supplier_id=supplier, rule_code="demo", level=level, reason="Demo", assessed_at=stamp))
        db.add(AuditEvent(workspace_id=home.id, user_id=users[0], action="status:approved->ordered",
                          entity_type="purchase_order", entity_id="1", created_at=STAMP))
        db.commit()
        return home.id, other.id, empty.id


@pytest.fixture
def settings_clients(test_engine, settings_password):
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
                    "email": f"{role}@procureai.example", "password": settings_password[0]})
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


def test_dashboard_database_counts_totals_and_activity(settings_clients, dashboard_data):
    home, other, empty = dashboard_data
    client = settings_clients("viewer")
    params = {"workspace_id": home}
    response = client.request("GET", "/api/v1/dashboard/summary", params=params)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["suppliers"] == {"total": 3, "active": 2, "inactive": 1}
    assert data["boms"] == {"total": 1, "items": 2}
    assert data["quotations_by_status"]["accepted"] == 3 and data["quotations_by_status"]["received"] == 1
    assert data["purchase_orders_by_status"]["received"] == 1
    assert data["purchase_order_value_minor_by_currency"] == {"USD": 649, "EUR": 200}
    assert data["approved_or_later_value_minor_by_currency"] == {"USD": 599}
    assert data["supplier_risks_by_level"] == {"low": 1, "medium": 1, "high": 0, "unknown": 1}
    assert len(data["recent_quotations"]) == 4 and len(data["recent_purchase_orders"]) == 3
    activity = client.request("GET", "/api/v1/dashboard/activity", params={**params, "limit": 100}).json()["items"]
    assert {a["type"] for a in activity} == {"quotation", "purchase_order", "risk_assessment"}
    assert any(a["action"] == "status:approved->ordered" for a in activity)
    assert len(client.request("GET", "/api/v1/dashboard/activity", params={**params, "limit": 2}).json()["items"]) == 2
    assert client.request("GET", "/api/v1/dashboard/summary", params={"workspace_id": other}).status_code == 404
    assert client.request("GET", "/api/v1/dashboard/activity", params={"workspace_id": other}).status_code == 404
    assert client.request("GET", "/api/v1/dashboard/activity", params={**params, "limit": 0}).status_code == 422
    admin = settings_clients("admin")
    blank = admin.request("GET", "/api/v1/dashboard/summary", params={"workspace_id": empty}).json()
    assert blank["suppliers"]["total"] == 0 and blank["purchase_order_value_minor_by_currency"] == {}
    assert sum(blank["supplier_risks_by_level"].values()) == 0
    assert admin.request("GET", "/api/v1/dashboard/activity", params={"workspace_id": empty}).json()["items"] == []


def test_profile_and_workspace_settings(settings_clients, dashboard_data):
    home, other, _ = dashboard_data
    viewer, admin, buyer = (settings_clients(role) for role in ("viewer", "admin", "buyer"))
    profile = viewer.request("GET", "/api/v1/settings/profile").json()
    assert set(profile) == {"id", "name", "email"}
    changed = viewer.request("PATCH", "/api/v1/settings/profile", json={"name": "  Demo Viewer  "})
    assert changed.status_code == 200 and changed.json()["name"] == "Demo Viewer"
    assert viewer.request("GET", "/api/v1/settings/profile").json()["name"] == "Demo Viewer"
    params = {"workspace_id": home}
    assert viewer.request("GET", "/api/v1/settings/workspace", params=params).json()["role"] == "viewer"
    for client in (viewer, buyer):
        assert client.request("PATCH", "/api/v1/settings/workspace", params=params, json={"name": "No"}).status_code == 403
    updated = admin.request("PATCH", "/api/v1/settings/workspace", params=params, json={"name": "Demo Renamed"})
    assert updated.status_code == 200 and updated.json()["name"] == "Demo Renamed"
    assert viewer.request("GET", "/api/v1/settings/workspace", params=params).json()["name"] == "Demo Renamed"
    assert admin.request("PATCH", "/api/v1/settings/workspace", params={"workspace_id": other}, json={"name": "No"}).status_code == 404
    assert viewer.request("PATCH", "/api/v1/settings/profile", headers={"Origin": ORIGIN}, json={"name": "No"}).status_code == 403


def test_invalid_and_unauthenticated_requests(settings_clients, dashboard_data):
    home, _, _ = dashboard_data
    admin = settings_clients("admin")
    for payload in ({}, {"name": " "}, {"name": "x" * 161}, {"name": None}, {"name": "Demo", "password": "secret-sentinel"}):
        for path, params in [("/api/v1/settings/profile", {}), ("/api/v1/settings/workspace", {"workspace_id": home})]:
            response = admin.request("PATCH", path, params=params, json=payload)
            assert response.status_code == 422 and "secret-sentinel" not in response.text
    anonymous = settings_clients()
    assert anonymous.request("GET", "/api/v1/settings/profile").status_code == 401
    assert anonymous.request("GET", "/api/v1/dashboard/summary", params={"workspace_id": home}).status_code == 401


@pytest.mark.parametrize("role", ["admin", "buyer", "viewer"])
def test_dashboard_read_permissions_and_isolation(role, settings_clients, dashboard_data):
    home, other, _ = dashboard_data
    client = settings_clients(role)
    for endpoint in ("/api/v1/dashboard/summary", "/api/v1/dashboard/activity"):
        assert client.request("GET", endpoint, params={"workspace_id": home}).status_code == 200
        assert client.request("GET", endpoint, params={"workspace_id": other}).status_code == 404


@pytest.mark.parametrize("role", ["admin", "buyer", "viewer"])
def test_each_role_can_update_only_its_own_profile(role, settings_clients, dashboard_data):
    client = settings_clients(role)
    original = client.request("GET", "/api/v1/settings/profile").json()
    response = client.request("PATCH", "/api/v1/settings/profile", json={"name": "  Updated Demo  "})
    assert response.status_code == 200
    assert response.json() == {"id": original["id"], "name": "Updated Demo", "email": original["email"]}
    assert client.request("PATCH", "/api/v1/settings/profile", json={"name": "Demo", "email": "other@example.test"}).status_code == 422
    assert client.request("PATCH", "/api/v1/settings/profile", json={"name": " "}).status_code == 422
