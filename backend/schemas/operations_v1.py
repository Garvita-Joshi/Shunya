"""Pydantic schemas for Phase E Complete Wedding Operations (/api/v1/ops/*)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class WeddingLifecycleUpdateRequest(BaseModel):
    status: Optional[Literal["planning", "upcoming", "ongoing", "completed", "cancelled"]] = None
    title: Optional[str] = Field(default=None, min_length=2, max_length=180)
    couple_names: Optional[str] = Field(default=None, min_length=2, max_length=180)
    city: Optional[str] = Field(default=None, max_length=100)
    venue: Optional[str] = Field(default=None, max_length=200)
    start_date: Optional[str] = Field(default=None, min_length=4, max_length=20)
    end_date: Optional[str] = Field(default=None, min_length=4, max_length=20)
    description: Optional[str] = Field(default=None, max_length=4000)
    contact_email: Optional[str] = Field(default=None, max_length=255)
    contact_phone: Optional[str] = Field(default=None, max_length=32)
    operational_notes: Optional[str] = Field(default=None, max_length=4000)
    archive: Optional[bool] = None


class CreateVenueRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    address: str = Field(default="", max_length=400)
    map_url: str = Field(default="", max_length=500)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    venue_type: str = Field(default="Banquet Lawn", max_length=64)
    capacity: int = Field(default=200, ge=1, le=50000)
    contact_name: str = Field(default="", max_length=120)
    contact_phone: str = Field(default="", max_length=32)
    facilities: list[str] = Field(default_factory=list)
    accessibility_info: str = Field(default="", max_length=300)
    notes: str = Field(default="", max_length=500)


class UpdateVenueRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=180)
    address: Optional[str] = Field(default=None, max_length=400)
    map_url: Optional[str] = Field(default=None, max_length=500)
    venue_type: Optional[str] = Field(default=None, max_length=64)
    capacity: Optional[int] = Field(default=None, ge=1, le=50000)
    contact_name: Optional[str] = Field(default=None, max_length=120)
    contact_phone: Optional[str] = Field(default=None, max_length=32)
    facilities: Optional[list[str]] = None
    accessibility_info: Optional[str] = Field(default=None, max_length=300)
    notes: Optional[str] = Field(default=None, max_length=500)


class CreateOpsFunctionRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    event_date: str = Field(..., min_length=4, max_length=20)
    start_time: str = Field(default="19:00", max_length=16)
    end_time: str = Field(default="23:00", max_length=16)
    venue_id: Optional[int] = None
    venue: Optional[str] = Field(default=None, max_length=200)
    location_address: str = Field(default="", max_length=300)
    expected_attendance: int = Field(default=150, ge=1, le=50000)
    instructions: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=500)


class CreateFamilyGroupRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=48)
    family_name: str = Field(..., min_length=2, max_length=160)
    representative_name: str = Field(default="", max_length=160)
    representative_phone: str = Field(default="", max_length=32)
    relationship_notes: str = Field(default="", max_length=300)
    seating_preference_note: str = Field(default="", max_length=300)


class GuestCsvImportRequest(BaseModel):
    csv_text: str = Field(..., min_length=3, max_length=500000)
    preview: bool = True


class UpdateGuestDetailRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    phone: Optional[str] = Field(default=None, max_length=32)
    email: Optional[str] = Field(default=None, max_length=255)
    family_id: Optional[str] = Field(default=None, max_length=48)
    family_group_id: Optional[int] = None
    relationship_category: Optional[str] = Field(default=None, max_length=64)
    rsvp_status: Optional[Literal["invited", "pending", "accepted", "declined", "maybe"]] = None
    accompanying_count: Optional[int] = Field(default=None, ge=0, le=20)
    dietary_preference: Optional[str] = Field(default=None, max_length=120)
    accessibility_needs: Optional[str] = Field(default=None, max_length=160)
    notes: Optional[str] = Field(default=None, max_length=400)
    is_active: Optional[bool] = None


class AssignFunctionGuestsRequest(BaseModel):
    guest_profile_ids: list[int] = Field(..., min_length=1)


class GuestFunctionRSVPRequest(BaseModel):
    rsvp_status: Literal["invited", "pending", "accepted", "declined", "maybe"]
    accompanying_count: int = Field(default=0, ge=0, le=20)
    dietary_note: str = Field(default="", max_length=200)


class UpdateOpsTaskRequest(BaseModel):
    status: Optional[
        Literal["not_started", "pending", "in_progress", "blocked", "completed", "cancelled"]
    ] = None
    priority: Optional[Literal["low", "medium", "high", "urgent"]] = None
    assigned_to_user_id: Optional[int] = None
    start_date: Optional[str] = Field(default=None, max_length=24)
    due_date: Optional[str] = Field(default=None, max_length=24)
    progress_notes: Optional[str] = Field(default=None, max_length=2000)
    blocker_note: Optional[str] = Field(default=None, max_length=500)


class CreateVendorRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    category: str = Field(default="caterer", max_length=64)
    contact_person: str = Field(default="", max_length=160)
    phone: str = Field(default="", max_length=32)
    email: str = Field(default="", max_length=255)
    address: str = Field(default="", max_length=300)
    services_provided: str = Field(default="", max_length=2000)
    assigned_function_ids: list[int] = Field(default_factory=list)
    contract_ref: str = Field(default="", max_length=120)
    booking_status: Literal["inquiry", "shortlisted", "booked", "completed", "cancelled"] = "shortlisted"
    payment_status: Literal["unpaid", "advance_paid", "partially_paid", "paid"] = "unpaid"
    agreed_amount_inr: int = Field(default=0, ge=0)
    advance_amount_inr: int = Field(default=0, ge=0)
    payment_due_date: str = Field(default="", max_length=24)
    notes: str = Field(default="", max_length=2000)


class UpdateVendorRequest(BaseModel):
    booking_status: Optional[Literal["inquiry", "shortlisted", "booked", "completed", "cancelled"]] = None
    payment_status: Optional[Literal["unpaid", "advance_paid", "partially_paid", "paid"]] = None
    agreed_amount_inr: Optional[int] = Field(default=None, ge=0)
    advance_amount_inr: Optional[int] = Field(default=None, ge=0)
    payment_due_date: Optional[str] = Field(default=None, max_length=24)
    contract_ref: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=2000)


class UpsertBudgetRequest(BaseModel):
    total_planned_budget_inr: int = Field(..., ge=0)
    currency: str = Field(default="INR", max_length=8)
    notes: str = Field(default="", max_length=500)


class CreateBudgetItemRequest(BaseModel):
    vendor_id: Optional[int] = None
    category: str = Field(default="venue", max_length=64)
    title: str = Field(..., min_length=2, max_length=180)
    planned_amount_inr: int = Field(default=0, ge=0)
    estimated_amount_inr: int = Field(default=0, ge=0)
    actual_amount_inr: int = Field(default=0, ge=0)
    advance_paid_inr: int = Field(default=0, ge=0)
    payment_date: str = Field(default="", max_length=24)
    payment_status: Literal["pending", "advance_paid", "paid"] = "pending"
    notes: str = Field(default="", max_length=500)


class UpdateBudgetItemRequest(BaseModel):
    planned_amount_inr: Optional[int] = Field(default=None, ge=0)
    estimated_amount_inr: Optional[int] = Field(default=None, ge=0)
    actual_amount_inr: Optional[int] = Field(default=None, ge=0)
    advance_paid_inr: Optional[int] = Field(default=None, ge=0)
    payment_date: Optional[str] = Field(default=None, max_length=24)
    payment_status: Optional[Literal["pending", "advance_paid", "paid"]] = None
    notes: Optional[str] = Field(default=None, max_length=500)


class FunctionSeatingSolveRequest(BaseModel):
    solver: Literal["cpsat", "greedy"] = "cpsat"
    function_id: Optional[int] = None
    time_limit_seconds: float = Field(default=8.0, ge=0.5, le=30.0)
