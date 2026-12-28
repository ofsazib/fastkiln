"""Names derived from what the user typed: snake_case, CamelCase, plural, kebab-case."""

from __future__ import annotations

import keyword
import re

from forge_cli.project import ProjectError

_SNAKE = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")


def snake(name: str, what: str) -> str:
    """`InvoiceLine`, `invoice-line` or `invoice_line` as `invoice_line`; refuses anything else."""
    converted = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).replace("-", "_").lower()
    if not _SNAKE.fullmatch(converted) or keyword.iskeyword(converted):
        raise ProjectError(f"'{name}' is not a valid {what} name: use snake_case, such as 'invoice_line'.")
    return converted


def camel(snake_name: str) -> str:
    return "".join(part.capitalize() for part in snake_name.split("_"))


def kebab(snake_name: str) -> str:
    return snake_name.replace("_", "-")


def plural(snake_name: str) -> str:
    """A regular English plural of the last word. Irregular nouns need `--plural`."""
    if re.search(r"[^aeiou]y$", snake_name):
        return snake_name[:-1] + "ies"
    if re.search(r"(s|x|z|ch|sh)$", snake_name):
        return snake_name + "es"
    return snake_name + "s"
