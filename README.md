<div align="center">

# fastkiln

**Generate a production-shaped FastAPI backend, then keep scaffolding inside it.**

`django-admin startproject` and `startapp`, for FastAPI: one command creates the project,
and more commands add modules, resources, services and tasks that follow its rules.

[![CI](https://github.com/ofsazib/fastkiln/actions/workflows/ci.yml/badge.svg)](https://github.com/ofsazib/fastkiln/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.12 | 3.13 | 3.14](https://img.shields.io/badge/python-3.12%20%7C%203.13%20%7C%203.14-blue.svg)](pyproject.toml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)

[Quick start](#quick-start) ·
[Project types](#project-types) ·
[Commands](#commands) ·
[Options](#options) ·
[Updating](#updating-a-project) ·
[Contributing](#contributing)

</div>

---

> [!NOTE]
> fastkiln is at version 0.1 and not yet on PyPI. The command line and the generated layout may
> still change before 1.0. The name is "fast" plus "kiln", the oven that fires clay into bricks.

## Why

Most FastAPI templates give you a folder structure and leave. Six months later the structure has
drifted, every module looks different, and nothing stops one module from reaching into another's
tables.

fastkiln generates the structure **and the checks that keep it**:

- **Rules are enforced, not documented.** One `make check` runs lint, types, import-boundary
  contracts, rule greps and the tests. A route that skips the service layer, or a module that
  imports another's models, fails the build.
- **Scaffolding continues after day one.** `fastkiln add resource billing invoice number:str amount:decimal`
  writes the model, migration, repository, schemas, one service per action, routes and tests,
  already wired together.
- **Your choices are recorded.** The database layout, auth and other options chosen at creation
  are stored in the project, and every later command follows them.
- **Projects can be updated.** `fastkiln update` merges newer templates into the platform files
  three ways, so your edits survive.

## Quick start

Requirements: Python 3.12+, [uv](https://docs.astral.sh/uv/), and Docker for the database and the tests.

Install the command from this repository:

```bash
uv tool install git+https://github.com/ofsazib/fastkiln
```

Create a project and add a module with a working example:

```bash
fastkiln new shop-api --yes
```

```bash
cd shop-api && uv sync
```

```bash
fastkiln add module billing --example
```

Run it:

```bash
make up && make migrate && make run
```

Open <http://localhost:8000/docs>. Then run the project's own gate:

```bash
make check
```

Leave out `--yes` and `fastkiln new` asks each question instead of taking the defaults.

## Project types

| `--type` | Generates | Your code lives in |
|---|---|---|
| `monolith` (default) | A modular monolith: several modules in one app, each owning its tables and reachable only through its interface | `modules/<name>/` |
| `service` | A microservice: one small service with its own database, internal-key routes for other services, and a client base for calling them | `app/` |
| `agent` | An AI agent that answers from its own knowledge base (RAG): Pydantic AI, pgvector, document ingestion, and chat with streaming | `app/` |

All three share the same platform, the same layers and the same `make check`.

<details>
<summary><b>What a generated monolith looks like</b></summary>

```text
shop-api/
├── main.py                  # app = create_app()
├── core/                    # settings, app factory, lifespan, logging
├── db/                      # the one engine, sessions and transactions, model bases
├── shared/                  # errors, response envelope, pagination, base repository
├── migrations/              # python -m migrations: every history, in order, under a lock
├── modules/
│   └── billing/
│       ├── interface.py     # the only file other modules may import (with dto.py)
│       ├── dto.py
│       ├── errors.py
│       ├── api/
│       │   ├── deps/        # where services are built, one file per resource
│       │   └── v1/
│       │       ├── external/    # routes, one file per resource, mounted automatically
│       │       └── schemas/     # what version 1 answers
│       ├── schemas/         # what services take and return
│       ├── services/        # one class per use case, one execute() each
│       ├── repositories/    # queries; flush, never commit
│       ├── models/          # ORM models, imported automatically
│       ├── migrations/      # this module's own history
│       └── tests/
├── tests/
├── scripts/check_rules.py
├── Makefile                 # run, check, test, migrate, revision
├── Dockerfile
└── docker-compose.yml
```

</details>

### The service type

```bash
fastkiln new orders --type service --yes
```

- Routes are under `/api/v1/`. Those in `app/api/v1/internal/` answer only a call carrying one of
  `INTERNAL_API_KEYS`; listing two keys allows rotation.
- `fastkiln add client billing` writes a client for another service. Every call gets a timeout, the
  internal key and the request ID. Reads are retried; `POST` and `PATCH` never are.
- `make check` refuses `httpx` anywhere in `app/`: other systems are reached only through a client.

### The agent type

```bash
fastkiln new helpdesk --type agent --yes
```

- **Knowledge base:** `POST /api/v1/documents` splits a text into overlapping chunks, embeds each
  one and stores them in Postgres with pgvector (an HNSW index on cosine distance).
- **Assistant:** `app/agents/assistant.py` is a [Pydantic AI](https://ai.pydantic.dev) agent with one
  tool, `search_knowledge`. `POST /api/v1/chat` returns the answer with its sources, and
  `POST /api/v1/chat/stream` streams it as server-sent events.
- **Models are settings.** `LLM_MODEL` defaults to `anthropic:claude-opus-5-6` and `EMBEDDING_MODEL`
  to `openai:text-embedding-3-small`; another provider is a change of setting.
- **Tests need no API key.** They run the assistant on Pydantic AI's `TestModel` and compute
  embeddings locally. That tests the wiring, not the quality of the answers.

## Commands

| Command | Does |
|---|---|
| `fastkiln new <path> [options]` | Creates the project: platform, migration runner, Docker, checks |
| `fastkiln add module <name> [--example]` | Monolith: a module in the standard layout, mounted at `/api/<name>/v1` and added to the migration order and the boundary contracts |
| `fastkiln add resource [module] <name> [field:type ...]` | A resource end to end: model, migration, repository, schemas, one service per action, routes, tests |
| `fastkiln add service [module] <name> [--feature f]` | One use-case class in `services/` |
| `fastkiln add task [module] <name>` | One background task in `tasks/` |
| `fastkiln add view <module> <resource> --columns a,b` | Monolith: a read-only view of one table for other modules to join, with its migration |
| `fastkiln add client <name>` | Service: a client for another service, with its URL setting |
| `fastkiln update [--dry-run]` | Brings the platform files up to the installed version, merging with your changes |
| `fastkiln doctor` | Checks the project still matches its layout |
| `fastkiln sync` | Rewrites the import-boundary contracts from the module list |

A service or an agent has no modules, so its `add` commands take no module name.

**Field types** for `add resource`: `str`, `text`, `int`, `float`, `bool`, `decimal`, `datetime`,
`date`, `uuid`. Add `:optional` for a nullable field:

```bash
fastkiln add resource billing invoice number:str amount:decimal paid:bool memo:text:optional
```

## Options

Chosen at creation, recorded in the project's `pyproject.toml`, and followed by every later command.

| Option | Choices | Adds |
|---|---|---|
| `--type` | `monolith` (default), `service`, `agent` | see [Project types](#project-types) |
| `--schema` | `per-module` (default), `shared` | where a module's tables live (monolith) |
| `--migrations` | `per-module` (default), `project` | one migration history per module, or one for the project (monolith) |
| `--auth` | `none` (default) | nothing |
| | `jwt` | a `users` module (register, log in, refresh, `/me`), Argon2 password hashing, access and refresh tokens (monolith) |
| | `gateway` | verification of identity headers signed by a gateway |
| | `oidc` | verification of an external provider's bearer tokens by its published keys |
| `--jobs` | `none` (default), `taskiq` | a TaskIQ broker on Redis, a worker and scheduler, `enqueue_after_commit()` |
| `--observability` | off (default), on | structlog and OpenTelemetry tracing |
| `--ci` | `none` (default), `github`, `gitlab` | a pipeline that runs the checks on a Postgres service |
| `--preset <file>` | a YAML file | answers for these options; a flag wins over the file |

A preset keeps a team's conventions as data. See [`examples/presets/`](examples/presets/).

<details>
<summary><b>Database layouts (monolith)</b></summary>

| `--schema` | `--migrations` | Tables | Migrations |
|---|---|---|---|
| `per-module` | `per-module` | `billing.invoices` | `modules/billing/migrations/`, version table in each schema; foreign keys between modules in `migrations/cross_module/` |
| `per-module` | `project` | `billing.invoices` | one history in `migrations/project/` |
| `shared` | `project` | `billing_invoices` | one history in `migrations/project/` |
| `shared` | `per-module` | `billing_invoices` | `modules/billing/migrations/`, version table `alembic_version_billing` |

In every layout, autogenerate for a history sees only the tables of the modules it covers, and never
touches a foreign key between two modules' tables: those are written by hand. With a shared schema,
the table name says who owns a table, so a model whose table isn't named `<module>_<noun>` is refused.

</details>

## What a generated project enforces

- **Layers go one way:** `api` → `services` → `repositories` → `models`. A route calls one service.
- **Modules have a public face.** One module imports another only through its `interface.py` and
  `dto.py`, and there are no import cycles between modules.
- **The platform stays clean.** `core/`, `db/` and `shared/` never import business code.
- **One owner per transaction.** Services and repositories never commit; the request commits once
  and rolls back on any error.
- **Errors are typed.** Services raise `AppError` subclasses with stable codes; routes have no
  `try` and no `HTTPException`.
- **Migrations stay in their lane.** A history touches only its own modules' tables, and
  `python -m migrations` runs every history in order under a lock.

These are checked by [import-linter](https://import-linter.readthedocs.io) contracts and a small rule
script, both run by `make check`.

## Updating a project

`fastkiln new` saves a copy of every file it generated in the project's `.fastkiln/base/`.
`fastkiln update` renders the installed version's templates with the project's recorded answers and
merges three ways per file: the saved copy, your file, and the new render.

- Your changes and the template's both survive.
- Where they touch the same lines, the file gets conflict markers and is listed.
- It refuses to run on uncommitted changes, so the result is one reviewable diff.

It covers what `fastkiln new` wrote: the platform, the migration runner and config files. Modules,
`app/`, and everything `fastkiln add` created are the project's own and are never touched.

## The stack it generates

| Area | Choice |
|---|---|
| Web | [FastAPI](https://fastapi.tiangolo.com), Pydantic v2, pydantic-settings |
| Database | Postgres, [SQLAlchemy 2.1](https://www.sqlalchemy.org) (async, asyncpg), [Alembic](https://alembic.sqlalchemy.org) |
| Tooling | [uv](https://docs.astral.sh/uv/), [ruff](https://docs.astral.sh/ruff/), [ty](https://docs.astral.sh/ty/), [import-linter](https://import-linter.readthedocs.io) |
| Tests | pytest on a real Postgres ([testcontainers](https://testcontainers.com)), a transaction rolled back per test |
| Optional | [TaskIQ](https://taskiq-python.github.io), structlog, OpenTelemetry, [Pydantic AI](https://ai.pydantic.dev), pgvector |

## Roadmap

- Conversation memory for the agent type
- A workspace of several services behind a gateway
- Presets loaded from a URL
- Updates for generated modules, not only the platform
- Unique, index and foreign-key options on resource fields

## Contributing

Issues and pull requests are welcome. For a larger change, open an issue first so the approach can
be agreed before you write it.

```bash
git clone https://github.com/ofsazib/fastkiln && cd fastkiln
```

```bash
uv sync
```

| Command | Runs |
|---|---|
| `uv run pytest` | The fast tests of the generators (seconds) |
| `uv run pytest -m e2e` | End to end, across the project types and options: generates a project, runs its `make check`, drives its migrations. Needs Docker; takes a few minutes |
| `uv run ruff check . && uv run ruff format --check .` | Lint and formatting |

Templates live in `src/fastkiln/templates/`. `project/` is a [Copier](https://copier.readthedocs.io)
template; `module/`, `service/`, `agent/`, `users/`, `resource/`, `example/`, `migrations/` and `pieces/`
are plain Jinja. A change to a template should come with an end-to-end case that generates a project
using it, since a generated project that fails its own `make check` is the bug that matters most.

See [CHANGELOG.md](CHANGELOG.md) for what each version adds.

## License

[MIT](LICENSE) © Omar Faruk Sazib
