"""The `fastkiln` command."""

from __future__ import annotations

import re
import shutil
import subprocess
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from fastkiln import __version__
from fastkiln.auth import add_users_module
from fastkiln.boundaries import write_contracts
from fastkiln.doctor import diagnose
from fastkiln.formatting import format_python
from fastkiln.modules import add_module
from fastkiln.pieces import add_service, add_task, add_view
from fastkiln.presets import load_preset, to_answer
from fastkiln.project import SERVICE_PACKAGE, Project, ProjectError, find_project
from fastkiln.resources import add_resource
from fastkiln.service import add_app_package, add_client
from fastkiln.update import render_project, save_base, update_project


class SchemaStrategy(StrEnum):
    per_module = "per-module"
    shared = "shared"


class MigrationStrategy(StrEnum):
    per_module = "per-module"
    project = "project"


class ProjectType(StrEnum):
    monolith = "monolith"
    service = "service"
    agent = "agent"


class Auth(StrEnum):
    none = "none"
    jwt = "jwt"
    gateway = "gateway"
    oidc = "oidc"


class Jobs(StrEnum):
    none = "none"
    taskiq = "taskiq"


class CI(StrEnum):
    none = "none"
    github = "github"
    gitlab = "gitlab"


app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="Create a FastAPI project, then add modules, resources and more inside it.",
)
add_app = typer.Typer(no_args_is_help=True, help="Add a piece to the project in the current folder.")
app.add_typer(add_app, name="add")


def _fail(error: Exception) -> typer.Exit:
    typer.secho(f"Error: {error}", fg=typer.colors.RED, err=True)
    return typer.Exit(code=1)


def _version(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Show the version.")
    ] = False,
) -> None:
    """Generate modular FastAPI projects and scaffold modules inside them."""


