from fastapi import HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models import Bom, BomItem, Quotation, QuotationItem, Supplier
from app.schemas.quotation import (
    QuotationCreate, QuotationDetail, QuotationLine, QuotationLineResponse,
    QuotationSummary, QuotationUpdate,
)


NEXT_STATUSES = {
    "draft": {"received"},
    "received": {"under_review"},
    "under_review": {"accepted", "rejected"},
    "accepted": set(),
    "rejected": set(),
}


def line_total_minor(quantity, unit_price_minor: int) -> int:
    """Round each positive line to the nearest minor unit, with halves up."""
    numerator, denominator = quantity.as_integer_ratio()
    return (2 * numerator * unit_price_minor + denominator) // (2 * denominator)


def quotation_response(quote: Quotation, *, detail: bool = True):
    items = [QuotationLineResponse(
        id=line.id, bom_item_id=line.bom_item_id, description=line.description,
        quantity=format(line.quantity, "f"), unit=line.unit,
        unit_price_minor=line.unit_price_minor,
        line_total_minor=line_total_minor(line.quantity, line.unit_price_minor),
    ) for line in sorted(quote.items, key=lambda line: line.id)]
    data = dict(
        id=quote.id, workspace_id=quote.workspace_id, supplier_id=quote.supplier_id,
        bom_id=quote.bom_id, reference=quote.reference, currency=quote.currency,
        date=quote.date, valid_until=quote.valid_until, status=quote.status,
        total_minor=sum(item.line_total_minor for item in items),
        created_at=quote.created_at, updated_at=quote.updated_at,
    )
    return QuotationDetail(**data, items=items) if detail else QuotationSummary(**data)


def get_quotation(db: Session, workspace_id: int, quotation_id: int) -> Quotation:
    quote = db.scalar(select(Quotation).options(selectinload(Quotation.items)).where(
        Quotation.workspace_id == workspace_id, Quotation.id == quotation_id,
    ).execution_options(populate_existing=True))
    if quote is None:
        raise HTTPException(404, "Quotation not found")
    return quote


def list_quotations(db: Session, workspace_id: int, offset: int, limit: int):
    query = select(Quotation).where(Quotation.workspace_id == workspace_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    quotes = db.scalars(query.options(selectinload(Quotation.items)).order_by(
        Quotation.id.desc(),
    ).offset(offset).limit(limit)).all()
    return [quotation_response(quote, detail=False) for quote in quotes], total


def validate_references(db: Session, workspace_id: int, supplier_id: int, bom_id: int | None,
                        items: list[QuotationLine]):
    supplier = db.scalar(select(Supplier).where(
        Supplier.id == supplier_id, Supplier.workspace_id == workspace_id,
    ))
    if supplier is None:
        raise HTTPException(404, "Supplier not found")
    if supplier.status != "active":
        raise HTTPException(409, "Supplier is inactive")
    if bom_id is not None and db.scalar(select(Bom.id).where(
        Bom.id == bom_id, Bom.workspace_id == workspace_id,
    )) is None:
        raise HTTPException(404, "BOM not found")
    linked_ids = [item.bom_item_id for item in items if item.bom_item_id is not None]
    if linked_ids:
        if bom_id is None:
            raise HTTPException(422, "BOM item links require a BOM")
        if len(set(linked_ids)) != len(linked_ids):
            raise HTTPException(422, "A BOM item may only be linked once per quotation")
        found = set(db.scalars(select(BomItem.id).where(
            BomItem.bom_id == bom_id, BomItem.id.in_(linked_ids),
        )).all())
        if found != set(linked_ids):
            raise HTTPException(422, "A BOM item does not belong to the selected BOM")


def add_lines(db: Session, quote_id: int, bom_id: int | None, items: list[QuotationLine]):
    for item in items:
        db.add(QuotationItem(
            quotation_id=quote_id, bom_id=bom_id if item.bom_item_id is not None else None,
            **item.model_dump(),
        ))


def commit_or_conflict(db: Session):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Quotation conflicts with an existing record") from exc


def create_quotation(db: Session, workspace_id: int, payload: QuotationCreate):
    validate_references(db, workspace_id, payload.supplier_id, payload.bom_id, payload.items)
    quote = Quotation(workspace_id=workspace_id, status="draft", **payload.model_dump(exclude={"items"}))
    db.add(quote)
    try:
        db.flush()
        add_lines(db, quote.id, quote.bom_id, payload.items)
        commit_or_conflict(db)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Quotation reference already exists or a link is invalid") from exc
    return quotation_response(get_quotation(db, workspace_id, quote.id))


def update_quotation(db: Session, workspace_id: int, quote_id: int, payload: QuotationUpdate):
    quote = get_quotation(db, workspace_id, quote_id)
    if quote.status != "draft":
        raise HTTPException(409, "Only draft quotations can be edited")
    changes = payload.model_dump(exclude_unset=True, exclude={"items"})
    date = changes.get("date", quote.date)
    valid_until = changes.get("valid_until", quote.valid_until)
    if valid_until is not None and valid_until < date:
        raise HTTPException(422, "valid_until must be on or after date")
    if changes.get("currency", quote.currency) != quote.currency and payload.items is None:
        raise HTTPException(422, "Provide items when changing currency")
    if payload.items is not None:
        validate_references(db, workspace_id, quote.supplier_id, quote.bom_id, payload.items)
    # Guard against a concurrent status change while editing.
    try:
        result = db.execute(update(Quotation).where(
            Quotation.id == quote_id, Quotation.workspace_id == workspace_id, Quotation.status == "draft",
        ).values(**changes, status="draft").execution_options(synchronize_session=False))
        if result.rowcount != 1:
            db.rollback()
            raise HTTPException(409, "Quotation is no longer a draft")
        if payload.items is not None:
            db.execute(delete(QuotationItem).where(QuotationItem.quotation_id == quote_id))
            add_lines(db, quote_id, quote.bom_id, payload.items)
        commit_or_conflict(db)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Quotation could not be updated") from exc
    return quotation_response(get_quotation(db, workspace_id, quote_id))


def change_status(db: Session, workspace_id: int, quote_id: int, new_status: str):
    quote = get_quotation(db, workspace_id, quote_id)
    old_status = quote.status
    if new_status not in NEXT_STATUSES[old_status]:
        raise HTTPException(409, f"Cannot move from {old_status} to {new_status}")
    result = db.execute(update(Quotation).where(
        Quotation.id == quote_id, Quotation.workspace_id == workspace_id, Quotation.status == old_status,
    ).values(status=new_status).execution_options(synchronize_session=False))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Quotation status changed; refresh and try again")
    commit_or_conflict(db)
    return quotation_response(get_quotation(db, workspace_id, quote_id))
