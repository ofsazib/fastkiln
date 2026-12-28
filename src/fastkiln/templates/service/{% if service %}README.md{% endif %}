# app

The service's own code. It owns the whole database and the routes under `/api/v1/`.

| You are writing | It goes in |
|---|---|
| A route for signed-in users | `api/v1/external/<resource>.py`; every file there is mounted. Thin: parse, call one service, return `ResponseModel`. |
| A route for other services | `api/v1/internal/<resource>.py`, under `/api/v1/internal/`; every call must carry an internal key |
| How a service is built | `api/deps/<resource>.py`: a provider function and its `Annotated` alias |
| What a route answers | `api/v1/schemas/<resource>.py`: `<Noun>Read`, `<Noun>ListItem` |
| What a use case takes or returns | `schemas/<resource>.py`: `<Noun>Create`, `<Noun>Update`, `<Noun>Details`, `<Noun>Summary` |
| A business action | `services/<feature>/<action>.py`: one class `<Verb><Noun>Service`, one `async def execute(...)`. Never commits. |
| A query or write | `repositories/<aggregate>.py`: `<Aggregate>Repository`. Flushes, never commits. |
| A table | `models/<aggregate>.py`, on `Base`; every file there is imported |
| An access rule or a pure business rule | `policies.py` (no I/O) |
| An error | `errors.py`: a subclass of a `shared.errors` class with a unique `code` |
| Background work | `tasks/<name>.py`: takes IDs, opens `unit_of_work()`, calls a use case |
| A call to another service | a client in `shared/clients/`, passed into the use case that needs it |

Create `policies.py`, `tasks/`, `enums.py` and `constants.py` when the service first needs them.

```bash
fastkiln add resource invoice number:str amount:decimal memo:text:optional   # every layer, with tests
fastkiln add service mark_invoice_paid --feature invoices
fastkiln add task send_reminders
fastkiln add client billing                                                  # a client for another service
```

After changing a model: `make revision m="what changed"`, read the generated file, then `make migrate`.
