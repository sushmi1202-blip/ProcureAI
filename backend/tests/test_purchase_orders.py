import asyncio
import secrets
from datetime import date
from decimal import Decimal

import httpx
import pytest
from alembic import command
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.database import create_database_engine, get_db
from app.main import app
from app.models import AuditEvent, Membership, PurchaseOrder, PurchaseOrderItem, Quotation, QuotationItem, Supplier, User, Workspace
from app.services.auth_service import hash_password

URL = "/api/v1/purchase-orders"
ORIGIN = "http://127.0.0.1:5173"


@pytest.fixture(scope="session")
def order_password():
    password = secrets.token_urlsafe(24)
    return password, hash_password(password)


@pytest.fixture
def order_setup(test_engine, order_password):
    with Session(test_engine) as db:
        home, other = Workspace(name="Demo Orders"), Workspace(name="Private Demo Orders")
        db.add_all([home, other])
        db.flush()
        for role in ("admin", "buyer", "viewer"):
            user = User(name=f"Demo {role}", email=f"{role}@procureai.example", password_hash=order_password[1])
            db.add(user)
            db.flush()
            db.add(Membership(user_id=user.id, workspace_id=home.id, role=role))
        suppliers = [Supplier(workspace_id=w.id, name="Demo Supplier", category="Parts") for w in (home, other)]
        db.add_all(suppliers)
        db.flush()
        quotes = []
        for i, (workspace, supplier, status) in enumerate([
            (home, suppliers[0], "accepted"), (home, suppliers[0], "draft"), (other, suppliers[1], "accepted"),
        ]):
            quote = Quotation(workspace_id=workspace.id, supplier_id=supplier.id, reference=f"QT-DEMO-{i}",
                              date=date(2026, 6, 1), currency="USD", status=status)
            db.add(quote)
            db.flush()
            db.add_all([
                QuotationItem(quotation_id=quote.id, description="Bracket", quantity=Decimal("1.005"), unit_price_minor=100),
                QuotationItem(quotation_id=quote.id, description="Bolt", quantity=Decimal("2.5"), unit_price_minor=199),
            ])
            quotes.append(quote.id)
        db.commit()
        return home.id, other.id, [s.id for s in suppliers], quotes


@pytest.fixture
def order_clients(test_engine, order_password):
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
                    "email": f"{role}@procureai.example", "password": order_password[0],
                })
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


def test_create_snapshot_totals_and_duplicate(order_clients, order_setup, test_engine):
    home, _, suppliers, quotes = order_setup
    client = order_clients("buyer")
    params = {"workspace_id": home}
    response = client.request("POST", URL, params=params, json={"quotation_id": quotes[0]})
    assert response.status_code == 201, response.text
    order = response.json()
    assert order["status"] == "draft" and order["supplier_id"] == suppliers[0]
    assert order["total_minor"] == 599 and [l["line_total_minor"] for l in order["items"]] == [101, 498]
    assert order["reference"].startswith("PO-")
    assert client.request("POST", URL, params=params, json={"quotation_id": quotes[0]}).status_code == 409
    assert client.request("POST", URL, params=params, json={"quotation_id": quotes[1]}).status_code == 409
    path = f"{URL}/{order['id']}"
    assert client.request("GET", path, params=params).json() == order
    assert client.request("GET", URL, params=params).json()["total"] == 1
    with Session(test_engine) as db:
        line = db.scalar(select(QuotationItem).where(QuotationItem.quotation_id == quotes[0]))
        line.unit_price_minor = 999
        db.commit()
    assert client.request("GET", path, params=params).json()["total_minor"] == 599


