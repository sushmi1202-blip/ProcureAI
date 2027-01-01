from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


BomName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class PreviewRow(BaseModel):
    row: int
    name: str
    quantity: str
    unit: str


class RowError(BaseModel):
    row: int
    field: str
    message: str


class BomPreviewResponse(BaseModel):
    filename: str
    valid: bool
    rows: list[PreviewRow]
    errors: list[RowError]
    errors_truncated: bool
    preview_token: str | None = None
    expires_at: datetime | None = None


class BomImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: BomName
    preview_token: str = Field(min_length=43, max_length=43, pattern=r"^[A-Za-z0-9_-]+$")


class BomItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    quantity: str
    unit: str


class BomSummary(BaseModel):
    id: int
    workspace_id: int
    name: str
    filename: str | None
    created_by: int
    created_at: datetime
    item_count: int


class BomDetail(BomSummary):
    items: list[BomItemResponse]


class BomPage(BaseModel):
    items: list[BomSummary]
    total: int
    offset: int
    limit: int
