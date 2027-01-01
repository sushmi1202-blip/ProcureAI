from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.schemas.risk import RiskAssessRequest, RiskLevel, RiskPage, RiskResponse
from app.security import CurrentSession, DbSession, WorkspaceAccess, require_workspace_permission
from app.services import risk_service

router = APIRouter(prefix="/api/v1/risks", tags=["Risks"])
ReadAccess = Annotated[WorkspaceAccess, Depends(require_workspace_permission("risks:read"))]
AssessAccess = Annotated[WorkspaceAccess, Depends(require_workspace_permission("risks:assess"))]


@router.get("", response_model=RiskPage)
def list_risks(access: ReadAccess, db: DbSession,
               supplier_id: Annotated[int | None, Query(gt=0)] = None,
               level: RiskLevel | None = None, offset: Annotated[int, Query(ge=0)] = 0,
               limit: Annotated[int, Query(ge=1, le=100)] = 20):
    items, total = risk_service.list_assessments(db, access.workspace_id, supplier_id, level, offset, limit)
    return RiskPage(items=items, total=total, offset=offset, limit=limit)


@router.post("/assess", response_model=RiskResponse, status_code=status.HTTP_201_CREATED)
def assess(payload: RiskAssessRequest, access: AssessAccess, auth: CurrentSession, db: DbSession):
    return risk_service.assess_supplier(db, access.workspace_id, payload.supplier_id, auth.user.id)


@router.get("/{id}", response_model=RiskResponse)
def view_risk(id: Annotated[int, Path(gt=0)], access: ReadAccess, db: DbSession):
    return risk_service.get_assessment(db, access.workspace_id, id)
