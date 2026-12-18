"""Pydantic v2 request and response schemas for Phase C authentication endpoints."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class OrganisationRegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    org_code: Optional[str] = Field(default=None, max_length=12)
    owner_name: str = Field(..., min_length=2, max_length=160)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=5, max_length=128)
    city: str = Field(default="Jaipur", max_length=100)
    contact_phone: Optional[str] = Field(default=None, max_length=32)


class CoupleRegisterRequest(BaseModel):
    role: Literal["bride", "groom"] = "bride"
    full_name: str = Field(..., min_length=2, max_length=160)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=5, max_length=128)
    wedding_title: Optional[str] = Field(default=None, max_length=180)
    couple_names: Optional[str] = Field(default=None, max_length=180)
    access_code: Optional[str] = Field(default=None, max_length=64)


class OrganisationLoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class EmployeeLoginRequest(BaseModel):
    employee_code: str = Field(..., min_length=5, max_length=32)
    password: str = Field(..., min_length=1, max_length=128)


class MemberLoginRequest(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class LogoutRequest(BaseModel):
    revoke_all: bool = False


class InvitationValidateRequest(BaseModel):
    access_code: str = Field(..., min_length=4, max_length=64)


class InvitationOnboardRequest(BaseModel):
    access_code: str = Field(..., min_length=4, max_length=64)
    destination: str = Field(..., min_length=3, max_length=255)
    channel: Literal["email", "sms"] = "sms"
    password: str = Field(..., min_length=5, max_length=128)
    full_name: Optional[str] = Field(default=None, max_length=160)


class PasswordResetRequestPayload(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)


class PasswordResetConfirmPayload(BaseModel):
    token: str = Field(..., min_length=10, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=128)


class PasswordChangePayload(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)
