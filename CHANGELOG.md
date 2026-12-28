# Changelog

## 0.1.0 (unreleased)

First version. Two project types: the modular monolith and the microservice.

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
- `fastkiln add module | resource | service | task | view`.
- `fastkiln update`: a three-way merge of the platform files with the installed version's templates.
- `fastkiln doctor`, `fastkiln sync`.
