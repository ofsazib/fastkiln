# fastkiln

Generate a FastAPI backend and add to it from the command line, the way `django-admin startproject`
and `startapp` do for Django. The name is "fast" plus "kiln", the oven that fires clay into bricks.

Three project types:

| `--type` | Generates | Its own code lives in |
|---|---|---|
| `monolith` (default) | A modular monolith: several modules in one app, each owning its tables and reachable only through its interface | `modules/<name>/` |
| `service` | A microservice: one small service with its own database, internal-key routes for other services, and a client base for calling them | `app/` |
| `agent` | An AI agent that answers from its own knowledge base (RAG): Pydantic AI, pgvector, document ingestion, and chat with streaming | `app/` |

All three share the same platform (`core/`, `db/`, `shared/`), the same layers and the same `make check`.

## Use it

```bash
uv run fastkiln new ../shop-api          # asks a few questions; add --yes for the defaults
cd ../shop-api
uv sync
fastkiln add module billing --example    # a module with a working example resource and tests
make up && make migrate && make run   # http://localhost:8000/docs
make check                            # lint, types, import boundaries, rule greps, tests
```

A service or an agent has no modules, so its commands take no module name:

```bash
uv run fastkiln new ../orders --type service --yes
cd ../orders && uv sync
fastkiln add resource invoice number:str amount:decimal
fastkiln add client billing              # a client for another service, in shared/clients/
```

| Command | Does |
|---|---|
| `fastkiln new <path> [options]` | Creates the project: platform (`core/`, `db/`, `shared/`), migration runner, Docker, checks |
| `fastkiln add module <name>` | Creates `modules/<name>/` in the standard layout, mounts its routes at `/api/<name>/v1`, adds it to the migration order and to the import-boundary contracts |
| `fastkiln add module <name> --example` | The same, plus a `notes` resource and a function in the module's public interface |
| `fastkiln add resource <module> <name> [field:type ...]` | A resource end to end: model, migration, repository, schemas, one service per action, routes, tests. Types: `str`, `text`, `int`, `float`, `bool`, `decimal`, `datetime`, `date`, `uuid`; `:optional` makes a field nullable |
| `fastkiln add service <module> <name> [--feature f]` | One use-case class in `services/` |
| `fastkiln add task <module> <name>` | One background task in `tasks/` |
| `fastkiln add view <module> <resource> --columns a,b` | A read-only view of one table for other modules to join: the `Table` in `views.py` and the migration that creates it; a second view of the same table is `_v2` |
| `fastkiln add client <name>` | Service only: a client for another service, with its URL setting. Every call gets a timeout, the internal key and the request ID; reads are retried, `POST` and `PATCH` never |
| `fastkiln update [--dry-run]` | Brings the platform files up to the installed version of fastkiln, merging with your changes |
| `fastkiln doctor` | Checks the project still matches its layout: registered modules, table names, migration heads, contracts |
| `fastkiln sync` | Rewrites `.importlinter` from the module list |

## The service type

- Routes are under `/api/v1/`. Those under `app/api/v1/internal/` answer only a call carrying one of
  `INTERNAL_API_KEYS`; listing two keys allows rotation.
- It has one schema and one migration history, so `--schema` and `--migrations` don't apply.
- `--auth` may be `none`, `gateway` or `oidc`. `jwt` is refused: it adds a users module, which a single service
  doesn't have.
- `add module` and `add view` are refused: another module is another service, and data is shared through the API.
- `make check` also refuses `httpx` in `app/`: other systems are called only through `shared/clients/`.

## The agent type

```bash
uv run fastkiln new ../helpdesk --type agent --yes
```

- **Knowledge base:** `POST /api/v1/documents` splits a text into overlapping chunks, embeds each one and stores
  them in Postgres with pgvector (an HNSW index on cosine distance).
- **Assistant:** `app/agents/assistant.py` is a Pydantic AI agent with one tool, `search_knowledge`. The model
  decides when to search. `POST /api/v1/chat` returns the answer with its sources; `POST /api/v1/chat/stream`
  streams it as server-sent events.
- **Models:** `LLM_MODEL` defaults to `anthropic:claude-opus-5-6` and `EMBEDDING_MODEL` to
  `openai:text-embedding-3-small`. Both are Pydantic AI `<provider>:<model>` names, so another provider is a setting.
- **Tests need no API key:** the generated tests run the assistant on Pydantic AI's `TestModel` and compute
  embeddings locally. They test the wiring, not the quality of the answers.
- It is laid out like a service (`app/`, one schema, one history) with an `agents` layer between `services` and
  `repositories`. `--auth` may be `none`, `gateway` or `oidc`; `add module`, `add view` and `add client` are refused.
- There is no conversation memory: each request is answered on its own.

## Database layouts

These apply to the monolith type.

Chosen when the project is created, recorded in its `pyproject.toml`, and followed by `fastkiln add module`.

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

`fastkiln new` saves a copy of every file it generated in the project's `.fastkiln/base/`. `fastkiln update` renders the
installed version's templates with the project's recorded answers and merges three ways per file: the saved copy,
your file, and the new render. Your changes and the template's both survive; where they touch the same lines the
file gets conflict markers and is listed. It refuses to run on uncommitted changes, so the result is one reviewable diff.

It covers what `fastkiln new` wrote: `core/`, `db/`, `shared/`, the migration runner, tests, and config files such as
`pyproject.toml`. Modules, and everything `fastkiln add` created, are the project's own and are never touched.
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

Templates live in `src/fastkiln/templates/`: `project/` is a Copier template; `module/`, `service/`, `agent/`, `users/`, `resource/`, `example/`, `migrations/` and `pieces/` are plain Jinja. The generators format what they write with ruff, using the target project's settings.

## Not built yet

Conversation memory for the agent type; a workspace of several services; presets from a URL; updates to generated modules.
