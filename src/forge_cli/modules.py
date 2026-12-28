"""`forge add module`: create a module in the standard layout and register it."""

from __future__ import annotations

import keyword
import re
from pathlib import Path

from forge_cli.boundaries import write_contracts
from forge_cli.migrations import current_head, history_of
from forge_cli.project import Project, ProjectError
from forge_cli.render import TEMPLATES, render_tree
from forge_cli.resources import add_resource

RESERVED = {
    "core", "db", "shared", "modules", "migrations", "tests", "scripts",
    "public", "cross_module", "project", "alembic", "alembic_version",
}  # fmt: skip
_NAME = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")


def validate_name(name: str, existing: list[str]) -> None:
    if not _NAME.fullmatch(name):
        raise ProjectError(f"'{name}' is not a valid module name: use snake_case, such as 'billing'.")
    if keyword.iskeyword(name) or name in RESERVED:
        raise ProjectError(f"'{name}' is reserved and can't be a module name.")
    if name.endswith("_api"):
        raise ProjectError(
            "Names ending in '_api' are kept for the schemas that hold a module's published views."
        )
    if name in existing:
        raise ProjectError(f"Module '{name}' already exists.")


def add_module(project: Project, name: str, *, example: bool) -> list[Path]:
    modules = project.modules()
    validate_name(name, modules)
    destination = project.modules_dir / name
    if destination.exists():
        raise ProjectError(f"{destination.relative_to(project.root)} already exists.")
    if example and not project.migrations_per_module:
        current_head(
            history_of(project, name)[1]
        )  # a history with two heads stops here, before anything is written

    context: dict[str, object] = {
        "module": name,
        "route_prefix": name.replace("_", "-"),
        "schema": name if project.schema_per_module else None,
        "migrations_per_module": project.migrations_per_module,
    }
    written = render_tree(TEMPLATES / "module", destination, context)
    project.write_modules([*modules, name])
    write_contracts(project)
    if example:
        # A working resource, plus what a resource never gets by default: a place in the public interface.
        written += add_resource(project, name, "note", ["title:str", "body:text:optional"])
        written += render_tree(TEMPLATES / "example", destination, context)
    return written
