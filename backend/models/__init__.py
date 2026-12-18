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

__all__ = [
    "AuditLog",
    "AuthSession",
    "CANONICAL_PERMISSIONS",
    "CANONICAL_ROLES",
    "EmployeeAssignment",
    "EmployeeProfile",
    "GuestProfile",
    "Invitation",
    "ORG_APPROVAL_STATUSES",
    "OTPVerification",
    "Organisation",
    "OrganisationMembership",
    "PasswordResetToken",
    "Permission",
    "ROLE_PERMISSION_MAP",
    "Role",
    "RolePermission",
    "User",
    "Wedding",
    "WeddingFunction",
    "WeddingMembership",
    "allocate_next_employee_code",
    "normalize_org_code",
    "seed_roles_and_permissions",
]
