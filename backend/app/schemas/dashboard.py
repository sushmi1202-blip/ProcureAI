from datetime import date as Date, datetime
from typing import Literal

from pydantic import BaseModel


class RecentRecord(BaseModel):
    id: int
    reference: str
    supplier_id: int
    date: Date
    status: str
    currency: str
    total_minor: int


class DashboardSummary(BaseModel):
    suppliers: dict[str, int]
    boms: dict[str, int]
    quotations_by_status: dict[str, int]
    purchase_orders_by_status: dict[str, int]
    purchase_order_value_minor_by_currency: dict[str, int]
    approved_or_later_value_minor_by_currency: dict[str, int]
    supplier_risks_by_level: dict[str, int]
    procurement: dict[str, int]
    recent_quotations: list[RecentRecord]
    recent_purchase_orders: list[RecentRecord]


class ActivityItem(BaseModel):
    type: Literal["quotation", "purchase_order", "risk_assessment"]
    entity_id: int | str
    action: str
    occurred_at: datetime


class DashboardActivity(BaseModel):
    items: list[ActivityItem]
