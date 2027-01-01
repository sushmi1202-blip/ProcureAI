from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.schemas.quotation import (
    QuotationCreate, QuotationDetail, QuotationPage, QuotationStatusChange, QuotationUpdate,
)
from app.security import DbSession, WorkspaceAccess, require_workspace_permission
from app.services import quotation_service


router = APIRouter(prefix="/api/v1/quotations", tags=["Quotations"])
ReadAccess = Annotated[WorkspaceAccess, Depends(require_workspace_permission("procurement:read"))]
WriteAccess = Annotated[WorkspaceAccess, Depends(require_workspace_permission("procurement:write"))]
QuoteId = Annotated[int, Path(gt=0)]


@router.get("", response_model=QuotationPage)
def list_quotations(
    access: ReadAccess, db: DbSession,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    items, total = quotation_service.list_quotations(db, access.workspace_id, offset, limit)
    return QuotationPage(items=items, total=total, offset=offset, limit=limit)


@router.post("", response_model=QuotationDetail, status_code=status.HTTP_201_CREATED)
def create_quotation(payload: QuotationCreate, access: WriteAccess, db: DbSession):
    return quotation_service.create_quotation(db, access.workspace_id, payload)


@router.get("/{id}", response_model=QuotationDetail)
def view_quotation(id: QuoteId, access: ReadAccess, db: DbSession):
    return quotation_service.quotation_response(quotation_service.get_quotation(db, access.workspace_id, id))


@router.patch("/{id}", response_model=QuotationDetail)
def update_quotation(id: QuoteId, payload: QuotationUpdate, access: WriteAccess, db: DbSession):
    return quotation_service.update_quotation(db, access.workspace_id, id, payload)


@router.post("/{id}/status", response_model=QuotationDetail)
def change_status(id: QuoteId, payload: QuotationStatusChange, access: WriteAccess, db: DbSession):
    return quotation_service.change_status(db, access.workspace_id, id, payload.status)
