"""A published view and the `Table` that describes it in `views.py` must have the same columns.

Migrations don't track views, so nothing else would notice if the two drift apart.
"""

from importlib import import_module
from importlib.util import find_spec

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from modules import MODULES

_COLUMNS = text(
    "SELECT column_name FROM information_schema.columns "
    "WHERE table_schema = COALESCE(:schema, current_schema()) AND table_name = :name"
)


async def test_published_views_match_their_tables(db_session: AsyncSession) -> None:
    for module in MODULES:
        if find_spec(f"modules.{module}.views") is None:
            continue
        views = import_module(f"modules.{module}.views")
        for table in views.api_metadata.tables.values():
            rows = await db_session.execute(_COLUMNS, {"schema": table.schema, "name": table.name})
            assert {row[0] for row in rows} == {column.name for column in table.columns}, table.fullname
