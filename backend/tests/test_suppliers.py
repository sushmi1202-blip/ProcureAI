import asyncio
import secrets
from datetime import date

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.main import app
from app.models import (
    Membership, PurchaseOrder, PurchaseOrderItem, Quotation, QuotationItem,
    Supplier, User, Workspace,
)
from app.services.auth_service import hash_password


ORIGIN = "http://127.0.0.1:5173"
SUPPLIERS = "/api/v1/suppliers"


class ApiClient:
    def __init__(self, role, password):
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000", headers={"Origin": ORIGIN},
        )
        self.headers = {}
        if role:
            response = self.request("POST", "/api/v1/auth/login", json={
                "email": f"{role}@procureai.example", "password": password,
            })
            assert response.status_code == 200
            self.headers["X-CSRF-Token"] = response.json()["csrf_token"]

    def request(self, method, path, **kwargs):
        kwargs.setdefault("headers", self.headers)
        return asyncio.run(self.client.request(method, path, **kwargs))

    def close(self):
        asyncio.run(self.client.aclose())


@pytest.fixture(scope="session")
def supplier_credentials():
    password = secrets.token_urlsafe(24)
    return password, hash_password(password)


@pytest.fixture
def supplier_setup(test_engine, supplier_credentials):
    _, hashed = supplier_credentials
    with Session(test_engine) as db:
        workspace = Workspace(name="Demo Supplier Workspace")
        other = Workspace(name="Other Demo Workspace")
        db.add_all([workspace, other])
        db.flush()
        for role in ("admin", "buyer", "viewer"):
            user = User(name=f"Demo {role}", email=f"{role}@procureai.example", password_hash=hashed)
            db.add(user)
            db.flush()
            db.add(Membership(user_id=user.id, workspace_id=workspace.id, role=role))
        suppliers = [
            Supplier(workspace_id=workspace.id, name="Atlas Industrial Co.", category="Steel", score=96, lead_days=12),
            Supplier(workspace_id=workspace.id, name="Northstar Metals", category="Steel", status="inactive"),
            Supplier(workspace_id=workspace.id, name="Demo 100% Parts", category="Parts"),
            Supplier(workspace_id=other.id, name="Private Demo Supplier", category="Steel"),
        ]
        db.add_all(suppliers)
        db.commit()
        return workspace.id, other.id, [s.id for s in suppliers]


