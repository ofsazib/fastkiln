"""The `forge` command."""

from __future__ import annotations

import re
import subprocess
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from forge_cli import __version__
from forge_cli.auth import add_users_module
from forge_cli.boundaries import write_contracts
from forge_cli.doctor import diagnose
from forge_cli.modules import add_module
from forge_cli.pieces import add_service, add_task, add_view
from forge_cli.presets import load_preset, to_answer
from forge_cli.project import Project, ProjectError, find_project
from forge_cli.resources import add_resource
from forge_cli.update import render_project, save_base, update_project


class SchemaStrategy(StrEnum):
    per_module = "per-module"
    shared = "shared"


class MigrationStrategy(StrEnum):
    per_module = "per-module"
    project = "project"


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


app = typer.Typer(no_args_is_help=True, add_completion=False, help=__doc__)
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
    except ProjectError as error:
        raise _fail(error) from error
    data |= {"project_slug": slug, "forge_version": __version__}

    render_project(data, path, ask=not yes)  # asks what the flags and the preset left open
    save_base(path, path)  # before anything else is added: this is what `forge update` merges against
    project = find_project(path)
    write_contracts(project)
    if project.config.get("auth") == "jwt":
        add_users_module(project)

    typer.secho(f"Created {path}", fg=typer.colors.GREEN)
    typer.echo("\nNext:")
    for step in (
        f"cd {path}",
        "uv sync",
        "forge add module <name> --example",
        "make up",
        "make migrate",
        "make run",
    ):
        typer.echo(f"  {step}")


@add_app.command("module")
def add_module_command(
    name: Annotated[str, typer.Argument(help="Module name in snake_case, such as 'billing'.")],
    example: Annotated[
        bool, typer.Option("--example", help="Include a working example resource (notes) with tests.")
    ] = False,
) -> None:
    """Create modules/<name>/ in the standard layout and register it in the app."""
    try:
        project = find_project()
        written = add_module(project, name, example=example)
    except ProjectError as error:
        raise _fail(error) from error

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
    module: Annotated[str, typer.Argument(help="The module that gets the resource.")],
    name: Annotated[str, typer.Argument(help="Singular name, such as 'invoice' or 'invoice_line'.")],
    fields: Annotated[
        list[str] | None,
        typer.Argument(
            help="Fields as name:type, with :optional for a nullable one. "
            "Types: str, text, int, float, bool, decimal, datetime, date, uuid."
        ),
    ] = None,
    plural: Annotated[str | None, typer.Option(help="The plural, when it isn't regular.")] = None,
) -> None:
    """Create a resource end to end: model, migration, repository, schemas, services, routes, tests.

    forge add resource billing invoice number:str amount:decimal paid:bool memo:text:optional
    """
    try:
        project = find_project()
        written = add_resource(project, module, name, fields or [], plural_name=plural)
    except ProjectError as error:
        raise _fail(error) from error
    _report(project, f"Created resource '{name}' in modules/{module}/", written)
    typer.echo("\nNext:\n  make migrate")


@add_app.command("service")
def add_service_command(
    module: Annotated[str, typer.Argument(help="The module that gets the service.")],
    name: Annotated[str, typer.Argument(help="The use case as verb and noun, such as 'mark_invoice_paid'.")],
    feature: Annotated[str | None, typer.Option(help="The feature folder under services/.")] = None,
) -> None:
    """Create one use-case class: services/[<feature>/]<name>.py with <Name>Service.execute()."""
    try:
        project = find_project()
        written = [add_service(project, module, name, feature=feature)]
    except ProjectError as error:
        raise _fail(error) from error
    _report(project, "Created service", written)
    typer.echo(f"\nNext:\n  build it in modules/{module}/api/deps/ and call it from one route")


@add_app.command("task")
def add_task_command(
    module: Annotated[str, typer.Argument(help="The module that gets the task.")],
    name: Annotated[str, typer.Argument(help="The work as verb and noun, such as 'send_reminders'.")],
) -> None:
    """Create one background task: tasks/<name>.py with an async <name>_task()."""
    try:
        project = find_project()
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

    forge add view billing invoice --columns id,number,paid
    """
    try:
        project = find_project()
        names = [column.strip() for column in columns.split(",") if column.strip()]
        written = add_view(project, module, resource, names)
    except ProjectError as error:
        raise _fail(error) from error
    _report(project, "Published view", written)
    typer.echo(f"\nNext:\n  re-export it in modules/{module}/interface.py, then: make migrate")


def _report(project: Project, title: str, written: list[Path]) -> None:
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
    """Bring the project's platform files up to this version of forge, keeping your changes to them.

    Covers what `forge new` wrote (core/, db/, shared/, the migration runner, config files).
    Modules and whatever `forge add` created are yours and are left alone.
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
        typer.echo(f"Already up to date with forge {__version__}.")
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
            "Conflicts to resolve by hand (look for <<<<<<< or a .forge-new file):", fg=typer.colors.YELLOW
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
