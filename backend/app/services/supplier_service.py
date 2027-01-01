from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Supplier
from app.schemas.supplier import SupplierCreate, SupplierUpdate


def get_supplier(db: Session, workspace_id: int, supplier_id: int) -> Supplier:
    supplier = db.scalar(select(Supplier).where(
        Supplier.workspace_id == workspace_id, Supplier.id == supplier_id,
    ))
    if supplier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found")
    return supplier


def list_suppliers(
    db: Session, workspace_id: int, *, q: str | None, category: str | None,
    supplier_status: str | None, offset: int, limit: int,
) -> tuple[list[Supplier], int]:
    query = select(Supplier).where(Supplier.workspace_id == workspace_id)
    if q and q.strip():
        query = query.where(Supplier.name.icontains(q.strip(), autoescape=True))
    if category:
        query = query.where(func.lower(Supplier.category) == category.strip().lower())
    if supplier_status:
        query = query.where(Supplier.status == supplier_status)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(func.lower(Supplier.name), Supplier.id).offset(offset).limit(limit)).all()
    return list(rows), total


def ensure_unique_name(db: Session, workspace_id: int, name: str, exclude_id: int | None = None):
    query = select(Supplier.id).where(
        Supplier.workspace_id == workspace_id, func.lower(Supplier.name) == name.lower(),
    )
    if exclude_id is not None:
        query = query.where(Supplier.id != exclude_id)
    if db.scalar(query) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Supplier name already exists in this workspace")


def save_supplier(db: Session, supplier: Supplier) -> Supplier:
    db.add(supplier)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Supplier could not be saved due to a database conflict") from exc
    db.refresh(supplier)
    return supplier


def create_supplier(db: Session, workspace_id: int, payload: SupplierCreate) -> Supplier:
    ensure_unique_name(db, workspace_id, payload.name)
    return save_supplier(db, Supplier(workspace_id=workspace_id, **payload.model_dump()))


def update_supplier(db: Session, workspace_id: int, supplier_id: int, payload: SupplierUpdate) -> Supplier:
    supplier = get_supplier(db, workspace_id, supplier_id)
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes:
        ensure_unique_name(db, workspace_id, changes["name"], exclude_id=supplier_id)
    for field, value in changes.items():
        setattr(supplier, field, value)
    return save_supplier(db, supplier)