@pytest.fixture
def api_clients(test_engine, supplier_credentials):
    def override_db():
        with Session(test_engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    clients = []

    def make(role=None):
        client = ApiClient(role, supplier_credentials[0])
        clients.append(client)
        return client

    try:
        yield make
    finally:
        for client in clients:
            client.close()
        app.dependency_overrides.pop(get_db, None)


def test_create_view_update_and_deactivate(api_clients, supplier_setup):
    workspace, _, _ = supplier_setup
    client = api_clients("admin")
    params = {"workspace_id": workspace}
    response = client.request("POST", SUPPLIERS, params=params, json={
        "name": "  Cobalt Demo Parts  ", "category": "Fasteners", "lead_days": 14, "score": 88,
    })
    assert response.status_code == 201
    created = response.json()
    assert created["name"] == "Cobalt Demo Parts" and created["status"] == "active"
    path = f"{SUPPLIERS}/{created['id']}"
    assert client.request("GET", path, params=params).json() == created
    updated = client.request("PATCH", path, params=params, json={"score": 91, "lead_days": None})
    assert updated.status_code == 200
    assert updated.json()["score"] == 91 and updated.json()["lead_days"] is None
    inactive = client.request("PATCH", path, params=params, json={"status": "inactive"})
    assert inactive.status_code == 200 and inactive.json()["status"] == "inactive"
    assert client.request("GET", path, params=params).status_code == 200
    assert client.request("DELETE", path, params=params).status_code == 405


def test_search_filters_and_pagination(api_clients, supplier_setup):
    workspace, _, _ = supplier_setup
    client = api_clients("viewer")
    params = {"workspace_id": workspace}
    search = client.request("GET", SUPPLIERS, params={**params, "q": "atlas"}).json()
    assert search["total"] == 1 and search["items"][0]["name"] == "Atlas Industrial Co."
    filtered = client.request("GET", SUPPLIERS, params={**params, "category": "steel", "status": "inactive"}).json()
    assert filtered["total"] == 1 and filtered["items"][0]["name"] == "Northstar Metals"
    literal = client.request("GET", SUPPLIERS, params={**params, "q": "%"}).json()
    assert literal["total"] == 1 and literal["items"][0]["name"] == "Demo 100% Parts"
    first = client.request("GET", SUPPLIERS, params={**params, "limit": 2}).json()
    second = client.request("GET", SUPPLIERS, params={**params, "limit": 2, "offset": 2}).json()
    assert first["total"] == second["total"] == 3
    assert len(first["items"]) == 2 and len(second["items"]) == 1
    assert {s["id"] for s in first["items"]}.isdisjoint({s["id"] for s in second["items"]})
    assert client.request("GET", SUPPLIERS, params={**params, "limit": 101}).status_code == 422
    assert client.request("GET", SUPPLIERS, params={**params, "status": "unknown"}).status_code == 422


@pytest.mark.parametrize("role,write_status", [("admin", 201), ("buyer", 403), ("viewer", 403)])
def test_role_permissions(api_clients, supplier_setup, role, write_status):
    workspace, _, ids = supplier_setup
    client = api_clients(role)
    params = {"workspace_id": workspace}
    assert client.request("GET", SUPPLIERS, params=params).status_code == 200
    assert client.request("GET", f"{SUPPLIERS}/{ids[0]}", params=params).status_code == 200
    result = client.request("POST", SUPPLIERS, params=params, json={"name": "Demo New", "category": "Parts"})
    assert result.status_code == write_status
    update = client.request("PATCH", f"{SUPPLIERS}/{ids[0]}", params=params, json={"score": 90})
    assert update.status_code == (200 if role == "admin" else 403)


def test_workspace_isolation_and_csrf(api_clients, supplier_setup):
    workspace, other, ids = supplier_setup
    admin = api_clients("admin")
    anonymous = api_clients()
    assert anonymous.request("GET", SUPPLIERS, params={"workspace_id": workspace}).status_code == 401
    assert admin.request("GET", SUPPLIERS).status_code == 422
    assert admin.request("GET", SUPPLIERS, params={"workspace_id": other}).status_code == 404
    assert admin.request("GET", f"{SUPPLIERS}/{ids[3]}", params={"workspace_id": workspace}).status_code == 404
    assert admin.request("PATCH", f"{SUPPLIERS}/{ids[3]}", params={"workspace_id": workspace}, json={"status": "inactive"}).status_code == 404
    assert admin.request("POST", SUPPLIERS, params={"workspace_id": other}, json={"name": "Demo", "category": "Parts"}).status_code == 404
    assert admin.request("POST", SUPPLIERS, params={"workspace_id": workspace}, headers={"Origin": ORIGIN}, json={"name": "Demo", "category": "Parts"}).status_code == 403


@pytest.mark.parametrize("payload", [
    {"name": " ", "category": "Parts"},
    {"name": "Demo", "category": ""},
    {"name": "Demo", "category": "Parts", "score": 101},
    {"name": "Demo", "category": "Parts", "lead_days": -1},
    {"name": "Demo", "category": "Parts", "status": "deleted"},
    {"name": "Demo", "category": "Parts", "workspace_id": 999},
])
def test_invalid_create_is_rejected(api_clients, supplier_setup, payload):
    workspace, _, _ = supplier_setup
    client = api_clients("admin")
    assert client.request("POST", SUPPLIERS, params={"workspace_id": workspace}, json=payload).status_code == 422


def test_invalid_patch_and_duplicate_names(api_clients, supplier_setup):
    workspace, _, ids = supplier_setup
    client = api_clients("admin")
    params = {"workspace_id": workspace}
    path = f"{SUPPLIERS}/{ids[0]}"
    for payload in ({}, {"name": None}, {"category": None}, {"status": None}, {"score": -1}):
        assert client.request("PATCH", path, params=params, json=payload).status_code == 422
    assert client.request("POST", SUPPLIERS, params=params, json={"name": "atlas industrial co.", "category": "Steel"}).status_code == 409
    assert client.request("PATCH", path, params=params, json={"name": "Northstar Metals"}).status_code == 409


def test_deactivation_preserves_quotation_and_order_history(api_clients, supplier_setup, test_engine):
    workspace, _, ids = supplier_setup
    with Session(test_engine) as db:
        quote = Quotation(
            workspace_id=workspace, supplier_id=ids[0], reference="QT-HISTORY",
            date=date(2026, 6, 1), status="accepted", currency="USD",
        )
        db.add(quote)
        db.flush()
        db.add(QuotationItem(quotation_id=quote.id, description="Demo part", quantity=2, unit_price_minor=500))
        order = PurchaseOrder(
            workspace_id=workspace, supplier_id=ids[0], quotation_id=quote.id,
            reference="PO-HISTORY", date=date(2026, 6, 2), status="approved", currency="USD",
        )
        db.add(order)
        db.flush()
        db.add(PurchaseOrderItem(purchase_order_id=order.id, description="Demo part", quantity=2, unit_price_minor=500))
        db.commit()
    client = api_clients("admin")
    response = client.request("PATCH", f"{SUPPLIERS}/{ids[0]}", params={"workspace_id": workspace}, json={"status": "inactive"})
    assert response.status_code == 200
    with Session(test_engine) as db:
        supplier = db.get(Supplier, ids[0])
        assert supplier.status == "inactive"
        assert supplier.quotations[0].reference == "QT-HISTORY"
        order = db.scalar(select(PurchaseOrder).where(PurchaseOrder.reference == "PO-HISTORY"))
        assert order.supplier_id == supplier.id and len(order.items) == 1
        assert len(supplier.quotations[0].items) == 1
