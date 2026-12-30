from typing import Literal

from pydantic import EmailStr, Field

from app.schemas.base import BaseSchema


class LoginIn(BaseSchema):
    email: EmailStr
    password: str
    device_name: str = Field(default="api", max_length=255)  # lets the user tell their logins apart


class TokenOut(BaseSchema):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