def test_workflow_permissions_and_audit(order_clients, order_setup, test_engine):
    home, _, _, quotes = order_setup
    buyer, admin, viewer = (order_clients(role) for role in ("buyer", "admin", "viewer"))
    params = {"workspace_id": home}
    assert viewer.request("POST", URL, params=params, json={"quotation_id": quotes[0]}).status_code == 403
    order = buyer.request("POST", URL, params=params, json={"quotation_id": quotes[0]}).json()
    path = f"{URL}/{order['id']}"
    assert buyer.request("PATCH", path, params=params, json={"date": "2026-06-05"}).status_code == 200
    def move(client, status):
        return client.request("POST", path + "/status", params=params, json={"status": status})
    assert move(buyer, "approved").status_code == 409
    assert move(buyer, "pending_approval").status_code == 200
    assert buyer.request("PATCH", path, params=params, json={"date": "2026-06-06"}).status_code == 409
    assert move(buyer, "approved").status_code == 403
    approved = move(admin, "approved")
    assert approved.status_code == 200 and approved.json()["approved_by"] is not None
    assert move(buyer, "ordered").status_code == 200
    assert move(buyer, "partially_received").status_code == 200
    assert move(buyer, "received").status_code == 200
    assert move(admin, "cancelled").status_code == 409
    assert move(viewer, "cancelled").status_code == 403
    with Session(test_engine) as db:
        actions = db.scalars(select(AuditEvent.action).where(AuditEvent.entity_type == "purchase_order",
                              AuditEvent.entity_id == str(order["id"])).order_by(AuditEvent.id)).all()
        assert actions == ["created", "date:" + order["date"] + "->2026-06-05", "status:draft->pending_approval",
                           "status:pending_approval->approved", "status:approved->ordered",
                           "status:ordered->partially_received", "status:partially_received->received"]


def test_references_isolation_and_csrf(order_clients, order_setup):
    home, other, suppliers, quotes = order_setup
    buyer, anonymous = order_clients("buyer"), order_clients()
    params = {"workspace_id": home}
    assert anonymous.request("GET", URL, params=params).status_code == 401
    assert buyer.request("GET", URL, params={"workspace_id": other}).status_code == 404
    for payload, code in [({"quotation_id": 99999}, 404), ({"quotation_id": quotes[2]}, 404),
                          ({"quotation_id": quotes[0], "supplier_id": suppliers[1]}, 422),
                          ({"quotation_id": quotes[0], "items": []}, 422)]:
        assert buyer.request("POST", URL, params=params, json=payload).status_code == code
    assert buyer.request("POST", URL, params=params, headers={"Origin": ORIGIN}, json={"quotation_id": quotes[0]}).status_code == 403
    order = buyer.request("POST", URL, params=params, json={"quotation_id": quotes[0]}).json()
    assert buyer.request("GET", f"{URL}/{order['id']}", params={"workspace_id": other}).status_code == 404
    assert buyer.request("PATCH", f"{URL}/{order['id']}", params=params, json={"unit_price_minor": 1}).status_code == 422


def test_cancellation_requires_admin_after_approval(order_clients, order_setup):
    home, _, _, quotes = order_setup
    buyer, admin = order_clients("buyer"), order_clients("admin")
    params = {"workspace_id": home}
    order = buyer.request("POST", URL, params=params, json={"quotation_id": quotes[0]}).json()
    path = f"{URL}/{order['id']}/status"
    def move(client, status):
        return client.request("POST", path, params=params, json={"status": status})
    assert move(buyer, "pending_approval").status_code == 200
    assert move(admin, "approved").status_code == 200
    assert move(buyer, "cancelled").status_code == 403
    assert move(admin, "cancelled").status_code == 200
    assert move(admin, "ordered").status_code == 409


def test_migration_preserves_existing_order_lines(tmp_path, migration_config):
    engine = create_database_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    try:
        with engine.begin() as connection:
            migration_config.attributes["connection"] = connection
            command.upgrade(migration_config, "2c89a35b1f70")
        with Session(engine) as db:
            workspace = Workspace(name="Demo migration")
            db.add(workspace)
            db.flush()
            supplier = Supplier(workspace_id=workspace.id, name="Demo", category="Parts")
            db.add(supplier)
            db.flush()
            quote = Quotation(workspace_id=workspace.id, supplier_id=supplier.id, reference="QT-MIG", date=date(2026, 1, 1), status="accepted")
            db.add(quote)
            db.flush()
            order = PurchaseOrder(workspace_id=workspace.id, supplier_id=supplier.id, quotation_id=quote.id,
                                  reference="PO-MIG", date=date(2026, 1, 2), status="in_transit")
            db.add(order)
            db.flush()
            db.add(PurchaseOrderItem(purchase_order_id=order.id, description="Demo", quantity=Decimal("2.5"), unit_price_minor=123))
            db.commit()
        with engine.begin() as connection:
            migration_config.attributes["connection"] = connection
            command.upgrade(migration_config, "head")
            assert connection.execute(text("PRAGMA foreign_key_check")).all() == []
        with Session(engine) as db:
            order = db.scalar(select(PurchaseOrder))
            assert order.status == "ordered" and order.items[0].unit_price_minor == 123
    finally:
        migration_config.attributes.pop("connection", None)
        engine.dispose()
