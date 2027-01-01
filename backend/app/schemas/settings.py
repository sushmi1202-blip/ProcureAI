from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

ProfileName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
WorkspaceName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: ProfileName


class WorkspaceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: WorkspaceName


class ProfileResponse(BaseModel):
    id: int
    name: str
    email: str


class WorkspaceResponse(BaseModel):
    id: int
    name: str
    role: str
    created_at: datetime
    updated_at: datetime
