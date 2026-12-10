"""Imports every module that defines ORM models, so ``Base.metadata`` is complete.

Alembic (``alembic/env.py``) imports this module. Add each new
``app/modules/<module>/models.py`` here, or autogenerate will not see its tables.
"""

from app.db.base import Base
from app.modules.addresses import models as addresses_models
from app.modules.auth import models as auth_models
from app.modules.devices import models as devices_models
from app.modules.users import models as users_models

__all__ = ["Base", "addresses_models", "auth_models", "devices_models", "users_models"]
