"""Render Jinja templates: one string, or a whole folder into a destination folder."""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, StrictUndefined

SUFFIX = ".jinja"
TEMPLATES = Path(__file__).parent / "templates"

# trim_blocks and lstrip_blocks: a line holding only a `{% ... %}` tag leaves nothing behind.
_ENV = Environment(  # autoescape stays off: the output is source code, not HTML
    undefined=StrictUndefined, keep_trailing_newline=True, trim_blocks=True, lstrip_blocks=True
)


def render_string(template: str, context: dict[str, object]) -> str:
    return _ENV.from_string(template).render(context)


def render_file(template: str, context: dict[str, object]) -> str:
    """Render one file under templates/, such as `migrations/create_table.py.jinja`."""
    return render_string((TEMPLATES / template).read_text(), context)


def planned_tree(source: Path, destination: Path, context: dict[str, object]) -> dict[Path, bytes]:
    """What `render_tree` would write, without writing it.

    Files ending in `.jinja` are rendered; every other file is copied as it is. Path segments
    are templates too, and a file is skipped when one of its segments renders empty, which
    makes it conditional: `{% if migrations_per_module %}migrations{% endif %}/env.py.jinja`.
    """
    planned: dict[Path, bytes] = {}
    for template in sorted(p for p in source.rglob("*") if p.is_file()):
        raw_parts = list(template.relative_to(source).parts)
        is_template = raw_parts[-1].endswith(SUFFIX)
        if is_template:
            raw_parts[-1] = raw_parts[-1].removesuffix(SUFFIX)
        parts = [render_string(part, context) for part in raw_parts]
        if not all(parts):
            continue
        content = (
            render_string(template.read_text(), context).encode() if is_template else template.read_bytes()
        )
        planned[destination.joinpath(*parts)] = content
    return planned


def write_files(files: dict[Path, bytes]) -> list[Path]:
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return list(files)


def render_tree(source: Path, destination: Path, context: dict[str, object]) -> list[Path]:
    """Render every file under `source` into `destination` and return the files written."""
    return write_files(planned_tree(source, destination, context))
