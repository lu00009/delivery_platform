"""Celery application used by the ``worker`` and ``beat`` services.

Task modules live under ``app.modules``; list each in ``TASK_MODULES`` so the
worker registers its tasks.
"""

from celery import Celery
from celery.schedules import crontab

from app.core.config import load_settings_or_exit

# The worker and beat both import this module, so both validate the same
# Settings as the API at startup and exit with the missing variable names.
settings = load_settings_or_exit("worker/beat")

TASK_MODULES = [
    "app.modules.dispatch.tasks",
    "app.modules.idempotency.tasks",
    "app.modules.notifications.tasks",
    "app.modules.orders.tasks",
    "app.modules.parcels.tasks",
    "app.modules.payments.tasks",
    "app.modules.payouts.tasks",
    "app.modules.reports.tasks",
]
# Matches app.modules.orders.outbox.RELAY_INTERVAL_SECONDS (not imported: it
# would load the ORM models into beat).
ORDER_EVENTS_RELAY_SECONDS = 2.0
PARCEL_EVENTS_RELAY_SECONDS = 2.0  # app.modules.parcels.outbox.RELAY_INTERVAL_SECONDS
# Re-verify open payments whose webhook may have been missed (app.modules.payments.service).
PAYMENTS_RECONCILE_SECONDS = 120.0
# Runs the courier search for orders still searching: lost offer timers, empty-round
# retries (app.modules.dispatch.service.RETRY_INTERVAL is 30 s).
DISPATCH_SWEEP_SECONDS = 15.0
# Safety sweeps for lost timers. Each is idempotent and row-locked; task names
# are spelled out (not imported) so beat does not load the ORM models.
UNPAID_ORDERS_SWEEP_SECONDS = 120.0  # payments.service.sweep_unpaid_orders
UNACCEPTED_ORDERS_SWEEP_SECONDS = 60.0  # orders.service.sweep_unaccepted
EXPIRED_OFFERS_SWEEP_SECONDS = 30.0  # dispatch.service.sweep_expired_offers
CLOSED_PAYMENTS_RECHECK_SECONDS = 600.0  # payments.service.recheck_closed_payments
REFUNDS_TRACK_SECONDS = 600.0  # payments.service.track_refunds
PAYOUT_TRANSFERS_SECONDS = 300.0  # payouts.transfers.run

celery_app = Celery(
    "delivery_platform",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)
celery_app.conf.update(
    timezone="UTC",
    enable_utc=True,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    include=TASK_MODULES,
    beat_schedule={
        "relay-order-events": {
            "task": "orders.relay_order_events",
            "schedule": ORDER_EVENTS_RELAY_SECONDS,
            # A run queued while no worker is up is pointless once the next is due.
            "options": {"expires": ORDER_EVENTS_RELAY_SECONDS * 5},
        },
        "relay-parcel-events": {
            "task": "parcels.relay_events",
            "schedule": PARCEL_EVENTS_RELAY_SECONDS,
            "options": {"expires": PARCEL_EVENTS_RELAY_SECONDS * 5},
        },
        "reconcile-payments": {
            "task": "payments.reconcile",
            "schedule": PAYMENTS_RECONCILE_SECONDS,
            "options": {"expires": PAYMENTS_RECONCILE_SECONDS},
        },
        "sweep-dispatch": {
            "task": "dispatch.sweep",
            "schedule": DISPATCH_SWEEP_SECONDS,
            "options": {"expires": DISPATCH_SWEEP_SECONDS},
        },
        "sweep-unpaid-orders": {
            "task": "payments.sweep_unpaid_orders",
            "schedule": UNPAID_ORDERS_SWEEP_SECONDS,
            "options": {"expires": UNPAID_ORDERS_SWEEP_SECONDS},
        },
        "sweep-unaccepted-orders": {
            "task": "orders.sweep_unaccepted",
            "schedule": UNACCEPTED_ORDERS_SWEEP_SECONDS,
            "options": {"expires": UNACCEPTED_ORDERS_SWEEP_SECONDS},
        },
        "sweep-expired-offers": {
            "task": "dispatch.sweep_expired_offers",
            "schedule": EXPIRED_OFFERS_SWEEP_SECONDS,
            "options": {"expires": EXPIRED_OFFERS_SWEEP_SECONDS},
        },
        "recheck-closed-payments": {
            "task": "payments.recheck_closed_payments",
            "schedule": CLOSED_PAYMENTS_RECHECK_SECONDS,
            "options": {"expires": CLOSED_PAYMENTS_RECHECK_SECONDS},
        },
        "track-refunds": {
            "task": "payments.track_refunds",
            "schedule": REFUNDS_TRACK_SECONDS,
            "options": {"expires": REFUNDS_TRACK_SECONDS},
        },
        "run-payout-transfers": {
            "task": "payouts.run_transfers",
            "schedule": PAYOUT_TRANSFERS_SECONDS,
            "options": {"expires": PAYOUT_TRANSFERS_SECONDS},
        },
        "purge-idempotency-keys": {
            "task": "idempotency.purge_expired",
            # Daily at 00:30 UTC (03:30 in Adama), off-peak.
            "schedule": crontab(hour=0, minute=30),
        },
        "weekly-payouts": {
            "task": "payouts.run_weekly",
            # Mondays 06:00 UTC: 09:00 in Adama (payouts.withdrawals.WEEKLY_PAYOUT_TIME).
            "schedule": crontab(day_of_week="mon", hour=6, minute=0),
        },
    },
)
