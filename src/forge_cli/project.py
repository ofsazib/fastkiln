"""Read a generated project's recorded choices and its module list."""

from __future__ import annotations

import ast
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

MODULES_FILE = Path("modules") / "__init__.py"
_MODULES_ASSIGNMENT = re.compile(r"^MODULES\b[^=\n]*=\s*\([^()]*\)", re.M)


class ProjectError(Exception):
    """The current folder is not a forge project, or it is damaged."""


@dataclass(frozen=True)
class Project:
    root: Path
    config: dict[str, str]

    @property
    def modules_dir(self) -> Path:
        return self.root / "modules"

    @property
    def schema_per_module(self) -> bool:
        return self.config.get("schema_strategy", "per_module") == "per_module"

    @property
    def migrations_per_module(self) -> bool:
        return self.config.get("migration_strategy", "per_module") == "per_module"

    @property
    def has_auth(self) -> bool:
        return self.config.get("auth", "none") != "none"

    @property
    def has_taskiq(self) -> bool:
        return self.config.get("jobs", "none") == "taskiq"

    def module_dir(self, module: str) -> Path:
        if module not in self.modules():
            raise ProjectError(
                f"There is no module '{module}'. Modules: {', '.join(self.modules()) or 'none yet'}."
            )
        return self.modules_dir / module

    def table_name(self, module: str, noun: str) -> str:
        """A module's table: `invoices` in its own schema, or `billing_invoices` in a shared one."""
        return noun if self.schema_per_module else f"{module}_{noun}"

    def modules(self) -> list[str]:
        """The registered modules, in migration order."""
        source = (self.root / MODULES_FILE).read_text()
        for node in ast.parse(source).body:
            target = None
            if isinstance(node, ast.AnnAssign):
                target, value = node.target, node.value
            elif isinstance(node, ast.Assign) and len(node.targets) == 1:
                target, value = node.targets[0], node.value
            if isinstance(target, ast.Name) and target.id == "MODULES" and value is not None:
                return list(ast.literal_eval(value))
        raise ProjectError(f"{MODULES_FILE} has no MODULES tuple")

    def write_modules(self, modules: list[str]) -> None:
        path = self.root / MODULES_FILE
        items = "".join(f'    "{name}",\n' for name in modules)
        assignment = f"MODULES: tuple[str, ...] = (\n{items})"
        source, count = _MODULES_ASSIGNMENT.subn(assignment, path.read_text(), count=1)
        if count != 1:
            raise ProjectError(f"{MODULES_FILE} has no MODULES tuple to update")
        path.write_text(source)


def find_project(start: Path | None = None) -> Project:
    """Walk up from `start` to the folder whose pyproject.toml has a [tool.forge] table."""
    here = (start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        pyproject = folder / "pyproject.toml"
        if not pyproject.is_file():
            continue
        config = tomllib.loads(pyproject.read_text()).get("tool", {}).get("forge")
        if config is not None:
            return Project(root=folder, config=config)
    raise ProjectError("Not inside a forge project: no pyproject.toml with a [tool.forge] table was found.")