@app.command()
def new(
    path: Annotated[Path, typer.Argument(help="Folder to create the project in.")],
    name: Annotated[str | None, typer.Option(help="Human-readable project name.")] = None,
    python: Annotated[str | None, typer.Option(help="Minimum Python version: 3.12, 3.13 or 3.14.")] = None,
    type_: Annotated[
        ProjectType | None,
        typer.Option(
            "--type",
            help="monolith: several modules in one app. service: one small service with its own database. "
            "agent: an AI agent with retrieval, on Pydantic AI and pgvector.",
        ),
    ] = None,
    schema: Annotated[
        SchemaStrategy | None,
        typer.Option(
            help="Where a module's tables live: a Postgres schema per module, or one shared schema."
        ),
    ] = None,
    migrations: Annotated[
        MigrationStrategy | None,
        typer.Option(help="A migration history per module, or one for the whole project."),
    ] = None,
    auth: Annotated[
        Auth | None,
        typer.Option(
            help="jwt: built-in users module and tokens. gateway: signed identity headers. "
            "oidc: an external provider's tokens, verified by its JWKS."
        ),
    ] = None,
    jobs: Annotated[Jobs | None, typer.Option(help="taskiq: background jobs on Redis.")] = None,
    observability: Annotated[
        bool | None,
        typer.Option("--observability/--no-observability", help="structlog logs and OpenTelemetry tracing."),
    ] = None,
    ci: Annotated[CI | None, typer.Option(help="A pipeline that runs the project's checks.")] = None,
    preset: Annotated[
        Path | None, typer.Option(help="A YAML file of these options; flags given here win over it.")
    ] = None,
    yes: Annotated[
        bool, typer.Option("--yes", "-y", help="Take the default for every unanswered question.")
    ] = False,
) -> None:
    """Create a new project."""
    path = path.resolve()
    if path.exists() and any(path.iterdir()):
        raise _fail(ProjectError(f"{path} exists and is not empty."))
    slug = re.sub(r"[^a-z0-9]+", "_", path.name.lower()).strip("_")
    if not slug or slug[0].isdigit():
        raise _fail(ProjectError(f"Can't derive a Python-safe name from '{path.name}'."))

    flags = {
        "name": name,
        "python": python,
        "type": type_ and type_.value,
        "schema": schema and schema.value,
        "migrations": migrations and migrations.value,
        "auth": auth and auth.value,
        "jobs": jobs and jobs.value,
        "observability": observability,
        "ci": ci and ci.value,
    }
    try:
        data: dict[str, object] = dict(load_preset(preset)) if preset else {}
        data |= dict(to_answer(option, value) for option, value in flags.items() if value is not None)
        if data.get("architecture", "monolith") != "monolith":
            if data.get("auth") == "jwt":
                raise ProjectError(
                    "--auth jwt adds a users module, which only the monolith type has. "
                    "Use gateway or oidc, or the monolith type."
                )
            if "schema_strategy" in data or "migration_strategy" in data:
                raise ProjectError(
                    "This type has one schema and one migration history: drop --schema and --migrations."
                )
    except ProjectError as error:
        raise _fail(error) from error
    data |= {"project_slug": slug, "fastkiln_version": __version__}

    render_project(data, path, ask=not yes)  # asks what the flags and the preset left open
    recorded = find_project(path).config
    if recorded.get("architecture") != "monolith" and recorded.get("auth") == "jwt":
        # The prompts and the flags both refuse this; a project must never be left half-made by it.
        shutil.rmtree(path)
        raise _fail(ProjectError("--auth jwt needs the monolith type. Nothing was created."))
    save_base(path, path)  # before anything else is added: this is what `fastkiln update` merges against
    project = find_project(path)
    write_contracts(project)
    if project.single_package:
        format_python(add_app_package(project))
    elif project.config.get("auth") == "jwt":
        format_python(add_users_module(project))

    typer.secho(f"Created {path}", fg=typer.colors.GREEN)
    if project.is_agent:
        typer.secho(
            "The agent type is experimental: it has not yet been run against a live model provider. "
            "See its README.",
            fg=typer.colors.YELLOW,
        )
    typer.echo("\nNext:")
    for step in (
        f"cd {path}",
        "uv sync",
        "fastkiln add resource <name>" if project.single_package else "fastkiln add module <name> --example",
        "make up",
        "make migrate",
        "make run",
    ):
        typer.echo(f"  {step}")


def _in_module(project: Project, first: str, second: str | None, what: str) -> tuple[str, str]:
    """Read `[MODULE] NAME`: a monolith needs the module, a service has only its own code."""
    if project.single_package:
        if second is not None:
            raise ProjectError(f"This project has no modules: give only the {what} name.")
        return SERVICE_PACKAGE, first
    if second is None:
        raise ProjectError(f"Give the module, then the {what} name.")
    return first, second


@add_app.command("module")
def add_module_command(
    name: Annotated[str, typer.Argument(help="Module name in snake_case, such as 'billing'.")],
    example: Annotated[
        bool, typer.Option("--example", help="Include a working example resource (notes) with tests.")
    ] = False,
) -> None:
    """Create modules/<name>/ in the standard layout and register it in the app. Monolith only."""
    try:
        project = find_project()
        if project.single_package:
            raise ProjectError(
                "This project's code is one package, app/. Only the monolith type has modules."
            )
        written = add_module(project, name, example=example)
    except ProjectError as error:
        raise _fail(error) from error
    format_python(written)

    typer.secho(f"Created module '{name}' ({len(written)} files) in modules/{name}/", fg=typer.colors.GREEN)
    typer.echo(f"  routes      /api/{name.replace('_', '-')}/v1/...")
    per_schema, per_module = project.schema_per_module, project.migrations_per_module
    typer.echo(f"  tables      {name}.<noun>" if per_schema else f"  tables      {name}_<noun>")
    typer.echo(
        f"  migrations  modules/{name}/migrations/" if per_module else "  migrations  migrations/project/"
    )
    typer.echo("  registered  modules/__init__.py, .importlinter")
    typer.echo("\nNext:")
    if example:
        typer.echo("  make migrate")
    else:
        target = f"module={name} " if per_module else ""
        typer.echo(f'  add a model in modules/{name}/models/, then: make revision {target}m="create tables"')


