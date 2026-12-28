# forge

Generate a modular FastAPI backend and add modules to it from the command line, the way
`django-admin startproject` and `startapp` do for Django.

> Working name. Version 0.1 generates one project type, a modular monolith, in four database layouts.

## Use it

```bash
uv run forge new ../shop-api          # asks a few questions; add --yes for the defaults
cd ../shop-api
uv sync
forge add module billing --example    # a module with a working example resource and tests
make up && make migrate && make run   # http://localhost:8000/docs
make check                            # lint, types, import boundaries, rule greps, tests
```

| Command | Does |
|---|---|
| `forge new <path> [options]` | Creates the project: platform (`core/`, `db/`, `shared/`), migration runner, Docker, checks |
| `forge add module <name>` | Creates `modules/<name>/` in the standard layout, mounts its routes at `/api/<name>/v1`, adds it to the migration order and to the import-boundary contracts |
| `forge add module <name> --example` | The same, plus a `notes` resource and a function in the module's public interface |
| `forge add resource <module> <name> [field:type ...]` | A resource end to end: model, migration, repository, schemas, one service per action, routes, tests. Types: `str`, `text`, `int`, `float`, `bool`, `decimal`, `datetime`, `date`, `uuid`; `:optional` makes a field nullable |
| `forge add service <module> <name> [--feature f]` | One use-case class in `services/` |
| `forge add task <module> <name>` | One background task in `tasks/` |
| `forge add view <module> <resource> --columns a,b` | A read-only view of one table for other modules to join: the `Table` in `views.py` and the migration that creates it; a second view of the same table is `_v2` |
| `forge update [--dry-run]` | Brings the platform files up to the installed version of forge, merging with your changes |
| `forge doctor` | Checks the project still matches its layout: registered modules, table names, migration heads, contracts |
| `forge sync` | Rewrites `.importlinter` from the module list |

## Database layouts

Chosen when the project is created, recorded in its `pyproject.toml`, and followed by `forge add module`.

| `--schema` | `--migrations` | Tables | Migrations |
|---|---|---|---|
| `per-module` (default) | `per-module` (default) | `billing.invoices` | `modules/billing/migrations/`, version table in each schema; foreign keys between modules in `migrations/cross_module/` |
| `per-module` | `project` | `billing.invoices` | one history in `migrations/project/` |
| `shared` | `project` | `billing_invoices` | one history in `migrations/project/` |
| `shared` | `per-module` | `billing_invoices` | `modules/billing/migrations/`, version table `alembic_version_billing` |

In every layout, autogenerate for a history sees only the tables of the modules it covers, and never
touches a foreign key between two modules' tables: those are written by hand. With a shared schema the
table name is what says who owns a table, so a model whose table isn't named `<module>_<noun>` is refused.

## Options at creation

| Option | Choices | Adds |
|---|---|---|
| `--auth` | `none` (default) | nothing |
| | `jwt` | a `users` module (register, log in, refresh, `/me`), Argon2 password hashing, access and refresh tokens |
| | `gateway` | verification of identity headers signed by a gateway (HMAC, with a freshness window) |
| | `oidc` | verification of an external provider's bearer tokens by its published keys (JWKS) |
| `--jobs` | `none` (default), `taskiq` | a TaskIQ broker on Redis, `worker.py` (worker and scheduler), `enqueue_after_commit()`, Redis in Docker Compose |
| `--ci` | `none` (default), `github`, `gitlab` | a pipeline that runs `make check` and the models-against-migrations check on a Postgres service |
| `--preset <file>` | a YAML file | answers for these options; a flag wins over the file (see `examples/presets/`) |
| `--observability` | off (default), on | structlog (JSON lines outside local development) and OpenTelemetry tracing, off until `OTEL_ENABLED` is set |

With any auth choice, routes get the caller as `CurrentUser`, a role guard is `Depends(require_roles("admin"))`,
generated resources require a signed-in user, and tests get an `authed_client` fixture. Each option ships its own tests.

## Updating a project

`forge new` saves a copy of every file it generated in the project's `.forge/base/`. `forge update` renders the
installed version's templates with the project's recorded answers and merges three ways per file: the saved copy,
your file, and the new render. Your changes and the template's both survive; where they touch the same lines the
file gets conflict markers and is listed. It refuses to run on uncommitted changes, so the result is one reviewable diff.

It covers what `forge new` wrote: `core/`, `db/`, `shared/`, the migration runner, tests, and config files such as
`pyproject.toml`. Modules, and everything `forge add` created, are the project's own and are never touched.
That includes the `users` module of `--auth jwt`.

## What a generated project enforces

- Layers go one way: `api` → `services` → `repositories` → `models`; a route calls one service.
- A module imports another only through its `interface.py` and `dto.py`; no import cycles between modules.
- `core/`, `db/` and `shared/` never import a module.
- One engine, one session handler; services and repositories never commit.
- A migration history touches only its own modules' tables; `python -m migrations` runs every history in order under a lock.

## Develop

```bash
uv sync
uv run pytest            # fast tests of the generator
uv run pytest -m e2e     # per layout and option: generates a project, runs its `make check`, drives its migrations (needs Docker)
```

Templates live in `src/forge_cli/templates/`: `project/` is a Copier template; `module/`, `resource/`, `example/`, `migrations/` and `pieces/` are plain Jinja.

## Not built yet

The microservice and AI agent project types; presets from a URL; updates to generated modules.
