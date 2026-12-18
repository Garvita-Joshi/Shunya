"""Pydantic schemas for protected Phase C3 RBAC API routes (/api/v1/*)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class OrganisationDecisionRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED", "SUSPENDED"]
    reason: Optional[str] = Field(default=None, max_length=500)


class UserStatusRequest(BaseModel):
    is_active: bool


class AdminOrganisationUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    city: Optional[str] = Field(default=None, min_length=2, max_length=100)
    plan: Optional[str] = Field(default=None, min_length=2, max_length=60)


class PlatformSettingItem(BaseModel):
    key: str = Field(..., min_length=2, max_length=80)
    value: str = Field(..., max_length=500)
    description: Optional[str] = Field(default=None, max_length=255)


class PlatformSettingsUpdateRequest(BaseModel):
    settings: list[PlatformSettingItem] = Field(..., min_length=1)


class CreateWeddingRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=180)
    couple_names: str = Field(..., min_length=2, max_length=180)
    city: str = Field(default="Jaipur", max_length=100)
    venue: str = Field(default="Rambagh Palace Lawns", max_length=200)
    start_date: str = Field(..., min_length=4, max_length=20)
    end_date: str = Field(..., min_length=4, max_length=20)
    status: Literal["upcoming", "ongoing", "completed"] = "upcoming"


class CreateFunctionRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    event_date: str = Field(..., min_length=4, max_length=20)
    start_time: str = Field(default="19:00", max_length=16)
    end_time: str = Field(default="23:00", max_length=16)
    venue: str = Field(..., min_length=2, max_length=200)
    notes: str = Field(default="", max_length=500)


class CreateEmployeeRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=160)
    email: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=32)
    designation: str = Field(default="Coordinator", max_length=120)
    password: str = Field(..., min_length=8, max_length=128)


class CreateEmployeeAssignmentRequest(BaseModel):
    employee_user_id: int
    function_id: Optional[int] = None
    assignment_role: Literal["head", "member"] = "member"
    responsibility: str = Field(..., min_length=2, max_length=255)
    schedule_notes: str = Field(default="", max_length=300)


class CreateInvitationRequest(BaseModel):
    invite_type: Literal["bride", "groom", "guest"]
    intended_name: str = Field(..., min_length=2, max_length=160)
    intended_email: Optional[str] = Field(default=None, max_length=255)
    intended_phone: Optional[str] = Field(default=None, max_length=32)
    guest_profile_id: Optional[int] = None
    expiry_hours: Optional[int] = Field(default=None, ge=1, le=720)


class CreateCoupleGuestInviteRequest(BaseModel):
    intended_name: str = Field(..., min_length=2, max_length=160)
    intended_email: Optional[str] = Field(default=None, max_length=255)
    intended_phone: Optional[str] = Field(default=None, max_length=32)
    guest_profile_id: Optional[int] = None
    expiry_hours: Optional[int] = Field(default=None, ge=1, le=720)


class CreateGuestProfileRequest(BaseModel):
    solver_guest_id: int = Field(..., ge=1)
    full_name: str = Field(..., min_length=2, max_length=160)
    email: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=32)
    family_id: Optional[str] = Field(default=None, max_length=48)
    wheelchair: bool = False
    elderly: bool = False
    grandparent: bool = False
    prefers_warm: bool = False
    vip: bool = False


class UpdateGuestProfileFlagsRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    family_id: Optional[str] = Field(default=None, max_length=48)
    wheelchair: Optional[bool] = None
    elderly: Optional[bool] = None
    grandparent: Optional[bool] = None
    prefers_warm: Optional[bool] = None
    vip: Optional[bool] = None


class GuestRSVPUpdateRequest(BaseModel):
    rsvp_status: Literal["pending", "confirmed", "declined"]


class UpdateWeddingRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=180)
    couple_names: Optional[str] = Field(default=None, min_length=2, max_length=180)
    city: Optional[str] = Field(default=None, max_length=100)
    venue: Optional[str] = Field(default=None, max_length=200)
    start_date: Optional[str] = Field(default=None, min_length=4, max_length=20)
    end_date: Optional[str] = Field(default=None, min_length=4, max_length=20)
    status: Optional[Literal["upcoming", "ongoing", "completed"]] = None
    progress_pct: Optional[int] = Field(default=None, ge=0, le=100)


class UpdateFunctionRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    event_date: Optional[str] = Field(default=None, min_length=4, max_length=20)
    start_time: Optional[str] = Field(default=None, max_length=16)
    end_time: Optional[str] = Field(default=None, max_length=16)
    venue: Optional[str] = Field(default=None, min_length=2, max_length=200)
    status: Optional[Literal["scheduled", "in_progress", "completed", "cancelled"]] = None
    notes: Optional[str] = Field(default=None, max_length=500)


class CreateTaskRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=180)
    description: str = Field(default="", max_length=2000)
    function_id: Optional[int] = None
    assigned_to_user_id: Optional[int] = None
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    due_date: Optional[str] = Field(default=None, max_length=24)


class UpdateTaskRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=180)
    description: Optional[str] = Field(default=None, max_length=2000)
    assigned_to_user_id: Optional[int] = None
    priority: Optional[Literal["low", "medium", "high", "urgent"]] = None
    status: Optional[Literal["pending", "in_progress", "completed"]] = None
    due_date: Optional[str] = Field(default=None, max_length=24)


class CreateAnnouncementRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=180)
    body: str = Field(..., min_length=2, max_length=3000)
    audience: Literal["all", "couple", "guests", "staff"] = "all"


class SolveWeddingSeatingRequest(BaseModel):
    solver: Literal["cpsat", "greedy"] = "cpsat"
    time_limit_seconds: float = Field(default=6.0, ge=0.5, le=30.0)
    expected_version: Optional[int] = Field(default=None, ge=1)


class CoupleUpdateWeddingRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=180)
    couple_names: Optional[str] = Field(default=None, min_length=2, max_length=180)
    venue: Optional[str] = Field(default=None, min_length=2, max_length=200)


class CreateSeatingPreferenceRequest(BaseModel):
    guest_profile_id: Optional[int] = None
    guest_name: str = Field(..., min_length=2, max_length=160)
    family_grouping_note: str = Field(default="", max_length=255)
    elderly_comfort: bool = False
    wheelchair_accessible: bool = False
    conflict_note: str = Field(default="", max_length=255)


class UpdateSeatingPreferenceRequest(BaseModel):
    status: Literal["pending", "reviewed", "applied"]
