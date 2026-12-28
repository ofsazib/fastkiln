# Changelog

## 0.1.0 (unreleased)

First version. One project type, the modular monolith.

- `forge new`: a project with a platform (`core/`, `db/`, `shared/`), a migration runner, Docker
  and one `make check` (lint, types, import boundaries, rule greps, tests on Postgres).
  - Four database layouts: a schema per module or one shared schema, with a migration history
    per module or one for the project.
  - Auth: none, built-in JWT with a users module, gateway-signed identity headers, or an external
    OIDC provider.
  - Background jobs with TaskIQ on Redis; structlog and OpenTelemetry; a GitHub or GitLab pipeline.
  - Presets: a YAML file of these choices.
- `forge add module | resource | service | task | view`.
- `forge update`: a three-way merge of the platform files with the installed version's templates.
- `forge doctor`, `forge sync`.
