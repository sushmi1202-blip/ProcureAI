from datetime import date as Date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

OrderStatus = Literal["draft", "pending_approval", "approved", "ordered", "partially_received", "received", "cancelled"]
PositiveId = Annotated[int, Field(strict=True, gt=0)]


class OrderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PurchaseOrderCreate(OrderInput):
    quotation_id: PositiveId
    supplier_id: PositiveId | None = None
    date: Date | None = None


class PurchaseOrderUpdate(OrderInput):
    date: Date


class PurchaseOrderStatusChange(OrderInput):
    status: OrderStatus


class OrderLineResponse(BaseModel):
    id: int
    description: str
    quantity: str
    unit: str
    unit_price_minor: int
    line_total_minor: int


class PurchaseOrderSummary(BaseModel):
    id: int
    workspace_id: int
    quotation_id: int
    supplier_id: int
    reference: str
    currency: str
    date: Date
    status: OrderStatus
    approved_by: int | None
    total_minor: int
    created_at: datetime
    updated_at: datetime


class PurchaseOrderDetail(PurchaseOrderSummary):
    items: list[OrderLineResponse]


class PurchaseOrderPage(BaseModel):
    items: list[PurchaseOrderSummary]
    total: int
    offset: int
    limit: int
