"""Stage 12 workflow checks against a temporary, migrated SQLite database."""
import asyncio
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.main import app
from app.models import LoginSession, Membership, PurchaseOrder, Supplier, User, Workspace
from app.services.auth_service import hash_password

ORIGIN = "http://127.0.0.1:5173"


def test_startup_and_documented_routes(test_engine):
    def override_db():
        with Session(test_engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    async def smoke():
        async with app.router.lifespan_context(app), httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000") as client:
            assert (await client.get("/health")).json() == {"status": "ok", "database": "connected"}
            assert (await client.get("/docs")).status_code == 200
            paths = (await client.get("/openapi.json")).json()["paths"]
            expected = {
                "/api/v1/auth/login": {"post"}, "/api/v1/auth/logout": {"post"},
                "/api/v1/suppliers": {"get", "post"}, "/api/v1/suppliers/{id}": {"get", "patch"},
                "/api/v1/boms/preview": {"post"}, "/api/v1/boms/import": {"post"},
                "/api/v1/quotations": {"get", "post"}, "/api/v1/quotations/{id}/status": {"post"},
                "/api/v1/purchase-orders": {"get", "post"}, "/api/v1/purchase-orders/{id}/status": {"post"},
                "/api/v1/suppliers/comparison": {"get"}, "/api/v1/suppliers/{id}/comparison": {"get"},
                "/api/v1/risks": {"get"}, "/api/v1/risks/assess": {"post"},
                "/api/v1/dashboard/summary": {"get"}, "/api/v1/dashboard/activity": {"get"},
                "/api/v1/settings/profile": {"get", "patch"}, "/api/v1/settings/workspace": {"get", "patch"},
            }
            for path, methods in expected.items():
                assert methods <= set(paths[path]), path
    try:
        asyncio.run(smoke())
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_complete_procurement_workflow(test_engine):
    password = secrets.token_urlsafe(24)
    password_hash = hash_password(password)
    with Session(test_engine) as db:
        home, private = Workspace(name="Demo Integration"), Workspace(name="Private Demo")
        db.add_all([home, private])
        db.flush()
        for role in ("admin", "buyer", "viewer"):
            user = User(name=f"Demo {role}", email=f"{role}@procureai.example", password_hash=password_hash)
            db.add(user)
            db.flush()
            db.add(Membership(user_id=user.id, workspace_id=home.id, role=role))
        db.commit()
        home_id, private_id = home.id, private.id

    def override_db():
        with Session(test_engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_db

    async def workflow():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000", headers={"Origin": ORIGIN}) as admin, \
                httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000", headers={"Origin": ORIGIN}) as buyer, \
                httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000", headers={"Origin": ORIGIN}) as viewer:
            params = {"workspace_id": home_id}
            for client, role in ((admin, "admin"), (buyer, "buyer"), (viewer, "viewer")):
                login = await client.post("/api/v1/auth/login", json={"email": f"{role}@procureai.example", "password": password})
                assert login.status_code == 200, login.text
                assert login.json()["user"]["memberships"][0]["workspace_id"] == home_id
                client.headers["X-CSRF-Token"] = login.json()["csrf_token"]
            assert (await admin.get("/api/v1/dashboard/summary", params={"workspace_id": private_id})).status_code == 404
            supplier = await admin.post("/api/v1/suppliers", params=params, json={"name": "Integration Demo Parts", "category": "Parts", "lead_days": 12, "score": 95})
            assert supplier.status_code == 201, supplier.text
            supplier_id = supplier.json()["id"]
            assert (await admin.patch(f"/api/v1/suppliers/{supplier_id}", params=params, json={"score": 96})).status_code == 200
            assert (await viewer.patch(f"/api/v1/suppliers/{supplier_id}", params=params, json={"score": 1})).status_code == 403

            preview = await buyer.post("/api/v1/boms/preview", params=params,
                files={"file": ("demo.csv", b"name,quantity,unit\nDemo bracket,2.5,pcs\n", "text/csv")})
            assert preview.status_code == 200 and preview.json()["valid"], preview.text
            imported = await buyer.post("/api/v1/boms/import", params=params,
                json={"name": "Demo Assembly", "preview_token": preview.json()["preview_token"]})
            assert imported.status_code == 201, imported.text
            bom = imported.json()
            quote = await buyer.post("/api/v1/quotations", params=params, json={
                "reference": "QT-INTEGRATION", "supplier_id": supplier_id, "bom_id": bom["id"],
                "currency": "USD", "date": "2026-06-01", "items": [{"description": "Demo bracket", "quantity": "2.5",
                "unit": "pcs", "unit_price_minor": 199, "bom_item_id": bom["items"][0]["id"]}]})
            assert quote.status_code == 201 and quote.json()["total_minor"] == 498, quote.text
            quote_id = quote.json()["id"]
            for status in ("received", "under_review", "accepted"):
                result = await buyer.post(f"/api/v1/quotations/{quote_id}/status", params=params, json={"status": status})
                assert result.status_code == 200 and result.json()["status"] == status, result.text
            order = await buyer.post("/api/v1/purchase-orders", params=params, json={"quotation_id": quote_id})
            assert order.status_code == 201 and order.json()["total_minor"] == 498, order.text
            order_id = order.json()["id"]
            assert (await buyer.post("/api/v1/purchase-orders", params=params, json={"quotation_id": quote_id})).status_code == 409
            for client, status in ((buyer, "pending_approval"), (admin, "approved"), (buyer, "ordered"), (buyer, "received")):
                result = await client.post(f"/api/v1/purchase-orders/{order_id}/status", params=params, json={"status": status})
                assert result.status_code == 200 and result.json()["status"] == status, result.text
            comparison = await viewer.get("/api/v1/suppliers/comparison", params={**params, "quotation_id": quote_id})
            assert comparison.status_code == 200 and comparison.json()["items"][0]["price"]["total_minor"] == 498
            risk = await buyer.post("/api/v1/risks/assess", params=params, json={"supplier_id": supplier_id})
            assert risk.status_code == 201 and risk.json()["level"] == "low"
            dashboard = await viewer.get("/api/v1/dashboard/summary", params=params)
            stats = dashboard.json()
            assert stats["suppliers"]["total"] == 1 and stats["boms"] == {"total": 1, "items": 1}
            assert stats["purchase_order_value_minor_by_currency"] == {"USD": 498}
            assert stats["supplier_risks_by_level"]["low"] == 1
            assert (await viewer.patch("/api/v1/settings/profile", json={"name": "Demo Viewer Updated"})).status_code == 200
            assert (await buyer.patch("/api/v1/settings/workspace", params=params, json={"name": "Denied"})).status_code == 403
            assert (await admin.patch("/api/v1/settings/workspace", params=params, json={"name": "Demo Updated"})).status_code == 200
            assert (await admin.post("/api/v1/risks/assess", params=params, headers={"X-CSRF-Token": "bad"}, json={"supplier_id": supplier_id})).status_code == 403
            assert (await admin.post("/api/v1/auth/logout")).status_code == 204
            assert (await admin.get("/api/v1/auth/me")).status_code == 401
            with Session(test_engine) as db:
                buyer_id = db.scalar(select(User.id).where(User.email == "buyer@procureai.example"))
                for session in db.scalars(select(LoginSession).where(LoginSession.user_id == buyer_id)):
                    session.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
                db.commit()
            assert (await buyer.get("/api/v1/auth/me")).status_code == 401

    try:
        asyncio.run(workflow())
        with Session(test_engine) as db:
            assert db.scalar(select(func.count()).select_from(Supplier)) == 1
            assert db.scalar(select(func.count()).select_from(PurchaseOrder)) == 1
    finally:
        app.dependency_overrides.pop(get_db, None)
