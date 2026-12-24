from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CourseRoleLiteral = Literal["instructor", "assistant", "student"]
InviteTargetLiteral = Literal["student", "assistant"]
EffectiveInviteStatusLiteral = Literal["active", "disabled", "expired"]


class CourseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=2000)


class CourseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=2000)


class CourseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    description: str | None = None
    owner_id: int
    created_at: datetime
    updated_at: datetime
    my_course_role: CourseRoleLiteral | None = None


class InviteCodeCreate(BaseModel):
    target_role: InviteTargetLiteral


class InviteCodeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    course_id: int
    code: str
    target_role: InviteTargetLiteral
    status: EffectiveInviteStatusLiteral
    expires_at: datetime
    used_count: int
    created_by: int
    created_at: datetime


class JoinCourseRequest(BaseModel):
    code: str = Field(min_length=1, max_length=64)


class JoinCourseResponse(BaseModel):
    course_id: int
    course_name: str
    course_role: CourseRoleLiteral
    status: Literal["active"]
    already_member: bool = False


class MemberAddRequest(BaseModel):
    user_id: int = Field(ge=1)
    course_role: Literal["assistant", "student"]


class MemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    username: str
    course_role: CourseRoleLiteral
    status: Literal["active", "left"]
    joined_at: datetime
    left_at: datetime | None = None
