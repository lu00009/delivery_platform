"""Imports every module that defines ORM models, so ``Base.metadata`` is complete.

Alembic (``alembic/env.py``) imports this module. Add each new
``app/modules/<module>/models.py`` here, or autogenerate will not see its tables.
"""

from app.db.base import Base
from app.modules.addresses import models as addresses_models
from app.modules.admins import models as admins_models
from app.modules.audit import models as audit_models
from app.modules.auth import models as auth_models
from app.modules.cart import models as cart_models
from app.modules.catalog import models as catalog_models
from app.modules.complaints import models as complaints_models
from app.modules.couriers import models as couriers_models
from app.modules.deliveries import models as deliveries_models
from app.modules.devices import models as devices_models
from app.modules.dispatch import models as dispatch_models
from app.modules.geo import models as geo_models
from app.modules.idempotency import models as idempotency_models
from app.modules.ledger import models as ledger_models
from app.modules.merchants import models as merchants_models
from app.modules.notifications import models as notifications_models
from app.modules.orders import models as orders_models
from app.modules.parcels import models as parcels_models
from app.modules.payments import models as payments_models
from app.modules.payouts import models as payouts_models
from app.modules.platform_settings import models as platform_settings_models
from app.modules.promos import models as promos_models
from app.modules.reports import models as reports_models
from app.modules.reviews import models as reviews_models
from app.modules.uploads import models as uploads_models
from app.modules.users import models as users_models
from app.modules.zones import models as zones_models

__all__ = [
    "Base",
    "addresses_models",
    "admins_models",
    "audit_models",
    "auth_models",
    "cart_models",
    "catalog_models",
    "complaints_models",
    "couriers_models",
    "deliveries_models",
    "devices_models",
    "dispatch_models",
    "geo_models",
    "idempotency_models",
    "ledger_models",
    "merchants_models",
    "notifications_models",
    "orders_models",
    "parcels_models",
    "payments_models",
    "payouts_models",
    "platform_settings_models",
    "promos_models",
    "reports_models",
    "reviews_models",
    "uploads_models",
    "users_models",
    "zones_models",
]
