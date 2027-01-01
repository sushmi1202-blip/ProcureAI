from datetime import date as Date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


QuoteStatus = Literal["draft", "received", "under_review", "accepted", "rejected"]
Currency = Literal["USD", "EUR", "GBP", "INR", "CAD", "AUD"]
PositiveId = Annotated[int, Field(strict=True, gt=0)]
Reference = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Unit = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
Quantity = Annotated[Decimal, Field(gt=0, le=Decimal("99999999.9999"), max_digits=12, decimal_places=4)]
MinorPrice = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000_000)]


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuotationLine(StrictInput):
    description: Description
    quantity: Quantity
    unit: Unit = "pcs"
    unit_price_minor: MinorPrice
    bom_item_id: PositiveId | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_float_quantity(cls, value):
        if isinstance(value, dict) and isinstance(value.get("quantity"), (float, bool)):
            raise ValueError("Send quantity as a decimal string or integer")
        return value


Lines = Annotated[list[QuotationLine], Field(min_length=1, max_length=500)]


class QuotationCreate(StrictInput):
    reference: Reference
    supplier_id: PositiveId
    bom_id: PositiveId | None = None
    currency: Currency = "USD"
    date: Date
    valid_until: Date | None = None
    items: Lines

    @model_validator(mode="after")
    def validate_dates(self):
        if self.valid_until is not None and self.valid_until < self.date:
            raise ValueError("valid_until must be on or after date")
        return self


class QuotationUpdate(StrictInput):
    reference: Reference | None = None
    currency: Currency | None = None
    date: Date | None = None
    valid_until: Date | None = None
    items: Lines | None = None

    @model_validator(mode="after")
    def validate_changes(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update")
        for field in ("reference", "currency", "date", "items"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class QuotationStatusChange(StrictInput):
    status: QuoteStatus


class QuotationLineResponse(BaseModel):
    id: int
    bom_item_id: int | None
    description: str
    quantity: str
    unit: str
    unit_price_minor: int
    line_total_minor: int


class QuotationSummary(BaseModel):
    id: int
    workspace_id: int
    supplier_id: int
    bom_id: int | None
    reference: str
    currency: str
    date: Date
    valid_until: Date | None
    status: QuoteStatus
    total_minor: int
    created_at: datetime
    updated_at: datetime


class QuotationDetail(QuotationSummary):
    items: list[QuotationLineResponse]


class QuotationPage(BaseModel):
    items: list[QuotationSummary]
    total: int
    offset: int
    limit: int
