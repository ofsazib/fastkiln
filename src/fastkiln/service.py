"""The single-package project types: a microservice or an AI agent, with its own code in `app/`."""

from __future__ import annotations

import re
from pathlib import Path

from fastkiln.migrations import plan_revision
from fastkiln.naming import camel, snake
from fastkiln.project import SERVICE_PACKAGE, Project, ProjectError
from fastkiln.render import TEMPLATES, planned_tree, render_file, render_tree, write_files

# A new client's URL setting goes after this line of the generated settings.
_ANCHOR = '    INTERNAL_API_KEY: str = ""\n'


def add_app_package(project: Project) -> list[Path]:
    """Create `app/`, the project's own code, in the standard layout.

    An agent also gets its knowledge base, its assistant and the chat routes, with their migration.
    """
    destination = project.root / SERVICE_PACKAGE
    written = render_tree(TEMPLATES / "service", destination, {"service": project.is_service})
    if project.is_agent:
        context: dict[str, object] = {
            "auth": project.has_auth,
            # Signed-in tests use the fixture that skips the real auth check.
            "client": "authed_client" if project.has_auth else "client",
        }
        files = planned_tree(TEMPLATES / "agent", destination, context)
        migration, content, _ = plan_revision(
            project, SERVICE_PACKAGE, "create_knowledge", "migrations/create_knowledge.py.jinja", {}
        )
        files[migration] = content
        written += write_files(files)
    return written


def add_client(project: Project, name: str) -> tuple[Path, str, bool]:
    """Write `shared/clients/<name>.py`.

    Returns the file, the name of its URL setting, and whether that setting is now in the settings.
    """
    if not project.is_service:  # an agent has no shared/clients either
        raise ProjectError(
            "`add client` is for the service project type: a monolith's modules call each other's interface."
        )
    name = snake(name, "client").removesuffix("_client")
    path = project.root / "shared" / "clients" / f"{name}.py"
    if path.exists() or name == "http":
        raise ProjectError(f"{path.relative_to(project.root)} already exists.")
    setting = f"{name.upper()}_URL"
    path.write_text(
        render_file(
            "pieces/client.py.jinja", {"cls": f"{camel(name)}Client", "name": name, "setting": setting}
        )
    )

    config = project.root / "core" / "config.py"
    source = config.read_text()
    if re.search(rf"^\s+{setting}\b", source, re.M):
        return path, setting, True
    if _ANCHOR not in source:
        return path, setting, False
    line = f'    {setting}: str = "http://{name.replace("_", "-")}:8000"\n'
    config.write_text(source.replace(_ANCHOR, _ANCHOR + line, 1))
    return path, setting, True
