"""The ORM models, one file per aggregate.

Every file here is imported, so the migrations always see all the tables.
"""

from app.models.base import Base
from core.discovery import import_submodules

import_submodules(__name__, __path__)

__all__ = ["Base"]
