from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class BaseProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    email: str
    role: str
    full_name: str
    avatar_url: str | None
    is_verified: bool
    created_at: datetime
    updated_at: datetime


class StudentProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    email: str
    role: str
    full_name: str
    avatar_url: str | None
    is_verified: bool
    bio: str | None
    learning_goals: str | None
    created_at: datetime
    updated_at: datetime


class InstructorProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    email: str
    role: str
    full_name: str
    avatar_url: str | None
    is_verified: bool
    bio: str | None
    title: str | None
    expertise_areas: str | None
    linkedin_url: str | None
    created_at: datetime
    updated_at: datetime


class AdminProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    email: str
    role: str
    full_name: str
    avatar_url: str | None
    is_verified: bool
    department: str | None
    created_at: datetime
    updated_at: datetime


class BaseProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = None
    avatar_url: str | None = None


class StudentProfileUpdate(BaseProfileUpdate):
    bio: str | None = None
    learning_goals: str | None = None


class InstructorProfileUpdate(BaseProfileUpdate):
    bio: str | None = None
    title: str | None = None
    expertise_areas: str | None = None
    linkedin_url: str | None = None


class AdminProfileUpdate(BaseProfileUpdate):
    department: str | None = None
