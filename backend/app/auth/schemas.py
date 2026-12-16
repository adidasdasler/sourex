import uuid

from pydantic import BaseModel, EmailStr, Field, field_validator


class RequestCodeIn(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def lower(cls, v: str) -> str:
        return v.strip().lower()


class VerifyCodeIn(RequestCodeIn):
    code: str = Field(pattern=r"^\d{6}$")


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    phone: str | None
    name: str | None
    is_admin: bool

    model_config = {"from_attributes": True}


class UserUpdateIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, pattern=r"^\+7\d{10}$")
