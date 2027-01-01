from typing import Literal
from datetime import date as Date

from pydantic import BaseModel

RiskLevel = Literal["low", "medium", "high", "unknown"]
ComparisonSort = Literal["score", "price", "lead_time", "performance", "name"]


class ScoreComponent(BaseModel):
    weight: int
    score: str | None


class ComparablePrice(BaseModel):
    quotation_id: int
    reference: str
    currency: str
    total_minor: int
    date: Date
    valid_until: Date | None


class SupplierComparison(BaseModel):
    supplier_id: int
    name: str
    category: str
    status: str
    lead_days: int | None
    performance_score: int | None
    risk_level: RiskLevel | None
    risk_reason: str | None
    historical_spend_minor: dict[str, int]
    price: ComparablePrice | None
    price_unavailable_reason: str | None
    overall_score: str | None
    coverage_percent: int
    components: dict[str, ScoreComponent]


class ComparisonMethod(BaseModel):
    weights: dict[str, int]
    lowest_comparable_price_minor: int | None
    shortest_lead_days: int | None
    explanation: str


class ComparisonPage(BaseModel):
    anchor_quotation_id: int | None
    method: ComparisonMethod
    items: list[SupplierComparison]
    total: int
    offset: int
    limit: int


class ComparisonDetail(BaseModel):
    anchor_quotation_id: int | None
    method: ComparisonMethod
    supplier: SupplierComparison
