from datetime import date, datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import PurchaseOrder, Quotation, RiskAssessment, Supplier
from app.schemas.risk import RiskDetails, RiskResponse, RiskRuleResult

SEVERITY = {"unknown": -1, "low": 0, "medium": 1, "high": 2}
ORDER_HISTORY_STATUSES = {"ordered", "partially_received", "received", "cancelled"}


def rule(code, level, explanation, **evidence):
    return RiskRuleResult(code=code, level=level, explanation=explanation, evidence=evidence)


def evaluate_rules(supplier: Supplier, quotations, orders, today: date):
    rules = []
    days, score = supplier.lead_days, supplier.score
    if days is None:
        rules.append(rule("lead_time", "unknown", "Delivery lead time is missing.", days=None))
    else:
        level = "low" if days <= 14 else "medium" if days <= 30 else "high"
        rules.append(rule("lead_time", level, f"Recorded lead time is {days} days. Up to 14 is low, 15–30 medium, over 30 high.", days=days))

    if score is None:
        rules.append(rule("performance", "unknown", "Supplier performance score is missing.", score=None))
    else:
        level = "low" if score >= 90 else "medium" if score >= 75 else "high"
        rules.append(rule("performance", level, f"Recorded performance is {score}/100. At least 90 is low, 75–89 medium, below 75 high.", score=score))

    if supplier.status == "inactive":
        rules.append(rule("supplier_status", "high", "Supplier is inactive.", status=supplier.status))
    else:
        rules.append(rule("supplier_status", "unknown", "Supplier is active. Active status alone does not establish risk.", status=supplier.status))

    missing = [name for name in ("name", "category", "lead_days", "score")
               if getattr(supplier, name) is None or (isinstance(getattr(supplier, name), str) and not getattr(supplier, name).strip())]
    if missing:
        rules.append(rule("completeness", "unknown", "Supplier information is incomplete: " + ", ".join(missing) + ".",
                          missing_fields=", ".join(missing)))
    else:
        rules.append(rule("completeness", "low", "Required supplier information is present.", missing_fields=""))

    open_quotes = [q for q in quotations if q.status in {"received", "under_review"}]
    expired = sum(q.valid_until is not None and q.valid_until < today for q in open_quotes)
    undated = sum(q.valid_until is None for q in open_quotes)
    if expired:
        level, explanation = "medium", "At least one open quotation has passed its validity date."
    elif not open_quotes or undated:
        level, explanation = "unknown", "No open quotations, or some open quotations have no validity date."
    else:
        level, explanation = "low", "All open quotations have a validity date of today or later."
    rules.append(rule("quotation_validity", level, explanation, open_count=len(open_quotes), expired_count=expired, missing_dates=undated))

    history = [o for o in orders if o.status in ORDER_HISTORY_STATUSES]
    cancelled = sum(o.status == "cancelled" for o in history)
    if len(history) < 3:
        level, explanation = "unknown", "Fewer than three ordered, received or cancelled orders are available."
    elif cancelled * 2 >= len(history):
        level, explanation = "high", "At least half of the recorded order history is cancelled."
    elif cancelled * 4 >= len(history):
        level, explanation = "medium", "At least one quarter and less than half of the recorded order history is cancelled."
    else:
        level, explanation = "low", "Less than one quarter of the recorded order history is cancelled."
    rules.append(rule("order_cancellations", level, explanation, order_count=len(history), cancelled_count=cancelled))
    overall = max((r.level for r in rules), key=SEVERITY.get, default="unknown")
    return overall, rules


def assessment_response(row: RiskAssessment) -> RiskResponse:
    return RiskResponse(id=row.id, workspace_id=row.supplier.workspace_id, supplier_id=row.supplier_id,
        supplier_name=row.supplier.name, rule_code=row.rule_code, level=row.level, reason=row.reason,
        assessed_at=row.assessed_at, details=row.details)


def assess_supplier(db: Session, workspace_id: int, supplier_id: int, user_id: int):
    supplier = db.scalar(select(Supplier).where(Supplier.id == supplier_id, Supplier.workspace_id == workspace_id))
    if supplier is None:
        raise HTTPException(404, "Supplier not found")
    quotes = db.scalars(select(Quotation).where(Quotation.workspace_id == workspace_id, Quotation.supplier_id == supplier_id)).all()
    orders = db.scalars(select(PurchaseOrder).where(PurchaseOrder.workspace_id == workspace_id, PurchaseOrder.supplier_id == supplier_id)).all()
    now = datetime.now(timezone.utc)
    level, rules = evaluate_rules(supplier, quotes, orders, now.date())
    details = RiskDetails(version="rules_v1", evaluated_on=now.date(), requested_by=user_id, rules=rules)
    determining = [r.code for r in rules if r.level == level]
    row = RiskAssessment(supplier_id=supplier_id, rule_code="rules_v1", level=level,
        reason=f"Overall {level} risk. Highest applicable rules: {', '.join(determining)}.",
        assessed_at=now, details=details.model_dump(mode="json"))
    db.add(row)
    db.commit()
    db.refresh(row)
    return assessment_response(row)


def get_assessment(db: Session, workspace_id: int, assessment_id: int):
    row = db.scalar(select(RiskAssessment).join(Supplier).options(joinedload(RiskAssessment.supplier)).where(
        Supplier.workspace_id == workspace_id, RiskAssessment.id == assessment_id))
    if row is None:
        raise HTTPException(404, "Risk assessment not found")
    return assessment_response(row)


def list_assessments(db: Session, workspace_id: int, supplier_id: int | None, level: str | None, offset: int, limit: int):
    query = select(RiskAssessment).join(Supplier).where(Supplier.workspace_id == workspace_id)
    if supplier_id is not None:
        query = query.where(RiskAssessment.supplier_id == supplier_id)
    if level is not None:
        query = query.where(RiskAssessment.level == level)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.options(joinedload(RiskAssessment.supplier)).order_by(
        RiskAssessment.assessed_at.desc(), RiskAssessment.id.desc()).offset(offset).limit(limit))
    return [assessment_response(row) for row in rows], total
