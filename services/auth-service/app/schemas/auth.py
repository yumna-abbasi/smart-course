from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.user import UserRole


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str
    role: UserRole
    is_active: bool
    is_verified: bool
    created_at: datetime
    updated_at: datetime


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str = Field(min_length=8)
    full_name: str


class LoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=8)


class AccessTokenRead(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole
    user: UserRead
