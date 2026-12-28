"""The project's one migration history: every module's tables."""

from importlib import import_module

from db.alembic_env import run_shared_migrations
from modules import MODULES

run_shared_migrations([import_module(f"modules.{name}.models").Base.metadata for name in MODULES])