@add_app.command("resource")
def add_resource_command(
    arguments: Annotated[
        list[str],
        typer.Argument(
            metavar="[MODULE] NAME [FIELD:TYPE]...",
            help="The module (in a monolith), the singular name such as 'invoice', then fields as "
            "name:type, with :optional for a nullable one. "
            "Types: str, text, int, float, bool, decimal, datetime, date, uuid.",
        ),
    ],
    plural: Annotated[str | None, typer.Option(help="The plural, when it isn't regular.")] = None,
) -> None:
    """Create a resource end to end: model, migration, repository, schemas, services, routes, tests.

    In a monolith:  fastkiln add resource billing invoice number:str amount:decimal memo:text:optional

    In a service:   fastkiln add resource invoice number:str amount:decimal memo:text:optional
    """
    try:
        project = find_project()
        names = [argument for argument in arguments if ":" not in argument]
        fields = arguments[len(names) :]
        if any(":" not in field for field in fields) or not 1 <= len(names) <= 2:
            raise ProjectError("Give [MODULE] NAME first, then the fields as name:type.")
        module, name = _in_module(project, names[0], names[1] if len(names) == 2 else None, "resource")
        written = add_resource(project, module, name, fields, plural_name=plural)
    except ProjectError as error:
        raise _fail(error) from error
    _report(
        project,
        f"Created resource '{name}' in {project.module_dir(module).relative_to(project.root)}/",
        written,
    )
    typer.echo("\nNext:\n  make migrate")


@add_app.command("service")
def add_service_command(
    first: Annotated[
        str, typer.Argument(metavar="[MODULE] NAME", help="The module (in a monolith), then the use case.")
    ],
    second: Annotated[str | None, typer.Argument(hidden=True)] = None,
    feature: Annotated[str | None, typer.Option(help="The feature folder under services/.")] = None,
) -> None:
    """Create one use-case class: services/[<feature>/]<name>.py with <Name>Service.execute().

    Name it as verb and noun, such as 'mark_invoice_paid'.
    """
    try:
        project = find_project()
        module, name = _in_module(project, first, second, "service")
        written = [add_service(project, module, name, feature=feature)]
    except ProjectError as error:
        raise _fail(error) from error
    _report(project, "Created service", written)
    deps = project.module_dir(module).relative_to(project.root) / "api" / "deps"
    typer.echo(f"\nNext:\n  build it in {deps}/ and call it from one route")


@add_app.command("task")
def add_task_command(
    first: Annotated[
        str, typer.Argument(metavar="[MODULE] NAME", help="The module (in a monolith), then the task.")
    ],
    second: Annotated[str | None, typer.Argument(hidden=True)] = None,
) -> None:
    """Create one background task: tasks/<name>.py with an async <name>_task().

    Name it as verb and noun, such as 'send_reminders'.
    """
    try:
        project = find_project()
        module, name = _in_module(project, first, second, "task")
        written = [add_task(project, module, name)]
    except ProjectError as error:
        raise _fail(error) from error
    _report(project, "Created task", written)


@add_app.command("view")
def add_view_command(
    module: Annotated[str, typer.Argument(help="The module that owns the table.")],
    resource: Annotated[str, typer.Argument(help="The model to publish, such as 'invoice'.")],
    columns: Annotated[str, typer.Option(help="The columns other modules may read, comma-separated.")] = "",
) -> None:
    """Publish a read-only view of one table, for other modules to join instead of the table itself.

    Monolith only:  fastkiln add view billing invoice --columns id,number,paid
    """
    try:
        project = find_project()
        if project.single_package:
            raise ProjectError(
                "A published view lets other modules join a table. Only the monolith type has modules."
            )
        names = [column.strip() for column in columns.split(",") if column.strip()]
        written = add_view(project, module, resource, names)
    except ProjectError as error:
        raise _fail(error) from error
    _report(project, "Published view", written)
    typer.echo(f"\nNext:\n  re-export it in modules/{module}/interface.py, then: make migrate")


