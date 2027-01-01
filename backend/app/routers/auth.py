from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app.config import settings
from app.schemas.auth import (
    CsrfResponse, CurrentUser, LoginRequest, LoginResponse,
    WorkspaceAccessResponse, WorkspaceMembership,
)
from app.security import (
    CurrentSession, DbSession, ROLE_PERMISSIONS, WorkspaceAccess,
    require_trusted_origin, require_workspace_permission,
)
from app.services.auth_service import (
    authenticate, create_session, csrf_for_session, reserve_login_attempt,
)


router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


def user_response(user) -> CurrentUser:
    return CurrentUser(
        id=user.id, name=user.name, email=user.email,
        memberships=[
            WorkspaceMembership(
                workspace_id=m.workspace_id, workspace_name=m.workspace.name,
                role=m.role, permissions=sorted(ROLE_PERMISSIONS.get(m.role, ())),
            )
            for m in sorted(user.memberships, key=lambda membership: membership.workspace_id)
        ],
    )


@router.post("/login", response_model=LoginResponse, dependencies=[Depends(require_trusted_origin)])
def login(payload: LoginRequest, request: Request, response: Response, db: DbSession):
    client_ip = request.client.host if request.client else "unknown"
    reserve_login_attempt(db, payload.email, client_ip)
    user = authenticate(db, payload.email, payload.password.get_secret_value())
    token = create_session(db, user, payload.email, request.cookies.get(settings.cookie_name))
    response.set_cookie(
        key=settings.cookie_name, value=token, max_age=settings.session_minutes * 60,
        httponly=True, secure=settings.cookie_secure, samesite=settings.effective_cookie_samesite, path="/",
    )
    return LoginResponse(user=user_response(user), csrf_token=csrf_for_session(token))


@router.get("/me", response_model=CurrentUser)
def me(auth: CurrentSession):
    return user_response(auth.user)


@router.get("/csrf", response_model=CsrfResponse)
def csrf(auth: CurrentSession):
    return CsrfResponse(csrf_token=auth.csrf_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(auth: CurrentSession, db: DbSession):
    db.delete(auth.session)
    db.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(
        key=settings.cookie_name, path="/", secure=settings.cookie_secure,
        httponly=True, samesite=settings.effective_cookie_samesite,
    )
    return response


@router.get("/workspaces/{workspace_id}/access", response_model=WorkspaceAccessResponse)
def workspace_access(
    access: Annotated[WorkspaceAccess, Depends(require_workspace_permission("workspace:read"))],
):
    return WorkspaceAccessResponse(
        workspace_id=access.workspace_id, role=access.role, permissions=sorted(access.permissions),
    )
