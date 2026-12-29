"""Read a generated project's recorded choices and its module list."""

from __future__ import annotations

import ast
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

MODULES_FILE = Path("modules") / "__init__.py"
SERVICE_PACKAGE = "app"
_MODULES_ASSIGNMENT = re.compile(r"^MODULES\b[^=\n]*=\s*\([^()]*\)", re.M)


class ProjectError(Exception):
    """The current folder is not a fastkiln project, or it is damaged."""


@dataclass(frozen=True)
class Project:
    root: Path
    config: dict[str, str]

    @property
    def modules_dir(self) -> Path:
        return self.root / "modules"

    @property
    def architecture(self) -> str:
        return self.config.get("architecture", "monolith")

    @property
    def is_service(self) -> bool:
        """A microservice: one module's layers, in `app/`, with its own database."""
        return self.architecture == "service"

    @property
    def is_agent(self) -> bool:
        """An AI agent with retrieval: laid out like a service, plus `app/agents/` and pgvector."""
        return self.architecture == "agent"

    @property
    def single_package(self) -> bool:
        """Whether the project's own code is one package, `app/`, rather than modules."""
        return self.architecture != "monolith"

    @property
    def schema_per_module(self) -> bool:
        return self.config.get("schema_strategy", "per_module") == "per_module"

    @property
    def migrations_per_module(self) -> bool:
        return self.config.get("migration_strategy", "per_module") == "per_module"

    def package(self, module: str) -> str:
        """The import path of a module's code: `modules.billing`, or `app` in a service."""
        return SERVICE_PACKAGE if self.single_package else f"modules.{module}"

    def api_base(self, module: str) -> str:
        """Where a module's version 1 routes are mounted."""
        return "/api/v1" if self.single_package else f"/api/{module.replace('_', '-')}/v1"

    @property
    def has_auth(self) -> bool:
        return self.config.get("auth", "none") != "none"

    @property
    def has_taskiq(self) -> bool:
        return self.config.get("jobs", "none") == "taskiq"

    def module_dir(self, module: str) -> Path:
        if self.single_package:
            return self.root / SERVICE_PACKAGE
        if module not in self.modules():
            raise ProjectError(
                f"There is no module '{module}'. Modules: {', '.join(self.modules()) or 'none yet'}."
            )
        return self.modules_dir / module

    def table_name(self, module: str, noun: str) -> str:
        """A module's table: `invoices` in its own schema, or `billing_invoices` in a shared one."""
        return noun if self.schema_per_module or self.single_package else f"{module}_{noun}"

    def modules(self) -> list[str]:
        """The registered modules, in migration order. A service or an agent is its one module, `app`."""
        if self.single_package:
            return [SERVICE_PACKAGE]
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
        # Written the way ruff formats it, or the project's own format check would fail: one name
        # stays on the line, since its comma is what makes it a tuple, not a request to wrap.
        if len(modules) == 1:
            assignment = f'MODULES: tuple[str, ...] = ("{modules[0]}",)'
        else:
            items = "".join(f'    "{name}",\n' for name in modules)
            assignment = (
                f"MODULES: tuple[str, ...] = (\n{items})" if modules else "MODULES: tuple[str, ...] = ()"
            )
        source, count = _MODULES_ASSIGNMENT.subn(assignment, path.read_text(), count=1)
        if count != 1:
            raise ProjectError(f"{MODULES_FILE} has no MODULES tuple to update")
        path.write_text(source)


def find_project(start: Path | None = None) -> Project:
    """Walk up from `start` to the folder whose pyproject.toml has a [tool.fastkiln] table."""
    here = (start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        pyproject = folder / "pyproject.toml"
        if not pyproject.is_file():
            continue
        config = tomllib.loads(pyproject.read_text()).get("tool", {}).get("fastkiln")
        if config is not None:
            return Project(root=folder, config=config)
    raise ProjectError(
        "Not inside a fastkiln project: no pyproject.toml with a [tool.fastkiln] table was found."
    )
