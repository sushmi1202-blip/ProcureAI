from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


SupplierName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Category = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
LeadDays = Annotated[int, Field(strict=True, ge=0, le=3650)]
Score = Annotated[int, Field(strict=True, ge=0, le=100)]
SupplierStatus = Literal["active", "inactive"]


class SupplierCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: SupplierName
    category: Category
    lead_days: LeadDays | None = None
    score: Score | None = None
    status: SupplierStatus = "active"


class SupplierUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: SupplierName | None = None
    category: Category | None = None
    lead_days: LeadDays | None = None
    score: Score | None = None
    status: SupplierStatus | None = None

    @model_validator(mode="after")
    def validate_changes(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update")
        for field in ("name", "category", "status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class SupplierResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    workspace_id: int
    name: str
    category: str
    lead_days: int | None
    score: int | None
    status: SupplierStatus
    created_at: datetime
    updated_at: datetime


class SupplierPage(BaseModel):
    items: list[SupplierResponse]
    total: int
    offset: int
    limit: int
