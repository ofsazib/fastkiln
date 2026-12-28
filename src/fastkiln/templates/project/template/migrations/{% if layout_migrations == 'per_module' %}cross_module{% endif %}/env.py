"""Foreign keys between modules' tables. Runs after every module's own migrations."""

from db.alembic_env import run_shared_migrations

run_shared_migrations([], version_table="alembic_version_cross_module")
