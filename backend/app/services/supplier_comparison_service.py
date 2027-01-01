from collections import defaultdict
from fractions import Fraction

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import PurchaseOrder, Quotation, RiskAssessment, Supplier
from app.schemas.supplier_comparison import (
    ComparablePrice, ComparisonMethod, ScoreComponent, SupplierComparison,
)
from app.services.quotation_service import line_total_minor

WEIGHTS = {"price": 40, "lead_time": 25, "performance": 25, "risk": 10}
RISK_POINTS = {"low": 100, "medium": 60, "high": 20}
PRICE_STATUSES = {"received", "under_review", "accepted"}
SPEND_STATUSES = {"ordered", "partially_received", "received"}


def score_text(value: Fraction | None) -> str | None:
    if value is None:
        return None
    # Round nonnegative points to two decimal places without floats.
    hundredths = (2 * value.numerator * 100 + value.denominator) // (2 * value.denominator)
    return f"{hundredths // 100}.{hundredths % 100:02d}"


def normalized(text: str) -> str:
    return " ".join(text.casefold().split())


def item_signature(quote: Quotation):
    # Compare the full multiset of lines, including repeated lines.
    return sorted((normalized(line.description), line.unit.strip(), line.quantity)
                  for line in quote.items)


def quote_total(quote: Quotation) -> int:
    return sum(line_total_minor(line.quantity, line.unit_price_minor) for line in quote.items)


def load_comparisons(db: Session, workspace_id: int, anchor_id: int | None):
    suppliers = list(db.scalars(select(Supplier).where(Supplier.workspace_id == workspace_id).order_by(Supplier.id)))
    quotes = list(db.scalars(select(Quotation).options(selectinload(Quotation.items)).where(
        Quotation.workspace_id == workspace_id,
    ).order_by(Quotation.date.desc(), Quotation.id.desc())))
    anchor = None
    if anchor_id is not None:
        anchor = next((q for q in quotes if q.id == anchor_id), None)
        if anchor is None:
            raise HTTPException(404, "Reference quotation not found")
        if not anchor.items:
            raise HTTPException(422, "Reference quotation has no lines")
    signature = item_signature(anchor) if anchor else None
    candidates = defaultdict(list)
    for quote in quotes:
        if quote.status in PRICE_STATUSES and quote.items:
            candidates[quote.supplier_id].append(quote)

    prices, reasons = {}, {}
    for supplier in suppliers:
        matching = [q for q in candidates[supplier.id] if anchor and item_signature(q) == signature]
        comparable = [q for q in matching if q.currency == anchor.currency] if anchor else []
        if comparable:
            q = comparable[0]
            prices[supplier.id] = ComparablePrice(quotation_id=q.id, reference=q.reference,
                currency=q.currency, total_minor=quote_total(q), date=q.date, valid_until=q.valid_until)
        else:
            reasons[supplier.id] = ("reference_quotation_required" if not anchor else
                "no_eligible_quotation" if not candidates[supplier.id] else
                "currency_mismatch" if matching else "items_or_quantities_or_units_mismatch")

    risks = {}
    for risk in db.scalars(select(RiskAssessment).join(Supplier).where(Supplier.workspace_id == workspace_id)
                           .order_by(RiskAssessment.assessed_at.desc(), RiskAssessment.id.desc())):
        risks.setdefault(risk.supplier_id, risk)
    spending = defaultdict(lambda: defaultdict(int))
    orders = db.scalars(select(PurchaseOrder).options(selectinload(PurchaseOrder.items)).where(
        PurchaseOrder.workspace_id == workspace_id, PurchaseOrder.status.in_(SPEND_STATUSES),
    ))
    for order in orders:
        spending[order.supplier_id][order.currency] += sum(
            line_total_minor(line.quantity, line.unit_price_minor) for line in order.items)

    lowest = min((p.total_minor for p in prices.values()), default=None)
    shortest = min((s.lead_days for s in suppliers if s.lead_days is not None), default=None)
    method = ComparisonMethod(weights=WEIGHTS, lowest_comparable_price_minor=lowest,
        shortest_lead_days=shortest, explanation=(
            "Workspace-wide recorded data. Price = lowest comparable total / supplier total × 100. "
            "Lead time = (shortest days + 1) / (supplier days + 1) × 100. "
            "Performance uses the stored 0–100 score. Latest risk scores low 100, medium 60, high 20. "
            "Overall is the weighted mean of available components. Missing components are excluded. "
            "Historical spending uses ordered, partially received and received order values as a proxy, "
            "grouped by currency and excluded from scoring."
        ))
    results = []
    for supplier in suppliers:
        price, risk = prices.get(supplier.id), risks.get(supplier.id)
        values = dict.fromkeys(WEIGHTS)
        if price is not None:
            values["price"] = Fraction(100 if price.total_minor == 0 else 0) if lowest == 0 else Fraction(100 * lowest, price.total_minor)
        if supplier.lead_days is not None:
            values["lead_time"] = Fraction(100 * (shortest + 1), supplier.lead_days + 1)
        if supplier.score is not None:
            values["performance"] = Fraction(supplier.score)
        if risk and risk.level in RISK_POINTS:
            values["risk"] = Fraction(RISK_POINTS[risk.level])
        coverage = sum(WEIGHTS[k] for k, v in values.items() if v is not None)
        overall = sum((v * WEIGHTS[k] for k, v in values.items() if v is not None), Fraction(0)) / coverage if coverage else None
        results.append(SupplierComparison(supplier_id=supplier.id, name=supplier.name, category=supplier.category,
            status=supplier.status, lead_days=supplier.lead_days, performance_score=supplier.score,
            risk_level=risk.level if risk else None, risk_reason=risk.reason if risk else None,
            historical_spend_minor=dict(spending[supplier.id]), price=price,
            price_unavailable_reason=reasons.get(supplier.id), overall_score=score_text(overall),
            coverage_percent=coverage, components={k: ScoreComponent(weight=WEIGHTS[k], score=score_text(v))
                                                  for k, v in values.items()}))
    return results, method


def filter_sort_page(rows, *, q, category, status, risk, sort, offset, limit):
    rows = [r for r in rows if (not q or normalized(q) in normalized(r.name))
            and (not category or normalized(category) == normalized(r.category))
            and (not status or r.status == status) and (not risk or r.risk_level == risk)]
    def key(row):
        return {"score": lambda: Fraction(row.overall_score) if row.overall_score is not None else None,
                "price": lambda: row.price.total_minor if row.price else None,
                "lead_time": lambda: row.lead_days, "performance": lambda: row.performance_score,
                "name": lambda: normalized(row.name)}[sort]()
    present = [r for r in rows if key(r) is not None]
    missing = [r for r in rows if key(r) is None]
    present.sort(key=lambda r: (normalized(r.name), r.supplier_id))
    present.sort(key=key, reverse=sort in {"score", "performance"})
    missing.sort(key=lambda r: (normalized(r.name), r.supplier_id))
    ordered = present + missing
    return ordered[offset:offset + limit], len(ordered)
