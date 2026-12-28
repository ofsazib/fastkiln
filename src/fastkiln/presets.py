"""Presets: a YAML file of answers for `fastkiln new`, so a team's conventions are data, not flags.

    # team.yml
    schema: per-module
    migrations: per-module
    auth: gateway
    jobs: taskiq
    observability: true
    ci: gitlab

    fastkiln new ../orders-api --preset team.yml

A flag on the command line wins over the preset; a question neither answers is asked (or takes its
default with --yes).
"""

from __future__ import annotations

from pathlib import Path

import yaml

from fastkiln.project import ProjectError

# preset key -> (template answer, allowed values or None for free text)
OPTIONS: dict[str, tuple[str, tuple[object, ...] | None]] = {
    "name": ("project_name", None),
    "description": ("description", None),
    "python": ("python_version", ("3.12", "3.13", "3.14")),
    "type": ("architecture", ("monolith", "service", "agent")),
    "schema": ("schema_strategy", ("per-module", "shared")),
    "migrations": ("migration_strategy", ("per-module", "project")),
    "auth": ("auth", ("none", "jwt", "gateway", "oidc")),
    "jobs": ("jobs", ("none", "taskiq")),
    "observability": ("observability", (True, False)),
    "ci": ("ci", ("none", "github", "gitlab")),
}


def to_answer(option: str, value: object) -> tuple[str, str | bool]:
    """One option and its value, as the template answer it sets. Refuses unknown options and values."""
    if option not in OPTIONS:
        raise ProjectError(f"Unknown option '{option}'. Options: {', '.join(OPTIONS)}.")
    answer, allowed = OPTIONS[option]
    if option == "python":
        value = str(value)  # YAML reads 3.13 as a number
    if allowed is not None and value not in allowed:
        raise ProjectError(f"'{option}: {value}' is not valid. Choices: {', '.join(map(str, allowed))}.")
    if isinstance(value, bool):
        return answer, value
    return answer, str(value).replace("-", "_") if option in {"schema", "migrations"} else str(value)


def load_preset(path: Path) -> dict[str, str | bool]:
    if not path.is_file():
        raise ProjectError(f"Preset {path} doesn't exist.")
    content = yaml.safe_load(path.read_text()) or {}
    if not isinstance(content, dict):
        raise ProjectError(f"Preset {path} must be a mapping of options, such as 'auth: jwt'.")
    return dict(to_answer(str(option), value) for option, value in content.items())
