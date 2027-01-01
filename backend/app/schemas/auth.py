import re

from pydantic import BaseModel, Field, SecretStr, field_validator


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("Enter a valid email address")
        return value


class WorkspaceMembership(BaseModel):
    workspace_id: int
    workspace_name: str
    role: str
    permissions: list[str]


class CurrentUser(BaseModel):
    id: int
    name: str
    email: str
    memberships: list[WorkspaceMembership]


class LoginResponse(BaseModel):
    user: CurrentUser
    csrf_token: str


class CsrfResponse(BaseModel):
    csrf_token: str


class WorkspaceAccessResponse(BaseModel):
    workspace_id: int
    role: str
    permissions: list[str]
