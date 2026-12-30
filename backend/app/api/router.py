"""The versioned API router. Each module's router is included here."""

from fastapi import APIRouter

from app.modules.addresses.router import router as addresses_router
from app.modules.admins.router import router as admins_router
from app.modules.audit.router import admin_router as admin_audit_router
from app.modules.auth.router import me_router
from app.modules.auth.router import router as auth_router
from app.modules.browse.router import router as browse_router
from app.modules.cart.router import router as cart_router
from app.modules.catalog.router import admin_router as admin_categories_router
from app.modules.catalog.router import merchant_router as merchant_catalog_router
from app.modules.catalog.router import public_router as categories_router
from app.modules.checkout.router import router as checkout_router
from app.modules.complaints.router import admin_router as admin_complaints_router
from app.modules.complaints.router import router as complaints_router
from app.modules.couriers.router import admin_router as admin_couriers_router
from app.modules.couriers.router import router as couriers_router
from app.modules.customers.router import admin_router as admin_customers_router
from app.modules.deliveries.router import current_router as current_delivery_router
from app.modules.deliveries.router import router as deliveries_router
from app.modules.devices.router import router as devices_router
from app.modules.dispatch.router import admin_map_router as admin_live_map_router
from app.modules.dispatch.router import admin_router as admin_dispatch_router
from app.modules.dispatch.router import router as dispatch_router
from app.modules.geo.router import admin_router as admin_landmarks_router
from app.modules.geo.router import router as geo_router
from app.modules.ledger.router import admin_router as admin_ledger_router
from app.modules.ledger.router import courier_router as courier_earnings_router
from app.modules.ledger.router import merchant_router as merchant_earnings_router
from app.modules.merchants.router import admin_category_router as admin_merchant_categories_router
from app.modules.merchants.router import admin_router as admin_merchants_router
from app.modules.merchants.router import public_category_router as merchant_categories_router
from app.modules.merchants.router import router as merchants_router
from app.modules.merchants.router import store_router as merchant_store_router
from app.modules.notifications.router import router as notifications_router
from app.modules.orders.router import admin_router as admin_orders_router
from app.modules.orders.router import merchant_router as merchant_orders_router
from app.modules.orders.router import router as orders_router
from app.modules.parcels.router import admin_router as admin_parcels_router
from app.modules.parcels.router import courier_router as courier_parcels_router
from app.modules.parcels.router import public_router as public_parcels_router
from app.modules.parcels.router import router as parcels_router
from app.modules.payments.router import admin_payments_router
from app.modules.payments.router import admin_router as admin_refunds_router
from app.modules.payments.router import router as payments_router
from app.modules.payouts.router import admin_bonus_router as admin_courier_bonuses_router
from app.modules.payouts.router import admin_router as admin_payouts_router
from app.modules.payouts.router import courier_account_router as courier_payout_account_router
from app.modules.payouts.router import courier_bonus_router as courier_bonuses_router
from app.modules.payouts.router import courier_router as courier_payouts_router
from app.modules.payouts.router import merchant_account_router as merchant_payout_account_router
from app.modules.payouts.router import merchant_router as merchant_payouts_router
from app.modules.payouts.router import payout_options_router
from app.modules.platform_settings.router import admin_router as admin_settings_router
from app.modules.promos.router import admin_router as admin_promos_router
from app.modules.realtime.router import ticket_router as realtime_ticket_router
from app.modules.reports.router import admin_router as admin_reports_router
from app.modules.reviews.router import router as reviews_router
from app.modules.stats.router import admin_router as admin_stats_router
from app.modules.system.router import router as system_router
from app.modules.uploads.router import router as uploads_router
from app.modules.users.router import router as users_router
from app.modules.zones.router import admin_router as admin_zones_router
from app.modules.zones.router import public_router as zones_router

API_V1_PREFIX = "/api/v1"

api_router = APIRouter(prefix=API_V1_PREFIX)
api_router.include_router(system_router)
api_router.include_router(auth_router)
api_router.include_router(me_router)
api_router.include_router(users_router)
api_router.include_router(addresses_router)
api_router.include_router(devices_router)
api_router.include_router(notifications_router)
api_router.include_router(realtime_ticket_router)
api_router.include_router(uploads_router)
api_router.include_router(merchants_router)
api_router.include_router(admin_merchants_router)
api_router.include_router(admin_merchant_categories_router)
api_router.include_router(merchant_categories_router)
api_router.include_router(merchant_store_router)
api_router.include_router(couriers_router)
api_router.include_router(admin_couriers_router)
api_router.include_router(merchant_catalog_router)
api_router.include_router(admin_categories_router)
api_router.include_router(categories_router)
api_router.include_router(browse_router)
api_router.include_router(admin_settings_router)
api_router.include_router(admin_zones_router)
api_router.include_router(zones_router)
api_router.include_router(geo_router)
api_router.include_router(admin_landmarks_router)
api_router.include_router(cart_router)
api_router.include_router(checkout_router)
api_router.include_router(orders_router)
api_router.include_router(merchant_orders_router)
api_router.include_router(payments_router)
api_router.include_router(admin_refunds_router)
api_router.include_router(admin_payments_router)
api_router.include_router(admin_promos_router)
api_router.include_router(dispatch_router)
api_router.include_router(deliveries_router)
api_router.include_router(current_delivery_router)
api_router.include_router(admin_orders_router)
api_router.include_router(admin_dispatch_router)
api_router.include_router(admin_live_map_router)
api_router.include_router(reviews_router)
api_router.include_router(complaints_router)
api_router.include_router(admin_complaints_router)
api_router.include_router(merchant_earnings_router)
api_router.include_router(courier_earnings_router)
api_router.include_router(admin_ledger_router)
api_router.include_router(admin_payouts_router)
api_router.include_router(courier_payouts_router)
api_router.include_router(admins_router)
api_router.include_router(admin_stats_router)
api_router.include_router(admin_customers_router)
api_router.include_router(admin_audit_router)
api_router.include_router(admin_reports_router)
api_router.include_router(merchant_payouts_router)
api_router.include_router(payout_options_router)
api_router.include_router(courier_payout_account_router)
api_router.include_router(merchant_payout_account_router)
api_router.include_router(admin_courier_bonuses_router)
api_router.include_router(courier_bonuses_router)
api_router.include_router(parcels_router)
api_router.include_router(admin_parcels_router)
api_router.include_router(courier_parcels_router)
api_router.include_router(public_parcels_router)
