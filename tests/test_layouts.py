"""End to end, across the database layouts and the auth, jobs and observability options:
generate a project, use every generator,
run the project's own checks, then drive its migrations against a real Postgres.

Needs Docker. Run with `pytest -m e2e`.
"""

import os
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from fastkiln.cli import app

pytestmark = pytest.mark.e2e
runner = CliRunner()

# (schema, migrations, auth, jobs, observability).
# Every layout, and every choice of each option, appears at least once.
CASES = [
    ("per-module", "per-module", "jwt", "taskiq", True),
    ("per-module", "project", "gateway", "none", False),
    ("shared", "project", "jwt", "taskiq", False),
    ("shared", "per-module", "oidc", "none", True),
    ("per-module", "per-module", "none", "none", False),
]

# One field of every type, and both kinds of optional field.
FIELDS = [
    "number:str",
    "amount:decimal",
    "paid:bool",
    "due:date",
    "issued_at:datetime",
    "ref:uuid",
    "qty:int",
    "rate:float",
    "memo:text:optional",
    "nickname:str:optional",
]

# A model written by hand, as a developer would after the generators have run.
MODEL = """\
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from db.base import TimestampMixin, UUIDPrimaryKeyMixin
from modules.billing.models.base import Base


class {cls}(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "{table}"

    reference: Mapped[str] = mapped_column(String(50), unique=True)
"""


# The same model in a service or an agent, whose own code is the `app` package.
APP_MODEL = MODEL.replace(
    "from db.base import TimestampMixin, UUIDPrimaryKeyMixin\nfrom modules.billing.models.base import Base",
    "from app.models.base import Base\nfrom db.base import TimestampMixin, UUIDPrimaryKeyMixin",
)


def sh(
    *command: str, cwd: Path | None = None, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess:
    env = {key: value for key, value in (env or os.environ).items() if key != "VIRTUAL_ENV"}
    return subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True, check=False)


def ok(done: subprocess.CompletedProcess) -> str:
    assert done.returncode == 0, f"{done.args}\n{done.stdout[-3000:]}\n{done.stderr[-3000:]}"
    return done.stdout + done.stderr


@pytest.fixture(scope="module")
def postgres() -> Iterator[tuple[str, int]]:
    """A throwaway Postgres container, with pgvector for the agent type: (container id, host port)."""
    started = sh("docker", "run", "-d", "-P", "-e", "POSTGRES_PASSWORD=postgres", "pgvector/pgvector:pg17")
    ok(started)
    # Only stdout: when the image has to be pulled first, the progress goes to stderr.
    container = started.stdout.strip()
    try:
        port = int(ok(sh("docker", "port", container, "5432/tcp")).splitlines()[0].rsplit(":", 1)[1])
        for _ in range(60):
            if sh("docker", "exec", container, "pg_isready", "-U", "postgres").returncode == 0:
                break
            time.sleep(0.5)
        time.sleep(1)
        yield container, port
    finally:
        sh("docker", "rm", "-f", container)


