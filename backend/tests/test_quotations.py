import asyncio
import secrets
from datetime import date
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.main import app
from app.models import Bom, BomItem, Membership, Quotation, Supplier, User, Workspace
from app.services.auth_service import hash_password
from app.services.quotation_service import line_total_minor


ORIGIN = "http://127.0.0.1:5173"
URL = "/api/v1/quotations"


@pytest.fixture(scope="session")
def quote_password():
    password = secrets.token_urlsafe(24)
    return password, hash_password(password)


@pytest.fixture
def quote_setup(test_engine, quote_password):
    with Session(test_engine) as db:
        home, other = Workspace(name="Demo Quotes"), Workspace(name="Other Quotes")
        db.add_all([home, other])
        db.flush()
        users = []
        for role in ("admin", "buyer", "viewer"):
            user = User(name=f"Demo {role}", email=f"{role}@procureai.example", password_hash=quote_password[1])
            db.add(user)
            db.flush()
            db.add(Membership(user_id=user.id, workspace_id=home.id, role=role))
            users.append(user.id)
        suppliers = [Supplier(workspace_id=home.id, name="Atlas Demo", category="Parts"),
                     Supplier(workspace_id=other.id, name="Other Demo", category="Parts"),
                     Supplier(workspace_id=home.id, name="Inactive Demo", category="Parts", status="inactive")]
        db.add_all(suppliers)
        boms = [Bom(workspace_id=home.id, created_by=users[0], name="Demo BOM"),
                Bom(workspace_id=other.id, created_by=users[0], name="Other BOM")]
        db.add_all(boms)
        db.flush()
        materials = [BomItem(bom_id=b.id, name="Demo bracket", quantity=Decimal("2")) for b in boms]
        db.add_all(materials)
        db.commit()
        return home.id, other.id, [s.id for s in suppliers], [b.id for b in boms], [m.id for m in materials]


@pytest.fixture
def quote_client(test_engine, quote_password):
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
                    "email": f"{role}@procureai.example", "password": quote_password[0],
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


def sample(setup):
    _, _, suppliers, boms, materials = setup
    return {"reference": "QT-DEMO-01", "supplier_id": suppliers[0], "bom_id": boms[0],
            "currency": "USD", "date": "2026-06-01", "valid_until": "2026-07-01",
            "items": [{"description": "Bracket", "quantity": "1.005", "unit_price_minor": 100,
                       "bom_item_id": materials[0]},
                      {"description": "Bolt", "quantity": "2.5", "unit_price_minor": 199}]}


def create(client, setup, **changes):
    return client.request("POST", URL, params={"workspace_id": setup[0]}, json={**sample(setup), **changes})


def test_create_list_view_and_edit(quote_client, quote_setup):
    client = quote_client("buyer")
    params = {"workspace_id": quote_setup[0]}
    response = create(client, quote_setup)
    assert response.status_code == 201, response.text
    quote = response.json()
    assert quote["status"] == "draft" and quote["total_minor"] == 599
    assert [i["line_total_minor"] for i in quote["items"]] == [101, 498]
    path = f"{URL}/{quote['id']}"
    assert client.request("GET", path, params=params).json() == quote
    assert client.request("GET", URL, params={**params, "limit": 1}).json()["total"] == 1
    assert client.request("GET", URL, params={**params, "offset": 1}).json()["items"] == []
    updated = client.request("PATCH", path, params=params, json={"reference": "QT-EDIT", "valid_until": None,
        "items": [{"description": "Demo", "quantity": "3", "unit_price_minor": 125}]})
    assert updated.status_code == 200, updated.text
    assert updated.json()["total_minor"] == 375 and updated.json()["valid_until"] is None
    assert create(client, quote_setup, reference="QT-EDIT").status_code == 409


@pytest.mark.parametrize("terminal", ["accepted", "rejected"])
def test_status_workflow(quote_client, quote_setup, terminal):
    client = quote_client("admin")
    params = {"workspace_id": quote_setup[0]}
    quote = create(client, quote_setup).json()
    path = f"{URL}/{quote['id']}"
    def move(value):
        return client.request("POST", path + "/status", params=params, json={"status": value})
    assert move(terminal).status_code == 409
    assert move("received").json()["status"] == "received"
    assert move("draft").status_code == 409
    assert client.request("PATCH", path, params=params, json={"reference": "No"}).status_code == 409
    assert move("under_review").status_code == 200
    assert move(terminal).json()["status"] == terminal
    assert move("under_review").status_code == 409
    assert move(terminal).status_code == 409
    assert move("unknown").status_code == 422


