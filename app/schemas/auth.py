from pydantic import BaseModel
from pydantic import Field

from app.models import UserRole
from app.schemas.user import UserRead


class LoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=8)


class AccessTokenRead(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole
    user: UserRead
