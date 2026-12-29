<div align="center">

# fastkiln

**Generate a production-shaped FastAPI backend, then keep scaffolding inside it.**

`django-admin startproject` and `startapp`, for FastAPI: one command creates the project,
and more commands add modules, resources, services and tasks that follow its rules.

[![CI](https://github.com/ofsazib/fastkiln/actions/workflows/ci.yml/badge.svg)](https://github.com/ofsazib/fastkiln/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/fastkiln.svg)](https://pypi.org/project/fastkiln/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.12 | 3.13 | 3.14](https://img.shields.io/badge/python-3.12%20%7C%203.13%20%7C%203.14-blue.svg)](pyproject.toml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)

[Quick start](#quick-start) ·
[Project types](#project-types) ·
[Architecture](#architecture) ·
[Commands](#commands) ·
[Options](#options) ·
[Updating](#updating-a-project) ·
[Contributing](#contributing)

</div>

---

> [!NOTE]
> fastkiln is at version 0.1, an alpha. The command line and the generated layout may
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
Generated projects are tested on Python 3.12, 3.13 and 3.14, on macOS and Linux. They rely on `make`,
so on Windows use WSL.

Install the command:

```bash
uv tool install fastkiln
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
| `agent` (experimental) | An AI agent that answers from its own knowledge base (RAG): Pydantic AI, pgvector, document ingestion, and chat with streaming | `app/` |

**Which one?** Pick `monolith` for a product with several business areas and one team or a few: you get
clear ownership without running a distributed system. Pick `service` when the thing is small, owns its
own data and sits beside other services. Pick `agent` when the job is answering questions from documents.

All three share the same platform, the same layers and the same `make check`. The next section shows
what each one looks like before you create it.

## Architecture

### What every type shares

Every project has the same **platform**: three folders with no business rules in them, plus the
migration runner. Your own code sits on top and is the only thing that differs between types.

```text
<project>/
├── main.py                  # app = create_app()
├── core/                    # framework wiring only
│   ├── config.py            #   settings, read once from the environment and .env
│   ├── app.py               #   the app factory: middleware, error handlers, routes
│   ├── lifespan.py          #   startup and shutdown of shared resources
│   ├── logging.py           #   one line per record, with the request ID
│   ├── health.py            #   /health and /health/ready
│   └── discovery.py         #   drop a file in a folder and it is registered
├── db/                      # the one database layer
│   ├── engine.py            #   the single async engine
│   ├── session.py           #   who commits: the request, or unit_of_work()
│   ├── base.py              #   model base, constraint naming, id and timestamp mixins
│   └── alembic_env.py       #   what each migration history may see
├── shared/                  # building blocks with no business meaning
│   ├── errors/              #   AppError, one subclass per HTTP meaning, the handlers
│   ├── responses.py         #   the response envelope
│   ├── pagination.py        #   bounded pages
│   ├── repository.py        #   BaseRepository[Model]
│   ├── types.py             #   SessionDep and friends
│   └── middleware/          #   request ID
├── migrations/              # python -m migrations: upgrade, revision, check, downgrade
├── tests/                   # platform tests: health, error handling
├── conftest.py              # a real Postgres, one rolled-back transaction per test
├── scripts/check_rules.py   # the rules a linter can't express
├── .importlinter            # the import boundaries, as contracts
├── Makefile                 # run, check, test, migrate, revision
├── Dockerfile
└── docker-compose.yml
```

**Dependencies point one way.** Your code may use the platform; the platform never imports your code.

```mermaid
flowchart TB
    CODE["Your code<br/>modules/ or app/"]
    SHARED["shared/<br/>errors, responses, pagination, repository"]
    DB["db/<br/>engine, session, model base"]
    CORE["core/<br/>settings, app factory, lifespan"]
    CODE --> SHARED
    CODE --> DB
    CODE --> CORE
    SHARED --> DB
    SHARED --> CORE
    DB --> CORE
```

**Inside your code, layers go one way too:** `api` → `services` → `repositories` → `models`. A request
takes the same path in every type:

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as Route (api/)
    participant S as Service (services/)
    participant P as Repository (repositories/)
    participant D as Postgres
    C->>R: HTTP request
    R->>S: execute(db, input)
    S->>P: query or add, then flush
    P->>D: SQL
    D-->>P: rows
    P-->>S: models
    alt success
        S-->>R: result schema
        Note over R,D: the request commits once, before the response is sent
        R-->>C: 200 with the envelope
    else the service raises an AppError
        Note over R,D: everything is rolled back
        R-->>C: 4xx with a stable error code
    end
```

| You are writing | It goes in | Rule |
|---|---|---|
| A route | `api/v1/external/<resource>.py` | Thin: parse the input, call one service, return the envelope. No `try`, no `HTTPException`, no queries |
| What a route answers | `api/v1/schemas/<resource>.py` | Versioned with the API: `<Noun>Read`, `<Noun>ListItem` |
| How a service is built | `api/deps/<resource>.py` | A provider function and its `Annotated` alias |
| A business action | `services/<feature>/<action>.py` | One class per use case, one `execute()`. Never commits |
| What a service takes and returns | `schemas/<resource>.py` | `<Noun>Create`, `<Noun>Update`, `<Noun>Details`, `<Noun>Summary` |
| A query or a write | `repositories/<aggregate>.py` | Flushes, never commits; returns models, never schemas |
| A table | `models/<aggregate>.py` | Every file in the folder is imported, so migrations see it |
| An error | `errors.py` | A subclass of a `shared.errors` class with a unique code |
| Background work | `tasks/<name>.py` | Takes IDs, opens `unit_of_work()`, calls a service |

Every response has the same shape, success or failure:

```json
{"success": false, "message": "Invoice not found", "data": null,
 "error": {"code": "billing_invoice_not_found", "details": null}}
```

### Monolith

Several modules in one app and one database. Each module is a small copy of the layers above, owns
its tables, and shows other modules one file.

```text
shop-api/
├── core/  db/  shared/              # the platform, as above
├── migrations/
│   └── cross_module/                # foreign keys between modules' tables, run last
└── modules/
    ├── __init__.py                  # MODULES: the one list of modules, in migration order
    └── billing/
        ├── interface.py             # PUBLIC: the only file other modules may import
        ├── dto.py                   # PUBLIC: what interface.py returns, plain data
        ├── views.py                 # read-only views this module publishes for others to join
        ├── errors.py
        ├── api/
        │   ├── deps/invoices.py
        │   └── v1/                  # a breaking change is a new v2/ folder; v1 stays
        │       ├── external/invoices.py
        │       └── schemas/invoices.py
        ├── schemas/invoices.py
        ├── services/invoices/       # create.py  get.py  list.py  update.py  delete.py
        ├── repositories/invoices.py
        ├── models/                  # base.py  invoice.py
        ├── tasks/send_reminders.py
        ├── migrations/              # this module's own history
        │   └── versions/
        └── tests/api/test_invoices.py
```

Routes are mounted at `/api/<module>/v1/...`, so `billing` serves `/api/billing/v1/invoices`.

**How modules talk to each other.** There are two ways in, and both belong to the owning module:

```mermaid
flowchart LR
    subgraph ORDERS["orders module"]
        OS["a service"]
        OR["a repository"]
    end
    subgraph BILLING["billing module"]
        I["interface.py<br/>returns DTOs"]
        BS["services, repositories"]
        T[("billing.invoices")]
        V[("billing_api.invoices_v1<br/>published view")]
    end
    OS -- "call: a few records, or a change" --> I
    I --> BS --> T
    OR -- "SQL join on the view" --> V
    V -. "defined over" .-> T
    OS -- "never: import models or services" --x BS
    OR -- "never: query the table" --x T
```

- **Ask for records, or ask for a change:** call a function in the other module's `interface.py`. It
  takes your session, so the call is part of your transaction, and it returns DTOs, never ORM objects.
- **Join, sort or page on another module's data:** join a read-only view that module publishes
  (`fastkiln add view`). A breaking change to a view is a new `_v2` beside the old one.
- **Never** import another module's models, services or repositories, and never query its tables.
  `make check` fails if you do, and also fails on an import cycle between modules.
- **Foreign keys between modules** are never declared on a model. They are written by hand in
  `migrations/cross_module/`, and autogenerate leaves them alone.

Where a module's tables live, and how its migrations are kept, are two choices made at creation:
see [Database layouts](#options). With `--auth jwt` the project also gets a ready `users` module.

### Service

One small service with its own database. Its code is one module's layers in `app/`, with no
`interface.py`: other services reach it over HTTP, not by import.

```text
orders/
├── core/  db/                       # the platform, as above
├── shared/
│   ├── ...                          # errors, responses, pagination, repository
│   ├── auth/internal.py             # require_internal_key, for routes other services call
│   └── clients/
│       ├── http.py                  # ServiceClient: the base every client builds on
│       └── billing.py               # from: fastkiln add client billing
├── migrations/project/              # the service's one migration history
└── app/
    ├── errors.py
    ├── api/
    │   ├── deps/orders.py
    │   └── v1/
    │       ├── external/orders.py   # for this service's own callers
    │       ├── internal/            # for other services: every route needs an internal key
    │       └── schemas/orders.py
    ├── schemas/orders.py
    ├── services/orders/             # create.py  get.py  list.py  update.py  delete.py
    ├── repositories/orders.py
    ├── models/                      # base.py  order.py
    └── tests/api/test_orders.py
```

Routes are mounted at `/api/v1/...`, and the ones for other services at `/api/v1/internal/...`.

```mermaid
flowchart LR
    U["Users, through a gateway"] -- "/api/v1/..." --> EXT["external routes"]
    OTHER["Another service"] -- "/api/v1/internal/...<br/>x-internal-key" --> INT["internal routes"]
    subgraph SVC["this service"]
        EXT --> S["services"]
        INT --> S
        S --> R["repositories"] --> D[("its own database")]
        S --> CL["shared/clients"]
    end
    CL -- "timeout, key, request ID<br/>retries for reads only" --> BILLING["billing service"]
```

- **Being called:** a route under `app/api/v1/internal/` answers only a call carrying one of
  `INTERNAL_API_KEYS`. Listing two keys lets you rotate one without downtime.
- **Calling out:** `fastkiln add client billing` writes a client and its URL setting. Every call gets
  a timeout, this service's key and the current request ID. Reads are retried when the other service
  is briefly down; `POST` and `PATCH` never are, since a retry could charge or create twice.
- **Enforced:** `make check` refuses `httpx` anywhere in `app/`. Business code takes a client.
- **One schema, one migration history,** so `--schema` and `--migrations` don't apply. `--auth` may be
  `none`, `gateway` or `oidc`.
- There is no shared database and no shared transaction: a change that spans two services is a call
  that can fail, and the caller decides what to do then.

### Agent

A service-shaped project whose job is answering questions from its own documents. It adds one layer,
`agents`, between `services` and `repositories`.

> [!WARNING]
> **Experimental.** Everything around the model is tested: chunking, storage, search order, tool calls,
> streaming, and what happens without an API key. The assistant has not yet been run against a live
> provider, so the default instructions and retrieval settings are untuned. Expect to adjust them, and
> please [open an issue](https://github.com/ofsazib/fastkiln/issues) with what you find.

```text
helpdesk/
├── core/  db/                       # the platform, as above
├── shared/
│   ├── ...                          # errors, responses, pagination, repository
│   └── llm/
│       ├── embeddings.py            # the one place the embedding model is called
│       ├── errors.py                # ModelNotConfiguredError (503)
│       └── startup.py               # warns at startup about a model that can't be used
├── migrations/project/              # one history; the first revision enables pgvector
└── app/
    ├── agents/
    │   └── assistant.py             # the Pydantic AI agent, its instructions and its one tool
    ├── api/
    │   ├── deps/                    # chat.py  documents.py
    │   └── v1/
    │       ├── external/            # chat.py  documents.py
    │       └── schemas/
    ├── schemas/                     # chat.py  documents.py
    ├── services/
    │   ├── documents/               # ingest.py  list.py  delete.py  _chunking.py
    │   └── chat/                    # answer.py  stream.py
    ├── repositories/                # documents.py  chunks.py (nearest passages)
    ├── models/                      # document.py  chunk.py (the vector column and its index)
    └── tests/
        ├── conftest.py              # a scripted model and local embeddings: no API key needed
        ├── api/                     # documents, chat, and what happens without a key
        ├── services/                # search order
        └── unit/                    # chunking
```

| Route | Does |
|---|---|
| `POST /api/v1/documents` | Adds a text to the knowledge base |
| `GET /api/v1/documents` | Lists the documents |
| `DELETE /api/v1/documents/{id}` | Removes a document and its chunks |
| `POST /api/v1/chat` | Answers a question, with the passages it searched |
| `POST /api/v1/chat/stream` | The same answer as server-sent events |

```mermaid
flowchart TB
    subgraph INGEST["Adding a document"]
        direction LR
        A1["POST /documents"] --> A2["split into overlapping chunks<br/>about 1,000 characters"]
        A2 --> A3["embed each chunk"] --> A4[("chunks<br/>pgvector, HNSW index")]
    end
    subgraph ASK["Asking a question"]
        direction LR
        B1["POST /chat"] --> B2["assistant<br/>Pydantic AI agent"]
        B2 -- "decides to call" --> B3["search_knowledge tool"]
        B3 --> B4["embed the query"] --> B5["nearest chunks<br/>by cosine distance"]
        B5 -- "passages" --> B2
        B2 --> B6["answer + sources"]
    end
    A4 -. "searched by" .-> B5
```

- **The model decides when to search,** and may search more than once. Every passage a search
  returned comes back in `sources`, with its document and distance.
- **Models are settings.** `LLM_MODEL` defaults to `anthropic:claude-opus-5-6` and `EMBEDDING_MODEL`
  to `openai:text-embedding-3-small`. Both are [Pydantic AI](https://ai.pydantic.dev)
  `<provider>:<model>` names, so another provider is a change of setting and its API key.
- **Without a key the app still starts.** It logs which setting is unusable, and a request that needs
  that model answers 503 with the code `model_not_configured`.
- **Tests need no API key.** They run the assistant on Pydantic AI's `TestModel` and compute
  embeddings locally. That tests the wiring, not the quality of the answers.
- **A tool gets what it needs from the agent's `deps`** (the session, repositories), never from globals.
  A new tool is a function decorated with `@assistant.tool`; a second agent is a new file beside it.
- **Limits to know:** there is no conversation memory, so each request is answered on its own. The
  vector size is fixed by `EMBEDDING_DIMENSIONS` in `app/models/chunk.py`; a model with another size
  needs a migration and every document added again.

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

- The agent type out of experimental: runs against live providers, tuned defaults, conversation memory
- A workspace of several services behind a gateway
- Presets loaded from a URL
- Updates for generated modules, not only the platform
- Unique, index and foreign-key options on resource fields

## Contributing

Issues, feedback and pull requests are welcome; [CONTRIBUTING.md](CONTRIBUTING.md) has the details.
For a larger change, open an issue first so the approach can be agreed before you write it.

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
