from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

RiskLevel = Literal["low", "medium", "high", "unknown"]


class RiskAssessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    supplier_id: Annotated[int, Field(strict=True, gt=0)]


class RiskRuleResult(BaseModel):
    code: str
    level: RiskLevel
    explanation: str
    evidence: dict[str, int | str | None]


class RiskDetails(BaseModel):
    version: str
    evaluated_on: date
    requested_by: int
    rules: list[RiskRuleResult]


class RiskResponse(BaseModel):
    id: int
    workspace_id: int
    supplier_id: int
    supplier_name: str
    rule_code: str
    level: RiskLevel
    reason: str
    assessed_at: datetime
    details: RiskDetails | None


class RiskPage(BaseModel):
    items: list[RiskResponse]
    total: int
    offset: int
    limit: int
