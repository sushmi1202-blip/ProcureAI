import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.models import Bom, BomImportPreview, BomItem
from app.schemas.bom import (
    BomDetail, BomImportRequest, BomItemResponse, BomPreviewResponse, BomSummary,
)
from app.services.bom_parser import BomFileError, parse_bom


PREVIEW_MINUTES = 15
MAX_PENDING_PREVIEWS = 10


def now_utc():
    return datetime.now(timezone.utc)


def hash_preview_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def preview_bom(db: Session, workspace_id: int, user_id: int, filename: str, suffix: str, data: bytes):
    try:
        rows, errors, truncated = parse_bom(data, suffix)
    except BomFileError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    response = BomPreviewResponse(
        filename=filename, valid=not errors and not truncated, rows=rows,
        errors=errors, errors_truncated=truncated,
    )
    if not response.valid:
        return response

    now = now_utc()
    db.execute(delete(BomImportPreview).where(BomImportPreview.expires_at <= now))
    pending = db.scalar(select(func.count()).select_from(BomImportPreview).where(
        BomImportPreview.user_id == user_id, BomImportPreview.workspace_id == workspace_id,
        BomImportPreview.consumed_at.is_(None),
    ))
    if pending >= MAX_PENDING_PREVIEWS:
        db.rollback()
        raise HTTPException(status_code=429, detail="Too many pending previews. Try again after they expire.")
    token = secrets.token_urlsafe(32)
    expires = now + timedelta(minutes=PREVIEW_MINUTES)
    db.add(BomImportPreview(
        token_hash=hash_preview_token(token), workspace_id=workspace_id, user_id=user_id,
        filename=filename, items_json=[row.model_dump() for row in rows], expires_at=expires,
    ))
    db.commit()
    response.preview_token = token
    response.expires_at = expires
    return response


def bom_summary(bom: Bom, item_count: int) -> BomSummary:
    created_at = bom.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return BomSummary(
        id=bom.id, workspace_id=bom.workspace_id, name=bom.name, filename=bom.filename,
        created_by=bom.created_by, created_at=created_at, item_count=item_count,
    )


def bom_detail(bom: Bom) -> BomDetail:
    items = [
        BomItemResponse(id=item.id, name=item.name, quantity=format(item.quantity, "f"), unit=item.unit)
        for item in sorted(bom.items, key=lambda item: item.id)
    ]
    return BomDetail(**bom_summary(bom, len(items)).model_dump(), items=items)


def import_bom(db: Session, workspace_id: int, user_id: int, payload: BomImportRequest) -> BomDetail:
    now = now_utc()
    # Claim the preview atomically so two requests cannot import it twice.
    claim = update(BomImportPreview).where(
        BomImportPreview.token_hash == hash_preview_token(payload.preview_token),
        BomImportPreview.workspace_id == workspace_id, BomImportPreview.user_id == user_id,
        BomImportPreview.expires_at > now, BomImportPreview.consumed_at.is_(None),
    ).values(consumed_at=now).returning(BomImportPreview.filename, BomImportPreview.items_json)
    preview = db.execute(claim.execution_options(synchronize_session=False)).first()
    if preview is None:
        db.rollback()
        raise HTTPException(status_code=404, detail="Preview unavailable or expired")
    filename, rows = preview
    try:
        bom = Bom(workspace_id=workspace_id, created_by=user_id, name=payload.name, filename=filename)
        db.add(bom)
        db.flush()
        for row in rows:
            db.add(BomItem(
                bom_id=bom.id, name=row["name"], quantity=Decimal(row["quantity"]), unit=row["unit"],
            ))
        db.flush()
        result = bom_detail(bom)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def list_boms(db: Session, workspace_id: int, offset: int, limit: int):
    count_items = select(func.count(BomItem.id)).where(BomItem.bom_id == Bom.id).scalar_subquery()
    total = db.scalar(select(func.count()).select_from(Bom).where(Bom.workspace_id == workspace_id))
    rows = db.execute(
        select(Bom, count_items).where(Bom.workspace_id == workspace_id)
        .order_by(Bom.created_at.desc(), Bom.id.desc()).offset(offset).limit(limit)
    ).all()
    return [bom_summary(bom, count) for bom, count in rows], total


def get_bom(db: Session, workspace_id: int, bom_id: int) -> BomDetail:
    bom = db.scalar(select(Bom).where(Bom.id == bom_id, Bom.workspace_id == workspace_id))
    if bom is None:
        raise HTTPException(status_code=404, detail="BOM not found")
    return bom_detail(bom)
