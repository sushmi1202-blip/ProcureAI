from typing import Annotated

from fastapi import APIRouter, Depends

from app.models import Workspace
from app.schemas.settings import ProfileResponse, ProfileUpdate, WorkspaceResponse, WorkspaceUpdate
from app.security import CurrentSession, DbSession, WorkspaceAccess, require_workspace_permission

router = APIRouter(prefix="/api/v1/settings", tags=["Settings"])
ReadAccess = Annotated[WorkspaceAccess, Depends(require_workspace_permission("workspace:read"))]
ManageAccess = Annotated[WorkspaceAccess, Depends(require_workspace_permission("workspace:manage"))]


def profile_response(user):
    return ProfileResponse(id=user.id, name=user.name, email=user.email)


def workspace_response(workspace, access):
    return WorkspaceResponse(id=workspace.id, name=workspace.name, role=access.role,
                             created_at=workspace.created_at, updated_at=workspace.updated_at)


@router.get("/profile", response_model=ProfileResponse)
def view_profile(auth: CurrentSession):
    return profile_response(auth.user)


@router.patch("/profile", response_model=ProfileResponse)
def update_profile(payload: ProfileUpdate, auth: CurrentSession, db: DbSession):
    auth.user.name = payload.name
    db.commit()
    return profile_response(auth.user)


@router.get("/workspace", response_model=WorkspaceResponse)
def view_workspace(access: ReadAccess, db: DbSession):
    return workspace_response(db.get(Workspace, access.workspace_id), access)


@router.patch("/workspace", response_model=WorkspaceResponse)
def update_workspace(payload: WorkspaceUpdate, access: ManageAccess, db: DbSession):
    workspace = db.get(Workspace, access.workspace_id)
    workspace.name = payload.name
    db.commit()
    return workspace_response(workspace, access)
