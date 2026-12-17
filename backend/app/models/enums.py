from __future__ import annotations

from enum import StrEnum


class PlatformRole(StrEnum):
    STUDENT = "student"
    TEACHER = "teacher"
    ASSISTANT = "assistant"
    ADMIN = "admin"


class UserStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


class ApplicationStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class CourseRole(StrEnum):
    INSTRUCTOR = "instructor"
    ASSISTANT = "assistant"
    STUDENT = "student"


class MemberStatus(StrEnum):
    ACTIVE = "active"
    LEFT = "left"


class InviteTargetRole(StrEnum):
    STUDENT = "student"
    ASSISTANT = "assistant"


class InviteCodeStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


class MaterialStatus(StrEnum):
    PROCESSING = "processing"
    AVAILABLE = "available"
    FAILED = "failed"
    OFFLINED = "offlined"


class SegmentKind(StrEnum):
    TITLE = "title"
    BODY = "body"


class AccessAction(StrEnum):
    VIEW = "view"
    DOWNLOAD = "download"
