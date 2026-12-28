"""Write a revision file into the right migration history of a generated project."""

from __future__ import annotations

import re
import secrets
from datetime import UTC, datetime
from pathlib import Path

from forge_cli.project import Project, ProjectError
from forge_cli.render import render_file

_REVISION = re.compile(r"^revision\b[^=\n]*=\s*[\"'](\w+)[\"']", re.M)
_DOWN_REVISION = re.compile(r"^down_revision\b[^=\n]*=\s*(.+)$", re.M)


def current_head(versions: Path) -> str | None:
    """The one revision no other revision follows, or None for an empty history."""
    revisions: set[str] = set()
    followed: set[str] = set()
    for file in versions.glob("*.py"):
        source = file.read_text()
        if match := _REVISION.search(source):
            revisions.add(match.group(1))
        if match := _DOWN_REVISION.search(source):
            followed.update(re.findall(r"[\"'](\w+)[\"']", match.group(1)))
    heads = revisions - followed
    if len(heads) > 1:
        raise ProjectError(
            f"{versions} has {len(heads)} heads ({', '.join(sorted(heads))}). Merge them, then try again."
        )
    return heads.pop() if heads else None


def history_of(project: Project, module: str) -> tuple[str, Path]:
    """The history a module's tables belong to: its name and its versions folder."""
    if project.migrations_per_module:
        return module, project.modules_dir / module / "migrations" / "versions"
    return "project", project.root / "migrations" / "project" / "versions"


def plan_revision(
    project: Project,
    module: str,
    slug: str,
    template: str,
    context: dict[str, object],
    *,
    after: str | None = None,
) -> tuple[Path, bytes, str]:
    """Render a revision that follows the history's head (or `after`, a revision planned in this run).

    Returns the file, its content and its revision id. Nothing is written.
    """
    history, versions = history_of(project, module)
    down_revision = after or (current_head(versions) if versions.is_dir() else None)
    now = datetime.now(UTC)
    revision = secrets.token_hex(6)
    source = render_file(
        template,
        {
            **context,
            "revision": revision,
            "down_revision": down_revision,
            "created": f"{now:%Y-%m-%d %H:%M:%S}+00:00",
        },
    )
    # Microseconds keep two revisions written in the same second apart.
    return (
        versions / f"{now:%Y%m%d_%H%M%S}{now.microsecond // 1000:03d}_{history}_{slug}.py",
        source.encode(),
        revision,
    )
