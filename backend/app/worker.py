"""Celery application used by the ``worker`` and ``beat`` services.

Task modules live under ``app.modules``; list each in ``TASK_MODULES`` so the
worker registers its tasks.
"""

from celery import Celery

from app.core.config import load_settings_or_exit

# The worker and beat both import this module, so both validate the same
# Settings as the API at startup and exit with the missing variable names.
settings = load_settings_or_exit("worker/beat")

TASK_MODULES = [
    "app.modules.dispatch.tasks",
    "app.modules.notifications.tasks",
    "app.modules.orders.tasks",
    "app.modules.payments.tasks",
]
# Matches app.modules.orders.outbox.RELAY_INTERVAL_SECONDS (not imported: it
# would load the ORM models into beat).
ORDER_EVENTS_RELAY_SECONDS = 2.0
# Re-verify open payments whose webhook may have been missed (app.modules.payments.service).
PAYMENTS_RECONCILE_SECONDS = 120.0
# Runs the courier search for orders still searching: lost offer timers, empty-round
# retries (app.modules.dispatch.service.RETRY_INTERVAL is 30 s).
DISPATCH_SWEEP_SECONDS = 15.0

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
    },
)
