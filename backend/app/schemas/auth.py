from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

PlatformRoleLiteral = Literal["student", "teacher", "assistant", "admin"]
UserStatusLiteral = Literal["active", "disabled"]
ApplicationStatusLiteral = Literal["pending", "approved", "rejected"]


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    # 用户名或邮箱均可
    account: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    role: PlatformRoleLiteral
    status: UserStatusLiteral
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserRead


class TeacherApplicationCreate(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


class TeacherApplicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    reason: str | None = None
    status: ApplicationStatusLiteral
    reviewer_id: int | None = None
    reviewed_at: datetime | None = None
    created_at: datetime


class AdminUserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: PlatformRoleLiteral = "student"


class AdminUserUpdate(BaseModel):
    role: PlatformRoleLiteral | None = None
    status: UserStatusLiteral | None = None
