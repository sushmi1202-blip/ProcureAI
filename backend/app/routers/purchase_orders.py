from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.schemas.purchase_order import (
    PurchaseOrderCreate, PurchaseOrderDetail, PurchaseOrderPage, PurchaseOrderStatusChange, PurchaseOrderUpdate,
)
from app.security import CurrentSession, DbSession, WorkspaceAccess, require_workspace_permission
from app.services import purchase_order_service as orders

router = APIRouter(prefix="/api/v1/purchase-orders", tags=["Purchase Orders"])
ReadAccess = Annotated[WorkspaceAccess, Depends(require_workspace_permission("procurement:read"))]
WriteAccess = Annotated[WorkspaceAccess, Depends(require_workspace_permission("procurement:write"))]
OrderId = Annotated[int, Path(gt=0)]


@router.get("", response_model=PurchaseOrderPage)
def list_orders(access: ReadAccess, db: DbSession,
                offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 20):
    items, total = orders.list_orders(db, access.workspace_id, offset, limit)
    return PurchaseOrderPage(items=items, total=total, offset=offset, limit=limit)


@router.post("", response_model=PurchaseOrderDetail, status_code=status.HTTP_201_CREATED)
def create_order(payload: PurchaseOrderCreate, access: WriteAccess, auth: CurrentSession, db: DbSession):
    return orders.create_order(db, access.workspace_id, auth.user.id, payload)


@router.get("/{id}", response_model=PurchaseOrderDetail)
def view_order(id: OrderId, access: ReadAccess, db: DbSession):
    return orders.order_response(orders.get_order(db, access.workspace_id, id))


@router.patch("/{id}", response_model=PurchaseOrderDetail)
def update_order(id: OrderId, payload: PurchaseOrderUpdate, access: WriteAccess, auth: CurrentSession, db: DbSession):
    return orders.update_order_date(db, access.workspace_id, auth.user.id, id, payload.date)


@router.post("/{id}/status", response_model=PurchaseOrderDetail)
def change_status(id: OrderId, payload: PurchaseOrderStatusChange, access: WriteAccess, auth: CurrentSession, db: DbSession):
    return orders.change_status(db, access, auth.user.id, id, payload.status)
