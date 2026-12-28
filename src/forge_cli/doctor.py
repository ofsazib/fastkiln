"""`forge doctor`: does the project still match the layout it was created with?

Reads files only; it needs no database and imports none of the project's code.
"""

from __future__ import annotations

import ast
from pathlib import Path

from forge_cli.boundaries import render_contracts
from forge_cli.migrations import current_head, history_of
from forge_cli.project import Project, ProjectError
from forge_cli.update import BASE

_MODULE_FILES = ("__init__.py", "interface.py", "dto.py", "errors.py", "api/__init__.py", "models/base.py")


def _table_names(models: Path) -> dict[str, Path]:
    tables: dict[str, Path] = {}
    for file in sorted(models.glob("*.py")):
        for node in ast.walk(ast.parse(file.read_text())):
            if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == "__tablename__":
                tables[ast.literal_eval(node.value)] = file
    return tables


def diagnose(project: Project) -> list[str]:
    """Every problem found, as one sentence each; an empty list means the project is sound."""
    problems: list[str] = []
    registered = project.modules()

    on_disk = sorted(
        p.name for p in project.modules_dir.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))
    )
    for name in on_disk:
        if name not in registered:
            problems.append(
                f"modules/{name}/ exists but is not listed in modules/__init__.py, so it is never mounted."
            )
    for name in registered:
        folder = project.modules_dir / name
        if not folder.is_dir():
            problems.append(f"'{name}' is listed in modules/__init__.py but modules/{name}/ doesn't exist.")
            continue
        problems += [
            f"modules/{name}/{file} is missing." for file in _MODULE_FILES if not (folder / file).is_file()
        ]

        has_own_history = (folder / "migrations" / "env.py").is_file()
        if project.migrations_per_module and not has_own_history:
            problems.append(
                f"modules/{name}/migrations/env.py is missing: this project keeps a history per module."
            )
        if not project.migrations_per_module and (folder / "migrations").exists():
            problems.append(
                f"modules/{name}/migrations/ exists, but the project keeps one history in migrations/project."
            )

        if not project.schema_per_module and (folder / "models").is_dir():
            # The longest module name that prefixes a table owns it.
            for table, file in _table_names(folder / "models").items():
                owner = max((m for m in registered if table.startswith(f"{m}_")), key=len, default=None)
                if owner != name:
                    where = file.relative_to(project.root)
                    problems.append(
                        f"Table '{table}' in {where} must be named '{name}_<noun>': the schema is shared."
                    )

        try:
            current_head(history_of(project, name)[1])
        except ProjectError as error:
            problems.append(str(error))

    if (
        not project.migrations_per_module
        and not (project.root / "migrations" / "project" / "env.py").is_file()
    ):
        problems.append("migrations/project/env.py is missing.")

    contracts = project.root / ".importlinter"
    if not contracts.is_file() or contracts.read_text() != render_contracts(registered):
        problems.append(".importlinter doesn't match the module list: run `forge sync`.")
    if not (project.root / BASE).is_dir():
        problems.append(
            ".forge/base/ is missing: `forge update` can't merge your changes, only write .forge-new files."
        )
    return list(dict.fromkeys(problems))
