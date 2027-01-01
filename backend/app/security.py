import hmac
from dataclasses import dataclass, field
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import LoginSession, Membership, User
from app.services.auth_service import csrf_for_session, is_expired, token_hash, valid_session_token


ROLE_PERMISSIONS = {
    "admin": frozenset({"workspace:read", "workspace:manage", "procurement:read", "procurement:write", "orders:approve", "suppliers:read", "suppliers:manage", "boms:read", "boms:write", "risks:read", "risks:assess"}),
    "buyer": frozenset({"workspace:read", "procurement:read", "procurement:write", "suppliers:read", "boms:read", "boms:write", "risks:read", "risks:assess"}),
    "viewer": frozenset({"workspace:read", "procurement:read", "suppliers:read", "boms:read", "risks:read"}),
}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
DbSession = Annotated[Session, Depends(get_db)]


def require_trusted_origin(request: Request) -> None:
    if request.headers.get("origin") not in settings.auth_trusted_origins:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Untrusted request origin")


@dataclass
class AuthContext:
    user: User
    session: LoginSession
    csrf_token: str = field(repr=False)


def get_current_session(request: Request, db: DbSession) -> AuthContext:
    token = request.cookies.get(settings.cookie_name)
    if not valid_session_token(token):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    session = db.scalar(select(LoginSession).where(LoginSession.token_hash == token_hash(token)))
    if not session or is_expired(session.expires_at) or not session.user.active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    csrf_token = csrf_for_session(token)
    if request.method not in SAFE_METHODS:
        require_trusted_origin(request)
        supplied = request.headers.get("x-csrf-token", "")
        if not hmac.compare_digest(csrf_token.encode(), supplied.encode()):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid CSRF token")
    return AuthContext(user=session.user, session=session, csrf_token=csrf_token)


CurrentSession = Annotated[AuthContext, Depends(get_current_session)]


def get_current_user(auth: CurrentSession) -> User:
    return auth.user


@dataclass
class WorkspaceAccess:
    workspace_id: int
    role: str
    permissions: frozenset[str]


def require_workspace_permission(permission: str):
    if permission not in set().union(*ROLE_PERMISSIONS.values()):
        raise ValueError(f"Unknown permission: {permission}")

    def dependency(workspace_id: int, auth: CurrentSession, db: DbSession) -> WorkspaceAccess:
        membership = db.get(Membership, (auth.user.id, workspace_id))
        if not membership:
            # The same response is used for missing and inaccessible workspaces.
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        permissions = ROLE_PERMISSIONS.get(membership.role, frozenset())
        if permission not in permissions:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")
        return WorkspaceAccess(workspace_id, membership.role, permissions)

    return dependency