@add_app.command("client")
def add_client_command(
    name: Annotated[str, typer.Argument(help="The other service, such as 'billing'.")],
) -> None:
    """Create a client for another service in shared/clients/. Service projects only."""
    try:
        project = find_project()
        path, setting, added = add_client(project, name)
    except ProjectError as error:
        raise _fail(error) from error
    _report(project, "Created client", [path])
    if added:
        typer.echo(f"  core/config.py: {setting}")
    else:
        typer.echo(f"\nNext:\n  add `{setting}: str` to Settings in core/config.py")


def _report(project: Project, title: str, written: list[Path]) -> None:
    format_python(written)
    typer.secho(f"{title} ({len(written)} file{'s' if len(written) != 1 else ''})", fg=typer.colors.GREEN)
    for path in sorted(written):
        typer.echo(f"  {path.relative_to(project.root)}")


@app.command()
def update(
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show what would change; write nothing.")
    ] = False,
    allow_dirty: Annotated[
        bool, typer.Option("--allow-dirty", help="Update even with uncommitted changes in the project.")
    ] = False,
) -> None:
    """Bring the project's platform files up to this version of fastkiln, keeping your changes to them.

    Covers what `fastkiln new` wrote (core/, db/, shared/, the migration runner, config files).
    Modules and whatever `fastkiln add` created are yours and are left alone.
    """
    try:
        project = find_project()
    except ProjectError as error:
        raise _fail(error) from error
    if not dry_run and not allow_dirty and _uncommitted(project.root):
        raise _fail(
            ProjectError("Commit or stash your changes first, so the update is easy to review and undo.")
        )

    result = update_project(project, dry_run=dry_run)
    if not dry_run:
        write_contracts(project)
    if not result.changed:
        typer.echo(f"Already up to date with fastkiln {__version__}.")
    for title, files in (
        ("Added", result.added),
        ("Updated", result.updated),
        ("Merged with your changes", result.merged),
        ("Removed", result.removed),
        ("Kept your version (no longer generated)", result.kept),
    ):
        if files:
            typer.echo(f"{title}:")
            for file in files:
                typer.echo(f"  {file}")
    if result.conflicts:
        typer.secho(
            "Conflicts to resolve by hand (look for <<<<<<< or a .fastkiln-new file):", fg=typer.colors.YELLOW
        )
        for file in result.conflicts:
            typer.echo(f"  {file}")
    if dry_run:
        typer.echo("\nDry run: nothing was written.")
    elif result.changed:
        typer.echo("\nNext:\n  git diff\n  uv sync\n  make check")


def _uncommitted(root: Path) -> bool:
    """Whether a git work tree at `root` has uncommitted changes. Not a git repository: no."""
    done = subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True, check=False
    )
    return done.returncode == 0 and bool(done.stdout.strip())


@app.command()
def doctor() -> None:
    """Check that the project still matches the layout it was created with."""
    try:
        project = find_project()
        problems = diagnose(project)
    except ProjectError as error:
        raise _fail(error) from error
    if not problems:
        typer.secho("No problems found.", fg=typer.colors.GREEN)
        return
    for problem in problems:
        typer.echo(f"- {problem}")
    raise typer.Exit(code=1)


@app.command()
def sync() -> None:
    """Rewrite the generated files (.importlinter) from the module list."""
    try:
        project: Project = find_project()
        changed = write_contracts(project)
    except ProjectError as error:
        raise _fail(error) from error
    typer.echo(".importlinter updated" if changed else ".importlinter is up to date")
