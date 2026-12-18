"""Admin permissions (SRS 3.5) and the system roles every database starts with.

Every admin endpoint requires at least one permission
(``app.modules.audit.dependencies.require_permission``). An admin holds the
permissions of their role (``users.admin_role_id``); an admin without a role
holds none.

The system roles are seeded by migration ``e5f7a9b1c3d4``, which keeps a
frozen copy of ``SYSTEM_ROLES``: change a system role's permissions with a new
migration, then here (``reports.view`` was added by ``b2d4f6a8c0e1``).
"""

from enum import StrEnum
from typing import Final


class Permission(StrEnum):
    OVERVIEW_VIEW = "overview.view"
    MERCHANTS_VIEW = "merchants.view"
    MERCHANTS_APPROVE = "merchants.approve"  # approve, reject, suspend, reactivate
    COURIERS_VIEW = "couriers.view"
    COURIERS_APPROVE = "couriers.approve"  # approve, reject, suspend, reactivate
    CUSTOMERS_VIEW = "customers.view"
    CUSTOMERS_MANAGE = "customers.manage"  # suspend, reactivate
    ORDERS_VIEW = "orders.view"
    ORDERS_MANAGE = "orders.manage"  # cancel, fail, reassign, unlock the delivery code
    COMPLAINTS_MANAGE = "complaints.manage"
    FINANCE_VIEW = "finance.view"  # refunds, payouts, ledger balances
    FINANCE_PAYOUT = "finance.payout"  # create payouts and mark them paid
    SETTINGS_EDIT = "settings.edit"  # platform settings, zones, categories, promo codes
    REPORTS_VIEW = "reports.view"  # sales, performance and finance reports, CSV exports
    AUDIT_VIEW = "audit.view"
    ADMINS_MANAGE = "admins.manage"  # create admins, assign roles, deactivate


SUPER_ADMIN: Final = "super_admin"
OPERATIONS: Final = "operations"
FINANCE: Final = "finance"
SUPPORT: Final = "support"

ALL_PERMISSIONS: Final = frozenset(Permission)

# name -> (description, permissions)
SYSTEM_ROLES: Final[dict[str, tuple[str, frozenset[Permission]]]] = {
    SUPER_ADMIN: ("Everything, including admin accounts.", ALL_PERMISSIONS),
    OPERATIONS: (
        "Merchant and courier onboarding, customers, orders and complaints.",
        frozenset(
            {
                Permission.OVERVIEW_VIEW,
                Permission.MERCHANTS_VIEW,
                Permission.MERCHANTS_APPROVE,
                Permission.COURIERS_VIEW,
                Permission.COURIERS_APPROVE,
                Permission.CUSTOMERS_VIEW,
                Permission.CUSTOMERS_MANAGE,
                Permission.ORDERS_VIEW,
                Permission.ORDERS_MANAGE,
                Permission.COMPLAINTS_MANAGE,
                Permission.REPORTS_VIEW,
            }
        ),
    ),
    FINANCE: (
        "Refunds, payouts and the ledger; read-only elsewhere.",
        frozenset(
            {
                Permission.OVERVIEW_VIEW,
                Permission.MERCHANTS_VIEW,
                Permission.COURIERS_VIEW,
                Permission.CUSTOMERS_VIEW,
                Permission.ORDERS_VIEW,
                Permission.FINANCE_VIEW,
                Permission.FINANCE_PAYOUT,
                Permission.REPORTS_VIEW,
            }
        ),
    ),
    SUPPORT: (
        "Customers, orders and complaints.",
        frozenset(
            {
                Permission.OVERVIEW_VIEW,
                Permission.MERCHANTS_VIEW,
                Permission.COURIERS_VIEW,
                Permission.CUSTOMERS_VIEW,
                Permission.CUSTOMERS_MANAGE,
                Permission.ORDERS_VIEW,
                Permission.COMPLAINTS_MANAGE,
            }
        ),
    ),
}


def parse_permissions(values: list[str]) -> frozenset[Permission]:
    """The known permissions among ``values``; unknown strings (e.g. one removed) are ignored."""
    known = {p.value for p in Permission}
    return frozenset(Permission(v) for v in values if v in known)
