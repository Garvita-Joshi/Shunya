"""SQLAlchemy 2.x ORM models for Shunya SaaS Authentication, Multi-Tenancy, and Weddings."""

from .auth_tokens import (
    AuditLog,
    AuthSession,
    Invitation,
    OTPVerification,
    PasswordResetToken,
)
from .organisation import (
    ORG_APPROVAL_STATUSES,
    EmployeeProfile,
    Organisation,
    OrganisationMembership,
)
from .rbac import Permission, Role, RolePermission
from .seed import (
    CANONICAL_PERMISSIONS,
    CANONICAL_ROLES,
    ROLE_PERMISSION_MAP,
    allocate_next_employee_code,
    normalize_org_code,
    seed_roles_and_permissions,
)
from .user import User
from .wedding import (
    EmployeeAssignment,
    GuestProfile,
    Wedding,
    WeddingFunction,
    WeddingMembership,
)
from .workflows import (
    Notification,
    PlatformSetting,
    SeatingPreference,
    SupportTicket,
    SupportTicketMessage,
    TASK_STATUSES,
    TICKET_CATEGORIES,
    TICKET_PRIORITIES,
    TICKET_STATUSES,
    WeddingAnnouncement,
    WeddingTask,
)

__all__ = [
    "AuditLog",
    "AuthSession",
    "CANONICAL_PERMISSIONS",
    "CANONICAL_ROLES",
    "EmployeeAssignment",
    "EmployeeProfile",
    "GuestProfile",
    "Invitation",
    "Notification",
    "ORG_APPROVAL_STATUSES",
    "OTPVerification",
    "Organisation",
    "OrganisationMembership",
    "PasswordResetToken",
    "Permission",
    "PlatformSetting",
    "ROLE_PERMISSION_MAP",
    "Role",
    "RolePermission",
    "SeatingPreference",
    "SupportTicket",
    "SupportTicketMessage",
    "TASK_STATUSES",
    "TICKET_CATEGORIES",
    "TICKET_PRIORITIES",
    "TICKET_STATUSES",
    "User",
    "Wedding",
    "WeddingAnnouncement",
    "WeddingFunction",
    "WeddingMembership",
    "WeddingTask",
    "allocate_next_employee_code",
    "normalize_org_code",
    "seed_roles_and_permissions",
]
