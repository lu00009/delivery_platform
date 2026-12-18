"""One annotated dependency per admin permission, for the admin routers.

@admin_router.post("/{merchant_id}/approve")
async def approve_merchant(merchant_id: uuid.UUID, actor: MerchantsApprove, ...) -> ...:
"""

from typing import Annotated

from fastapi import Depends

from app.modules.admins.permissions import Permission
from app.modules.audit.dependencies import AdminActor, require_permission


def _needs(permission: Permission) -> object:
    return Depends(require_permission(permission))


OverviewView = Annotated[AdminActor, _needs(Permission.OVERVIEW_VIEW)]
MerchantsView = Annotated[AdminActor, _needs(Permission.MERCHANTS_VIEW)]
MerchantsApprove = Annotated[AdminActor, _needs(Permission.MERCHANTS_APPROVE)]
CouriersView = Annotated[AdminActor, _needs(Permission.COURIERS_VIEW)]
CouriersApprove = Annotated[AdminActor, _needs(Permission.COURIERS_APPROVE)]
CustomersView = Annotated[AdminActor, _needs(Permission.CUSTOMERS_VIEW)]
CustomersManage = Annotated[AdminActor, _needs(Permission.CUSTOMERS_MANAGE)]
OrdersView = Annotated[AdminActor, _needs(Permission.ORDERS_VIEW)]
OrdersManage = Annotated[AdminActor, _needs(Permission.ORDERS_MANAGE)]
ComplaintsManage = Annotated[AdminActor, _needs(Permission.COMPLAINTS_MANAGE)]
FinanceView = Annotated[AdminActor, _needs(Permission.FINANCE_VIEW)]
FinancePayout = Annotated[AdminActor, _needs(Permission.FINANCE_PAYOUT)]
SettingsEdit = Annotated[AdminActor, _needs(Permission.SETTINGS_EDIT)]
ReportsView = Annotated[AdminActor, _needs(Permission.REPORTS_VIEW)]
AuditView = Annotated[AdminActor, _needs(Permission.AUDIT_VIEW)]
AdminsManage = Annotated[AdminActor, _needs(Permission.ADMINS_MANAGE)]
