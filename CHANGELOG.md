# Changelog

## 0.1.0 (2026-12-29)

First version. Three project types: the modular monolith, the microservice and the AI agent.

- `fastkiln new`: a project with a platform (`core/`, `db/`, `shared/`), a migration runner, Docker
  and one `make check` (lint, types, import boundaries, rule greps, tests on Postgres).
  - Four database layouts: a schema per module or one shared schema, with a migration history
    per module or one for the project.
  - Auth: none, built-in JWT with a users module, gateway-signed identity headers, or an external
    OIDC provider.
  - Background jobs with TaskIQ on Redis; structlog and OpenTelemetry; a GitHub or GitLab pipeline.
  - Presets: a YAML file of these choices.
- `fastkiln new --type service`: one small service with its own database: the same layers in `app/`,
  internal-key routes for other services, and a client base for calling them (`fastkiln add client`).
- `fastkiln new --type agent` (experimental: not yet run against a live model provider): an AI agent that answers from its own knowledge base: Pydantic AI, pgvector,
  document ingestion, and chat with streaming. Its tests need no API key.
- `fastkiln add module | resource | service | task | view`. Generated files are formatted with ruff.
- `fastkiln update`: a three-way merge of the platform files with the installed version's templates.
- `fastkiln doctor`, `fastkiln sync`.
