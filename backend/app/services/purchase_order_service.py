import secrets
from datetime import date

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models import AuditEvent, PurchaseOrder, PurchaseOrderItem, Quotation
from app.schemas.purchase_order import (
    OrderLineResponse, PurchaseOrderCreate, PurchaseOrderDetail, PurchaseOrderSummary,
)
from app.security import WorkspaceAccess
from app.services.quotation_service import line_total_minor

NEXT_STATUSES = {
    "draft": {"pending_approval", "cancelled"},
    "pending_approval": {"approved", "cancelled"},
    "approved": {"ordered", "cancelled"},
    "ordered": {"partially_received", "received", "cancelled"},
    "partially_received": {"received"},
    "received": set(),
    "cancelled": set(),
}


def audit(db: Session, workspace_id: int, user_id: int, order_id: int, action: str):
    db.add(AuditEvent(workspace_id=workspace_id, user_id=user_id, action=action,
                      entity_type="purchase_order", entity_id=str(order_id)))


def get_order(db: Session, workspace_id: int, order_id: int):
    order = db.scalar(select(PurchaseOrder).options(selectinload(PurchaseOrder.items)).where(
        PurchaseOrder.id == order_id, PurchaseOrder.workspace_id == workspace_id,
    ).execution_options(populate_existing=True))
    if order is None:
        raise HTTPException(404, "Purchase order not found")
    return order


def order_response(order: PurchaseOrder, *, detail=True):
    items = [OrderLineResponse(
        id=line.id, description=line.description, quantity=format(line.quantity, "f"), unit=line.unit,
        unit_price_minor=line.unit_price_minor,
        line_total_minor=line_total_minor(line.quantity, line.unit_price_minor),
    ) for line in sorted(order.items, key=lambda line: line.id)]
    data = dict(id=order.id, workspace_id=order.workspace_id, quotation_id=order.quotation_id,
                supplier_id=order.supplier_id, reference=order.reference, currency=order.currency,
                date=order.date, status=order.status, approved_by=order.approved_by,
                total_minor=sum(line.line_total_minor for line in items),
                created_at=order.created_at, updated_at=order.updated_at)
    return PurchaseOrderDetail(**data, items=items) if detail else PurchaseOrderSummary(**data)


def list_orders(db: Session, workspace_id: int, offset: int, limit: int):
    query = select(PurchaseOrder).where(PurchaseOrder.workspace_id == workspace_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.options(selectinload(PurchaseOrder.items)).order_by(
        PurchaseOrder.id.desc(),
    ).offset(offset).limit(limit)).all()
    return [order_response(row, detail=False) for row in rows], total


def create_order(db: Session, workspace_id: int, user_id: int, payload: PurchaseOrderCreate):
    quote = db.scalar(select(Quotation).options(selectinload(Quotation.items)).where(
        Quotation.id == payload.quotation_id, Quotation.workspace_id == workspace_id,
    ))
    if quote is None:
        raise HTTPException(404, "Quotation not found")
    if payload.supplier_id is not None and payload.supplier_id != quote.supplier_id:
        raise HTTPException(422, "Supplier must match the quotation")
    if quote.status != "accepted":
        raise HTTPException(409, "Only accepted quotations can become purchase orders")
    if not quote.items:
        raise HTTPException(409, "Quotation must contain at least one line")
    if db.scalar(select(PurchaseOrder.id).where(PurchaseOrder.quotation_id == quote.id)) is not None:
        raise HTTPException(409, "A purchase order already exists for this quotation")
    order = PurchaseOrder(workspace_id=workspace_id, quotation_id=quote.id, supplier_id=quote.supplier_id,
                          reference="PO-" + secrets.token_hex(12).upper(), currency=quote.currency,
                          date=payload.date or date.today(), status="draft")
    db.add(order)
    try:
        db.flush()
        for line in quote.items:
            db.add(PurchaseOrderItem(purchase_order_id=order.id, description=line.description,
                                     quantity=line.quantity, unit=line.unit, unit_price_minor=line.unit_price_minor))
        audit(db, workspace_id, user_id, order.id, "created")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Purchase order already exists or conflicts with another record") from exc
    return order_response(get_order(db, workspace_id, order.id))


def update_order_date(db: Session, workspace_id: int, user_id: int, order_id: int, new_date: date):
    order = get_order(db, workspace_id, order_id)
    if order.status != "draft":
        raise HTTPException(409, "Only draft purchase orders can be edited")
    if order.date == new_date:
        return order_response(order)
    old_date = order.date
    result = db.execute(update(PurchaseOrder).where(
        PurchaseOrder.id == order_id, PurchaseOrder.workspace_id == workspace_id,
        PurchaseOrder.status == "draft", PurchaseOrder.date == old_date,
    ).values(date=new_date).execution_options(synchronize_session=False))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Purchase order changed; refresh and try again")
    audit(db, workspace_id, user_id, order_id, f"date:{old_date}->{new_date}")
    db.commit()
    return order_response(get_order(db, workspace_id, order_id))


def change_status(db: Session, access: WorkspaceAccess, user_id: int, order_id: int, new_status: str):
    order = get_order(db, access.workspace_id, order_id)
    old_status = order.status
    if new_status not in NEXT_STATUSES[old_status]:
        raise HTTPException(409, f"Cannot move from {old_status} to {new_status}")
    needs_approval = new_status == "approved" or (new_status == "cancelled" and old_status in {"approved", "ordered"})
    if needs_approval and "orders:approve" not in access.permissions:
        raise HTTPException(403, "Admin approval permission required")
    changes = {"status": new_status}
    if new_status == "approved":
        changes["approved_by"] = user_id
    result = db.execute(update(PurchaseOrder).where(
        PurchaseOrder.id == order_id, PurchaseOrder.workspace_id == access.workspace_id,
        PurchaseOrder.status == old_status,
    ).values(**changes).execution_options(synchronize_session=False))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Purchase order status changed; refresh and try again")
    audit(db, access.workspace_id, user_id, order_id, f"status:{old_status}->{new_status}")
    db.commit()
    return order_response(get_order(db, access.workspace_id, order_id))
