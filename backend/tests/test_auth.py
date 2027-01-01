import asyncio
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Annotated

import httpx
import pytest
from fastapi import Depends, FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.main import app
from app.models import LoginSession, LoginThrottle, Membership, User, Workspace
from app.routers.auth import router as auth_router
from app.security import WorkspaceAccess, require_workspace_permission
from app.services.auth_service import hash_password, token_hash, verify_password
from app.services.auth_service import reserve_login_attempt


ORIGIN = "http://127.0.0.1:5173"
AUTH = "/api/v1/auth"


class LocalClient:
    def __init__(self, application, ip="203.0.113.10"):
        transport = httpx.ASGITransport(app=application, client=(ip, 12345))
        self.client = httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1:8000",
            headers={"Origin": ORIGIN},
        )

    def request(self, method, path, **kwargs):
        return asyncio.run(self.client.request(method, path, **kwargs))

    def close(self):
        asyncio.run(self.client.aclose())


@pytest.fixture(scope="session")
def demo_credentials():
    password = secrets.token_urlsafe(24)
    return password, hash_password(password)


@pytest.fixture
def accounts(test_engine, demo_credentials):
    _, hashed = demo_credentials
    with Session(test_engine) as db:
        workspace = Workspace(name="Demo Workspace")
        other = Workspace(name="Other Workspace")
        db.add_all([workspace, other])
        db.flush()
        for role in ("admin", "buyer", "viewer"):
            user = User(name=f"Demo {role}", email=f"{role}@procureai.example", password_hash=hashed)
            db.add(user)
            db.flush()
            db.add(Membership(user_id=user.id, workspace_id=workspace.id, role=role))
        db.commit()
        return workspace.id, other.id


