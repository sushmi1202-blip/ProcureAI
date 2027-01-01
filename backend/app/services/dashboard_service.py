from collections import Counter, defaultdict
from datetime import timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import AuditEvent, Bom, BomItem, PurchaseOrder, Quotation, RiskAssessment, Supplier
from app.schemas.dashboard import ActivityItem, DashboardActivity, DashboardSummary, RecentRecord
from app.services.quotation_service import line_total_minor

QUOTE_STATUSES = ("draft", "received", "under_review", "accepted", "rejected")
ORDER_STATUSES = ("draft", "pending_approval", "approved", "ordered", "partially_received", "received", "cancelled")
RISK_LEVELS = ("low", "medium", "high", "unknown")
APPROVED_OR_LATER = {"approved", "ordered", "partially_received", "received"}


def status_counts(db, model, workspace_id, statuses):
    counts = dict.fromkeys(statuses, 0)
    for status, count in db.execute(select(model.status, func.count()).where(
        model.workspace_id == workspace_id).group_by(model.status)):
        counts[status] = count
    return counts


def total_minor(record):
    return sum(line_total_minor(line.quantity, line.unit_price_minor) for line in record.items)


def recent_record(record):
    return RecentRecord(id=record.id, reference=record.reference, supplier_id=record.supplier_id,
                        date=record.date, status=record.status, currency=record.currency, total_minor=total_minor(record))


def summary(db: Session, workspace_id: int):
    supplier_counts = status_counts(db, Supplier, workspace_id, ("active", "inactive"))
    supplier_counts["total"] = sum(supplier_counts.values())
    bom_count = db.scalar(select(func.count()).select_from(Bom).where(Bom.workspace_id == workspace_id))
    item_count = db.scalar(select(func.count()).select_from(BomItem).join(Bom).where(Bom.workspace_id == workspace_id))
    quote_counts = status_counts(db, Quotation, workspace_id, QUOTE_STATUSES)
    order_counts = status_counts(db, PurchaseOrder, workspace_id, ORDER_STATUSES)

    all_values, approved_values = defaultdict(int), defaultdict(int)
    recent_orders = []
    orders = db.scalars(select(PurchaseOrder).options(selectinload(PurchaseOrder.items)).where(
        PurchaseOrder.workspace_id == workspace_id).order_by(PurchaseOrder.created_at.desc(), PurchaseOrder.id.desc()))
    for index, order in enumerate(orders):
        value = total_minor(order)
        all_values[order.currency] += value
        if order.status in APPROVED_OR_LATER:
            approved_values[order.currency] += value
        if index < 5:
            recent_orders.append(recent_record(order))

    latest = {}
    risks = db.scalars(select(RiskAssessment).join(Supplier).where(Supplier.workspace_id == workspace_id)
                       .order_by(RiskAssessment.assessed_at.desc(), RiskAssessment.id.desc()))
    for risk in risks:
        latest.setdefault(risk.supplier_id, risk.level)
    risk_counts = dict.fromkeys(RISK_LEVELS, 0)
    for level, count in Counter(latest.values()).items():
        risk_counts[level] = count
    risk_counts["unknown"] += supplier_counts["total"] - len(latest)

    quotes = db.scalars(select(Quotation).options(selectinload(Quotation.items)).where(
        Quotation.workspace_id == workspace_id).order_by(Quotation.created_at.desc(), Quotation.id.desc()).limit(5))
    return DashboardSummary(suppliers=supplier_counts, boms={"total": bom_count, "items": item_count},
        quotations_by_status=quote_counts, purchase_orders_by_status=order_counts,
        purchase_order_value_minor_by_currency=dict(all_values),
        approved_or_later_value_minor_by_currency=dict(approved_values), supplier_risks_by_level=risk_counts,
        procurement={"open_quotations": quote_counts["received"] + quote_counts["under_review"],
                     "orders_pending_approval": order_counts["pending_approval"],
                     "orders_awaiting_receipt": order_counts["ordered"] + order_counts["partially_received"]},
        recent_quotations=[recent_record(q) for q in quotes], recent_purchase_orders=recent_orders)


def activity(db: Session, workspace_id: int, limit: int):
    events = []
    for model, kind, action in ((Quotation, "quotation", "created"), (PurchaseOrder, "purchase_order", "created")):
        for row in db.scalars(select(model).where(model.workspace_id == workspace_id).order_by(
                model.created_at.desc(), model.id.desc()).limit(limit)):
            events.append(ActivityItem(type=kind, entity_id=row.id, action=action, occurred_at=row.created_at))
    for row in db.scalars(select(RiskAssessment).join(Supplier).where(Supplier.workspace_id == workspace_id)
                          .order_by(RiskAssessment.assessed_at.desc(), RiskAssessment.id.desc()).limit(limit)):
        events.append(ActivityItem(type="risk_assessment", entity_id=row.id, action="assessed", occurred_at=row.assessed_at))
    for row in db.scalars(select(AuditEvent).where(AuditEvent.workspace_id == workspace_id,
            AuditEvent.entity_type == "purchase_order", (AuditEvent.action.startswith("status:") |
            AuditEvent.action.startswith("date:"))).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(limit)):
        events.append(ActivityItem(type="purchase_order", entity_id=row.entity_id or "", action=row.action, occurred_at=row.created_at))

    def utc_time(event):
        stamp = event.occurred_at
        return stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp.astimezone(timezone.utc)

    events.sort(key=utc_time, reverse=True)
    return DashboardActivity(items=events[:limit])
