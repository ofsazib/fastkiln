"""The built-in users module that `forge new --auth jwt` adds: accounts, passwords, tokens."""

from __future__ import annotations

from pathlib import Path

from forge_cli.boundaries import write_contracts
from forge_cli.migrations import plan_revision
from forge_cli.modules import add_module
from forge_cli.project import Project
from forge_cli.render import TEMPLATES, planned_tree, write_files

MODULE = "users"


def add_users_module(project: Project) -> list[Path]:
    """Create `modules/users/`: the standard skeleton, then the account and session code over it."""
    written = add_module(project, MODULE, example=False)
    context: dict[str, object] = {
        "table": project.table_name(MODULE, "users"),
        "schema": MODULE if project.schema_per_module else None,
    }
    files = planned_tree(TEMPLATES / "users", project.modules_dir / MODULE, context)
    migration, content, _ = plan_revision(
        project, MODULE, f"create_{context['table']}", "migrations/create_users.py.jinja", context
    )
    files[migration] = content
    written += write_files(files)
    write_contracts(project)
    return written