@pytest.mark.parametrize(
    ("schema", "migrations", "auth", "jobs", "observability"),
    CASES,
    ids=[
        f"schema-{s}/migrations-{m}/auth-{a}/jobs-{j}/{'tracing' if o else 'plain'}"
        for s, m, a, j, o in CASES
    ],
)
def test_project(
    schema: str,
    migrations: str,
    auth: str,
    jobs: str,
    observability: bool,
    postgres: tuple[str, int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    container, port = postgres
    per_schema, per_module = schema == "per-module", migrations == "per-module"
    project = tmp_path / "shop"
    database = f"shop_{schema}_{migrations}_{auth}".replace("-", "_")

    options = ["--schema", schema, "--migrations", migrations, "--auth", auth, "--jobs", jobs]
    options.append("--observability" if observability else "--no-observability")
    options += ["--ci", "github" if observability else "gitlab"]
    result = runner.invoke(app, ["new", str(project), *options, "--yes"])
    assert result.exit_code == 0, result.output
    monkeypatch.chdir(project)
    # `billing_plans` starts with another module's name: in a shared schema its tables must not
    # be taken for billing's.
    for arguments in (
        ["module", "billing_plans", "--example"],
        ["module", "billing"],
        ["resource", "billing", "invoice", *FIELDS],
        ["resource", "billing", "category"],
        ["view", "billing", "invoice", "--columns", "id,number,paid"],
        ["view", "billing", "invoice", "--columns", "id,amount,issued_at"],
        ["service", "billing", "mark_invoice_paid", "--feature", "invoices"],
        ["task", "billing", "send_reminders"],
    ):
        result = runner.invoke(app, ["add", *arguments])
        assert result.exit_code == 0, result.output

    ok(sh("uv", "sync", "--quiet", cwd=project))
    # The project's own gate: lint, types, import boundaries, rule greps, and its tests on Postgres:
    # the generated CRUD tests of each resource, the published views against their Tables, and the
    # tests that ship with the chosen auth, jobs and observability options.
    ok(sh("make", "check", cwd=project))
    assert "No problems found." in runner.invoke(app, ["doctor"]).output
    assert "Already up to date" in runner.invoke(app, ["update", "--allow-dirty"]).output

    def psql(sql: str, db: str = database) -> str:
        return ok(sh("docker", "exec", container, "psql", "-U", "postgres", "-d", db, "-Atc", sql))

    psql(f"CREATE DATABASE {database}", db="postgres")
    env = {
        **os.environ,
        "DATABASE_URL": f"postgresql+asyncpg://postgres:postgres@localhost:{port}/{database}",
    }

    def migrate(*arguments: str) -> subprocess.CompletedProcess:
        return sh("uv", "run", "python", "-m", "migrations", *arguments, cwd=project, env=env)

    ok(migrate("upgrade"))
    # The generated models and the generated migrations agree, for every field type.
    ok(migrate("check"))
    notes = "billing_plans.notes" if per_schema else "billing_plans_notes"
    view = "billing_api.invoices_v2" if per_schema else "billing_api_invoices_v2"
    assert psql(f"SELECT count(*) FROM {notes}").strip() == "0"
    assert psql(f"SELECT count(*) FROM {view}").strip() == "0"

    # A new model without a migration fails the check; its autogenerated revision touches only
    # its own table.
    payments = "payments" if per_schema else "billing_payments"
    models = project / "modules/billing/models"
    (models / "payment.py").write_text(MODEL.format(cls="Payment", table=payments))
    assert migrate("check").returncode != 0

    history = "billing" if per_module else "project"
    versions = project / (
        "modules/billing/migrations/versions" if per_module else "migrations/project/versions"
    )
    before = set(versions.glob("*.py"))
    ok(migrate("revision", history, "-m", "create payments"))
    (revision,) = set(versions.glob("*.py")) - before
    source = revision.read_text()
    assert f'"{payments}"' in source
    assert not any(other in source for other in ("notes", "invoices", "users")), source
    assert "drop_" not in source.split("def downgrade")[0], source

    ok(migrate("upgrade"))
    ok(migrate("check"))
    ok(sh("make", "lint", cwd=project))  # the generated revision is formatted

    # A foreign key between two modules' tables is written by hand; autogenerate leaves it alone.
    qualified = f"billing.{payments}" if per_schema else payments
    psql(f"ALTER TABLE {qualified} ADD CONSTRAINT fk_across FOREIGN KEY (id) REFERENCES {notes} (id)")
    ok(migrate("check"))
    psql(f"ALTER TABLE {qualified} DROP CONSTRAINT fk_across")

    # Down and up again: the views go before the table they read.
    ok(migrate("downgrade", history, "base"))
    assert psql(f"SELECT to_regclass('{qualified}') IS NULL").strip() == "t"
    assert psql(f"SELECT to_regclass('{view}') IS NULL").strip() == "t"
    ok(migrate("upgrade"))
    ok(migrate("current"))

    if not per_schema:
        # In a shared schema the table name says who owns it, so a wrong name is refused.
        (models / "ledger.py").write_text(MODEL.format(cls="Ledger", table="ledger"))
        refused = migrate("check")
        assert refused.returncode != 0
        assert "must start with 'billing_'" in refused.stderr


# (auth, jobs, observability) for the service type.
SERVICE_CASES = [("gateway", "taskiq", True), ("none", "none", False)]

INTERNAL_ROUTE = """\
from fastapi import APIRouter

from shared.responses import ResponseModel

router = APIRouter()


@router.get("/ping")
async def ping() -> ResponseModel[None]:
    return ResponseModel.ok(None)
"""

INTERNAL_ROUTE_TEST = """\
import pytest
from httpx import AsyncClient

from core.config import get_settings

URL = "/api/v1/internal/ping"


async def test_internal_routes_need_a_key(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTERNAL_API_KEYS", '["k1"]')
    get_settings.cache_clear()
    try:
        assert (await client.get(URL)).status_code == 401
        assert (await client.get(URL, headers={"x-internal-key": "k1"})).status_code == 200
    finally:
        get_settings.cache_clear()
"""


@pytest.mark.parametrize(
    ("auth", "jobs", "observability"),
    SERVICE_CASES,
    ids=["/".join(f"{v}" for v in case) for case in SERVICE_CASES],
)
def test_service(
    auth: str,
    jobs: str,
    observability: bool,
    postgres: tuple[str, int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    container, port = postgres
    project = tmp_path / "orders"
    database = f"orders_{auth}"

    # The oldest Python the templates claim to support.
    monkeypatch.setenv("UV_PYTHON", "3.12")
    options = ["--type", "service", "--python", "3.12", "--auth", auth, "--jobs", jobs, "--ci", "github"]
    options.append("--observability" if observability else "--no-observability")
    result = runner.invoke(app, ["new", str(project), *options, "--yes"])
    assert result.exit_code == 0, result.output
    monkeypatch.chdir(project)
    for arguments in (
        ["resource", "invoice", *FIELDS],
        ["resource", "category"],
        ["service", "mark_invoice_paid", "--feature", "invoices"],
        ["task", "send_reminders"],
        ["client", "billing"],
    ):
        result = runner.invoke(app, ["add", *arguments])
        assert result.exit_code == 0, result.output
    # A route for other services, and a test that it is mounted and guarded.
    (project / "app/api/v1/internal/ping.py").write_text(INTERNAL_ROUTE)
    (project / "tests/test_internal_mount.py").write_text(INTERNAL_ROUTE_TEST)

    ok(sh("uv", "sync", "--quiet", cwd=project))
    ok(sh("make", "check", cwd=project))
    assert "No problems found." in runner.invoke(app, ["doctor"]).output
    assert "Already up to date" in runner.invoke(app, ["update", "--allow-dirty"]).output

    # Business code may not talk HTTP itself: only a client in shared/clients/ does.
    (project / "app/services/direct_call.py").write_text('import httpx\n\n__all__ = ["httpx"]\n')
    refused = sh("make", "boundaries", cwd=project)
    assert refused.returncode != 0
    assert "app.services.direct_call" in refused.stdout
    (project / "app/services/direct_call.py").unlink()

    def psql(sql: str, db: str = database) -> str:
        return ok(sh("docker", "exec", container, "psql", "-U", "postgres", "-d", db, "-Atc", sql))

    psql(f"CREATE DATABASE {database}", db="postgres")
    env = {
        **os.environ,
        "DATABASE_URL": f"postgresql+asyncpg://postgres:postgres@localhost:{port}/{database}",
    }

    def migrate(*arguments: str) -> subprocess.CompletedProcess:
        return sh("uv", "run", "python", "-m", "migrations", *arguments, cwd=project, env=env)

    ok(migrate("upgrade"))
    ok(migrate("check"))
    assert psql("SELECT count(*) FROM invoices").strip() == "0"

    (project / "app/models/payment.py").write_text(APP_MODEL.format(cls="Payment", table="payments"))
    assert migrate("check").returncode != 0
    versions = project / "migrations/project/versions"
    before = set(versions.glob("*.py"))
    ok(migrate("revision", "project", "-m", "create payments"))
    (revision,) = set(versions.glob("*.py")) - before
    source = revision.read_text()
    assert '"payments"' in source
    assert "invoices" not in source and "drop_" not in source.split("def downgrade")[0], source
    ok(migrate("upgrade"))
    ok(migrate("check"))

    ok(migrate("downgrade", "project", "base"))
    assert psql("SELECT to_regclass('payments') IS NULL").strip() == "t"
    ok(migrate("upgrade"))


# (auth, jobs, observability) for the agent type.
AGENT_CASES = [("gateway", "taskiq", True), ("none", "none", False)]


@pytest.mark.parametrize(
    ("auth", "jobs", "observability"),
    AGENT_CASES,
    ids=["/".join(f"{v}" for v in case) for case in AGENT_CASES],
)
def test_agent(
    auth: str,
    jobs: str,
    observability: bool,
    postgres: tuple[str, int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    container, port = postgres
    project = tmp_path / "helpdesk"
    database = f"helpdesk_{auth}"

    # The newest Python the templates claim to support.
    monkeypatch.setenv("UV_PYTHON", "3.14")
    options = ["--type", "agent", "--python", "3.14", "--auth", auth, "--jobs", jobs, "--ci", "gitlab"]
    options.append("--observability" if observability else "--no-observability")
    result = runner.invoke(app, ["new", str(project), *options, "--yes"])
    assert result.exit_code == 0, result.output
    monkeypatch.chdir(project)
    for arguments in (
        ["resource", "feedback", "rating:int", "comment:text:optional", "--plural", "feedback_entries"],
        ["service", "summarize_document", "--feature", "documents"],
        ["task", "reindex_documents"],
    ):
        result = runner.invoke(app, ["add", *arguments])
        assert result.exit_code == 0, result.output

    # No model key is set: the project's tests must not need one.
    keyless = {k: v for k, v in os.environ.items() if k not in {"ANTHROPIC_API_KEY", "OPENAI_API_KEY"}}
    ok(sh("uv", "sync", "--quiet", cwd=project))
    ok(sh("make", "check", cwd=project, env=keyless))
    assert "No problems found." in runner.invoke(app, ["doctor"]).output
    assert "Already up to date" in runner.invoke(app, ["update", "--allow-dirty"]).output

    def psql(sql: str, db: str = database) -> str:
        return ok(sh("docker", "exec", container, "psql", "-U", "postgres", "-d", db, "-Atc", sql))

    psql(f"CREATE DATABASE {database}", db="postgres")
    env = {**keyless, "DATABASE_URL": f"postgresql+asyncpg://postgres:postgres@localhost:{port}/{database}"}

    def migrate(*arguments: str) -> subprocess.CompletedProcess:
        return sh("uv", "run", "python", "-m", "migrations", *arguments, cwd=project, env=env)

    ok(migrate("upgrade"))
    # The generated models and migration agree, vector column and HNSW index included.
    ok(migrate("check"))
    assert psql("SELECT count(*) FROM pg_extension WHERE extname = 'vector'").strip() == "1"
    assert "hnsw" in psql("SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_chunks_embedding'")

    (project / "app/models/payment.py").write_text(APP_MODEL.format(cls="Payment", table="payments"))
    assert migrate("check").returncode != 0
    versions = project / "migrations/project/versions"
    before = set(versions.glob("*.py"))
    ok(migrate("revision", "project", "-m", "create payments"))
    (revision,) = set(versions.glob("*.py")) - before
    source = revision.read_text()
    assert '"payments"' in source
    assert not any(other in source for other in ("chunks", "documents", "feedback")), source
    ok(migrate("upgrade"))
    ok(migrate("check"))
    ok(sh("make", "lint", cwd=project))

    ok(migrate("downgrade", "project", "base"))
    assert psql("SELECT to_regclass('chunks') IS NULL").strip() == "t"
    ok(migrate("upgrade"))


# A commit of this repository from before several template changes: the DEBUG setting was removed,
# the JWT secret rules tightened, and tests added. Old enough to make an update do real work.
OLDER_FASTKILN = "5ad6a23"
REPOSITORY = Path(__file__).resolve().parent.parent


def test_update_from_an_older_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A project made by an older fastkiln, edited by hand, then brought up to this one."""
    if sh("git", "cat-file", "-e", f"{OLDER_FASTKILN}^{{commit}}", cwd=REPOSITORY).returncode != 0:
        pytest.skip(f"this checkout has no commit {OLDER_FASTKILN} (a shallow clone, or rewritten history)")
    project = tmp_path / "shop"

    def older(*arguments: str, cwd: Path = tmp_path) -> None:
        source = f"git+file://{REPOSITORY}@{OLDER_FASTKILN}"
        ok(sh("uvx", "--quiet", "--from", source, "fastkiln", *arguments, cwd=cwd))

    def git(*arguments: str) -> None:
        ok(sh("git", "-c", "user.name=dev", "-c", "user.email=dev@example.com", *arguments, cwd=project))

    older("new", str(project), "--auth", "jwt", "--jobs", "taskiq", "--yes")
    older("add", "module", "billing", "--example", cwd=project)
    assert "DEBUG" in (project / "core/config.py").read_text()

    # What a developer does to generated files between releases.
    config = project / "core/config.py"
    config.write_text(
        config.read_text().replace(
            '    LOG_LEVEL: str = "INFO"\n', '    LOG_LEVEL: str = "INFO"\n    STRIPE_TIMEOUT: float = 10.0\n'
        )
    )
    with (project / "Makefile").open("a") as makefile:
        makefile.write("\nseed:\n\tuv run python scripts/seed.py\n")
    git("init", "-q")
    git("add", "-A")
    git("commit", "-qm", "generated, then edited")

    monkeypatch.chdir(project)
    result = runner.invoke(app, ["update"])
    assert result.exit_code == 0, result.output
    assert "Conflicts" not in result.output, result.output
    assert "core/config.py" in result.output.split("Merged with your changes:")[1]

    merged = config.read_text()
    assert "STRIPE_TIMEOUT: float = 10.0" in merged  # ours
    assert "DEBUG" not in merged  # theirs
    assert "at least 32 bytes" in merged  # theirs
    assert "seed:" in (project / "Makefile").read_text()
    assert (project / "tests/test_errors.py").is_file()
    assert not [
        p
        for p in project.rglob("*")
        if p.is_file() and ".venv" not in p.parts and p.suffix == ".py" and "<<<<<<<" in p.read_text()
    ]

    # The updated platform still works with modules the older version generated.
    ok(sh("uv", "sync", "--quiet", cwd=project))
    ok(sh("make", "check", cwd=project))
    assert "No problems found." in runner.invoke(app, ["doctor"]).output
