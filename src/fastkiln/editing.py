"""Small, careful edits to Python files a developer may have changed since they were generated."""

from __future__ import annotations

import ast
from collections.abc import Iterable

LINE_LENGTH = 110


def _isort_key(name: str) -> tuple[int, str]:
    # The order ruff's isort uses inside one import: CONSTANTS, then Classes, then the rest.
    return (0 if name.isupper() else 1 if name[:1].isupper() else 2, name)


def format_import(module: str, names: Iterable[str]) -> str:
    ordered = sorted(set(names), key=_isort_key)
    line = f"from {module} import {', '.join(ordered)}"
    if len(line) <= LINE_LENGTH:
        return line
    return f"from {module} import (\n" + "".join(f"    {name},\n" for name in ordered) + ")"


def add_import(source: str, module: str, names: Iterable[str]) -> str:
    """Make `source` import `names` from `module`, merging into an import of it that is already there."""
    wanted = set(names)
    tree = ast.parse(source)
    lines = source.splitlines()
    imports = [node for node in tree.body if isinstance(node, ast.Import | ast.ImportFrom)]
    for node in imports:
        if isinstance(node, ast.ImportFrom) and node.module == module and node.level == 0:
            have = {alias.name for alias in node.names if alias.asname is None}
            if wanted <= have:
                return source
            if len(have) != len(node.names):  # an aliased name: leave that statement alone
                continue
            merged = format_import(module, have | wanted).splitlines()
            lines[node.lineno - 1 : node.end_lineno] = merged
            return "\n".join(lines) + "\n"

    statement = format_import(module, wanted).splitlines()
    if imports:
        at = imports[-1].end_lineno or len(lines)
        lines[at:at] = statement
    else:
        has_docstring = bool(tree.body) and ast.get_docstring(tree) is not None
        at = (tree.body[0].end_lineno or 0) if has_docstring else 0
        lines[at:at] = ["", *statement] if has_docstring else [*statement, ""]
    return "\n".join(lines) + "\n"


def append_block(source: str, block: str) -> str:
    """Add a top-level definition at the end of the file, two blank lines after what is there."""
    return source.rstrip("\n") + "\n\n\n" + block.strip("\n") + "\n"