@pytest.fixture
def auth_app(test_engine):
    def override_db():
        with Session(test_engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    try:
        yield app
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def client(auth_app):
    client = LocalClient(auth_app)
    try:
        yield client
    finally:
        client.close()


def login(client, role, password, **kwargs):
    return client.request("POST", f"{AUTH}/login", json={
        "email": f"{role}@procureai.example", "password": password,
    }, **kwargs)


def test_login_cookie_current_user_and_hash(client, accounts, demo_credentials, test_engine):
    password, hashed = demo_credentials
    assert hashed.startswith("$argon2id$")
    assert verify_password(password, hashed)
    response = login(client, "admin", password)
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/" in cookie
    assert response.headers["cache-control"] == "no-store"
    token = client.client.cookies.get(settings.cookie_name)
    with Session(test_engine) as db:
        session = db.scalar(select(LoginSession))
        assert session.token_hash == token_hash(token)
        assert session.token_hash != token
    me = client.request("GET", f"{AUTH}/me")
    assert me.status_code == 200
    assert me.json()["email"] == "admin@procureai.example"
    assert "password" not in me.text and "token_hash" not in me.text
    assert client.request("GET", f"{AUTH}/csrf").json()["csrf_token"] == response.json()["csrf_token"]


def test_wrong_password_unknown_user_and_validation_do_not_expose_password(client, accounts):
    wrong = secrets.token_urlsafe(24)
    bad = login(client, "admin", wrong)
    unknown = login(client, "missing", wrong)
    assert bad.status_code == unknown.status_code == 401
    assert bad.json() == unknown.json()
    assert client.request("GET", f"{AUTH}/me").status_code == 401
    oversized = secrets.token_urlsafe(120)
    invalid = login(client, "admin", oversized)
    assert invalid.status_code == 422
    assert oversized not in invalid.text


def test_logout_requires_csrf_and_invalidates_session(client, accounts, demo_credentials):
    response = login(client, "admin", demo_credentials[0])
    csrf = response.json()["csrf_token"]
    token = client.client.cookies.get(settings.cookie_name)
    assert client.request("POST", f"{AUTH}/logout").status_code == 403
    assert client.request("POST", f"{AUTH}/logout", headers={"X-CSRF-Token": "wrong"}).status_code == 403
    result = client.request("POST", f"{AUTH}/logout", headers={"X-CSRF-Token": csrf})
    assert result.status_code == 204
    assert client.request("GET", f"{AUTH}/me").status_code == 401
    replay = client.request("GET", f"{AUTH}/me", headers={"Cookie": f"{settings.cookie_name}={token}"})
    assert replay.status_code == 401


def test_expired_and_disabled_sessions_are_rejected(client, accounts, demo_credentials, test_engine):
    assert login(client, "admin", demo_credentials[0]).status_code == 200
    with Session(test_engine) as db:
        session = db.scalar(select(LoginSession))
        session.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    assert client.request("GET", f"{AUTH}/me").status_code == 401
    assert login(client, "admin", demo_credentials[0]).status_code == 200
    with Session(test_engine) as db:
        user = db.scalar(select(User).where(User.email == "admin@procureai.example"))
        user.active = False
        db.commit()
    assert client.request("GET", f"{AUTH}/me").status_code == 401
    assert login(client, "admin", demo_credentials[0]).status_code == 401


def test_origin_and_csrf_protection(client, accounts, demo_credentials):
    denied = login(client, "admin", demo_credentials[0], headers={"Origin": "https://evil.example"})
    assert denied.status_code == 403
    response = login(client, "admin", demo_credentials[0])
    csrf = response.json()["csrf_token"]
    assert client.request("POST", f"{AUTH}/logout", headers={
        "Origin": "https://evil.example", "X-CSRF-Token": csrf,
    }).status_code == 403
    assert client.request("POST", f"{AUTH}/logout", headers={"X-CSRF-Token": csrf}).status_code == 204


@pytest.mark.parametrize("role,can_write,can_manage,can_approve", [
    ("admin", True, True, True),
    ("buyer", True, False, False),
    ("viewer", False, False, False),
])
def test_roles_and_workspace_isolation(test_engine, accounts, demo_credentials, role, can_write, can_manage, can_approve):
    probe = FastAPI()
    probe.include_router(auth_router)

    def override_db():
        with Session(test_engine) as db:
            yield db

    probe.dependency_overrides[get_db] = override_db

    @probe.post("/workspaces/{workspace_id}/write")
    def write(access: Annotated[WorkspaceAccess, Depends(require_workspace_permission("procurement:write"))]):
        return {"role": access.role}

    @probe.post("/workspaces/{workspace_id}/manage")
    def manage(access: Annotated[WorkspaceAccess, Depends(require_workspace_permission("workspace:manage"))]):
        return {"role": access.role}

    @probe.post("/workspaces/{workspace_id}/approve")
    def approve(access: Annotated[WorkspaceAccess, Depends(require_workspace_permission("orders:approve"))]):
        return {"role": access.role}

    workspace, other = accounts
    client = LocalClient(probe)
    try:
        response = login(client, role, demo_credentials[0])
        csrf = response.json()["csrf_token"]
        headers = {"X-CSRF-Token": csrf}
        assert client.request("GET", f"{AUTH}/workspaces/{workspace}/access").status_code == 200
        assert client.request("GET", f"{AUTH}/workspaces/{other}/access").status_code == 404
        for action, allowed in [("write", can_write), ("manage", can_manage), ("approve", can_approve)]:
            assert client.request("POST", f"/workspaces/{workspace}/{action}", headers=headers).status_code == (200 if allowed else 403)
            assert client.request("POST", f"/workspaces/{other}/{action}", headers=headers).status_code == 404
        assert client.request("POST", f"/workspaces/{workspace}/write").status_code == 403
    finally:
        client.close()


def test_email_rate_limit_and_reset(client, accounts, demo_credentials, monkeypatch, test_engine):
    monkeypatch.setattr(settings, "login_email_limit", 2)
    wrong = secrets.token_urlsafe(24)
    assert login(client, "admin", wrong).status_code == 401
    assert login(client, "admin", wrong).status_code == 401
    blocked = login(client, "admin", demo_credentials[0])
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0
    with Session(test_engine) as db:
        for counter in db.scalars(select(LoginThrottle)):
            counter.window_started = 0
        db.commit()
    assert login(client, "admin", demo_credentials[0]).status_code == 200
    assert login(client, "admin", wrong).status_code == 401


def test_ip_rate_limit_covers_different_emails(client, accounts, monkeypatch):
    monkeypatch.setattr(settings, "login_ip_limit", 2)
    wrong = secrets.token_urlsafe(24)
    assert login(client, "admin", wrong).status_code == 401
    assert login(client, "buyer", wrong).status_code == 401
    assert login(client, "viewer", wrong).status_code == 429


def test_production_cookie_flags(client, accounts, demo_credentials, monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    response = login(client, "admin", demo_credentials[0])
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert cookie.startswith("__Host-procureai_session=")
    assert "; Secure" in cookie and "; HttpOnly" in cookie and "Domain=" not in cookie


def test_relogin_rotates_and_revokes_previous_session(client, accounts, demo_credentials):
    login(client, "admin", demo_credentials[0])
    old = client.client.cookies.get(settings.cookie_name)
    login(client, "admin", demo_credentials[0])
    assert client.client.cookies.get(settings.cookie_name) != old
    assert client.request("GET", f"{AUTH}/me", headers={"Cookie": f"{settings.cookie_name}={old}"}).status_code == 401


def test_demo_seed_is_idempotent_and_hashes_password(test_engine, demo_credentials, monkeypatch):
    from sqlalchemy.orm import sessionmaker
    from scripts import seed_demo_accounts

    monkeypatch.setattr(seed_demo_accounts, "SessionLocal", sessionmaker(bind=test_engine))
    password = demo_credentials[0]
    assert seed_demo_accounts.seed_accounts(password) == 3
    assert seed_demo_accounts.seed_accounts(password) == 0
    with Session(test_engine) as db:
        users = db.scalars(select(User)).all()
        assert len(users) == 3
        assert all(user.password_hash != password and verify_password(password, user.password_hash) for user in users)


def test_rate_limit_is_shared_across_concurrent_sessions(test_engine, monkeypatch):
    from fastapi import HTTPException

    monkeypatch.setattr(settings, "login_email_limit", 2)
    monkeypatch.setattr(settings, "login_ip_limit", 100)

    def attempt(_):
        with Session(test_engine) as db:
            try:
                reserve_login_attempt(db, "demo@procureai.example", "203.0.113.25")
                return 200
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(attempt, range(8)))
    assert results.count(200) == 2
    assert results.count(429) == 6