@pytest.mark.parametrize("item", [
    {"quantity": "0", "unit_price_minor": 100}, {"quantity": "-1", "unit_price_minor": 100},
    {"quantity": "1.00001", "unit_price_minor": 100}, {"quantity": 1.5, "unit_price_minor": 100},
    {"quantity": "1", "unit_price_minor": -1}, {"quantity": "1", "unit_price_minor": 1.5},
    {"quantity": "1", "unit_price_minor": "100"}, {"quantity": "NaN", "unit_price_minor": 1},
])
def test_invalid_lines(quote_client, quote_setup, item):
    assert create(quote_client("buyer"), quote_setup, items=[{"description": "Demo", **item}]).status_code == 422


def test_references_dates_and_permissions(quote_client, quote_setup):
    home, other, suppliers, boms, materials = quote_setup
    buyer, viewer, anonymous = quote_client("buyer"), quote_client("viewer"), quote_client()
    assert anonymous.request("GET", URL, params={"workspace_id": home}).status_code == 401
    assert create(viewer, quote_setup).status_code == 403
    assert viewer.request("GET", URL, params={"workspace_id": home}).status_code == 200
    assert buyer.request("GET", URL, params={"workspace_id": other}).status_code == 404
    assert create(buyer, quote_setup, supplier_id=suppliers[1]).status_code == 404
    assert create(buyer, quote_setup, supplier_id=suppliers[2]).status_code == 409
    assert create(buyer, quote_setup, supplier_id=99999).status_code == 404
    assert create(buyer, quote_setup, bom_id=boms[1]).status_code == 404
    assert create(buyer, quote_setup, bom_id=99999).status_code == 404
    assert create(buyer, quote_setup, bom_id=None).status_code == 422
    bad_line = {**sample(quote_setup)["items"][0], "bom_item_id": materials[1]}
    assert create(buyer, quote_setup, items=[bad_line]).status_code == 422
    assert create(buyer, quote_setup, valid_until="2026-05-01").status_code == 422
    assert create(buyer, quote_setup, items=[]).status_code == 422
    quote = create(buyer, quote_setup).json()
    path = f"{URL}/{quote['id']}"
    assert buyer.request("GET", path, params={"workspace_id": other}).status_code == 404
    assert viewer.request("PATCH", path, params={"workspace_id": home}, json={"reference": "No"}).status_code == 403
    assert viewer.request("POST", path + "/status", params={"workspace_id": home}, json={"status": "received"}).status_code == 403
    assert buyer.request("POST", path + "/status", params={"workspace_id": home}, headers={"Origin": ORIGIN}, json={"status": "received"}).status_code == 403
    assert buyer.request("PATCH", path, params={"workspace_id": home}, json={"date": "2026-08-01"}).status_code == 422
    assert buyer.request("PATCH", path, params={"workspace_id": home}, json={"currency": "EUR"}).status_code == 422


def test_foreign_quote_not_visible_in_own_workspace(quote_client, quote_setup, test_engine):
    _, other, suppliers, _, _ = quote_setup
    with Session(test_engine) as db:
        quote = Quotation(workspace_id=other, supplier_id=suppliers[1], reference="QT-OTHER", date=date(2026, 6, 1))
        db.add(quote)
        db.commit()
        quote_id = quote.id
    client = quote_client("buyer")
    params = {"workspace_id": quote_setup[0]}
    path = f"{URL}/{quote_id}"
    assert client.request("GET", path, params=params).status_code == 404
    assert client.request("PATCH", path, params=params, json={"reference": "No"}).status_code == 404
    assert client.request("POST", path + "/status", params=params, json={"status": "received"}).status_code == 404
    assert client.request("GET", URL, params=params).json()["total"] == 0


def test_integer_rounding():
    assert line_total_minor(Decimal("0.5"), 1) == 1
    assert line_total_minor(Decimal("0.4999"), 1) == 0
    assert line_total_minor(Decimal("99999999.9999"), 1_000_000_000_000) == 99_999_999_999_900_000_000
