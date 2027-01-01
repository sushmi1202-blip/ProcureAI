from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.schemas.dashboard import DashboardActivity, DashboardSummary
from app.security import DbSession, WorkspaceAccess, require_workspace_permission
from app.services import dashboard_service

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])
ReadAccess = Annotated[WorkspaceAccess, Depends(require_workspace_permission("procurement:read"))]


@router.get("/summary", response_model=DashboardSummary)
def dashboard_summary(access: ReadAccess, db: DbSession):
    return dashboard_service.summary(db, access.workspace_id)


@router.get("/activity", response_model=DashboardActivity)
def dashboard_activity(access: ReadAccess, db: DbSession, limit: Annotated[int, Query(ge=1, le=100)] = 20):
    return dashboard_service.activity(db, access.workspace_id, limit)
