from pathlib import Path

import pytest
from typer.testing import CliRunner

from fastkiln.cli import app
from fastkiln.project import find_project

runner = CliRunner()


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "shop-api"
    result = runner.invoke(app, ["new", str(path), "--yes"])
    assert result.exit_code == 0, result.output
    monkeypatch.chdir(path)
    return path


def test_new_creates_the_platform_and_records_the_choices(project: Path) -> None:
    for file in (
        "main.py",
        "core/app.py",
        "db/session.py",
        "shared/errors/base.py",
        "migrations/__main__.py",
    ):
        assert (project / file).is_file(), file

    found = find_project(project / "core")
    assert found.root == project
    assert found.config["schema_strategy"] == "per_module"
    assert found.config["migration_strategy"] == "per_module"
    assert found.modules() == []
    assert "shop_api" in (project / "core/config.py").read_text()
    assert "[importlinter:contract:platform]" in (project / ".importlinter").read_text()


def test_an_unexpected_error_can_never_be_answered_with_a_traceback(project: Path) -> None:
    # FastAPI's debug mode answers an unhandled error with its traceback, so it is never switched on.
    assert "debug=settings" not in (project / "core/app.py").read_text()
    assert "DEBUG" not in (project / "core/config.py").read_text()
    assert "DEBUG" not in (project / ".env.example").read_text()
    assert (project / "tests/test_errors.py").is_file()


def test_the_rule_check_reads_only_the_projects_own_code(project: Path) -> None:
    """A CI runner may keep a dependency cache inside the project folder; its code is not ours to judge."""
    import subprocess
    import sys

    cached = project / ".uv-cache/archive/sqlalchemy/engine.py"
    cached.parent.mkdir(parents=True)
    cached.write_text("def make():\n    return create_async_engine('x')\n")

    done = subprocess.run(
        [sys.executable, "scripts/check_rules.py"], cwd=project, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stdout

    (project / "shared/leak.py").write_text("def make():\n    return create_async_engine('x')\n")
    done = subprocess.run(
        [sys.executable, "scripts/check_rules.py"], cwd=project, capture_output=True, text=True, check=False
    )
    assert done.returncode == 1
    assert "shared/leak.py:2: only db/ creates an engine" in done.stdout


def test_new_refuses_a_folder_that_is_not_empty(project: Path) -> None:
    result = runner.invoke(app, ["new", str(project), "--yes"])

    assert result.exit_code == 1
    assert "not empty" in result.output


def test_add_module_creates_registers_and_guards_it(project: Path) -> None:
    result = runner.invoke(app, ["add", "module", "billing"])
    assert result.exit_code == 0, result.output

    module = project / "modules/billing"
    for file in (
        "interface.py",
        "dto.py",
        "api/v1/external/__init__.py",
        "models/base.py",
        "migrations/env.py",
    ):
        assert (module / file).is_file(), file
    assert not (module / "services/notes").exists()
    assert 'module_metadata("billing")' in (module / "models/base.py").read_text()
    assert find_project().modules() == ["billing"]

    contracts = (project / ".importlinter").read_text()
    assert "[importlinter:contract:billing-public]" in contracts
    assert "    modules.billing\n" in contracts


@pytest.mark.parametrize("count", [1, 2, 3])
def test_the_module_list_is_written_the_way_the_projects_formatter_wants_it(
    project: Path, count: int
) -> None:
    """One module is the common case, and the one where a tuple is formatted differently."""
    import subprocess
    import sys

    for name in ["billing", "catalog", "orders"][:count]:
        assert runner.invoke(app, ["add", "module", name]).exit_code == 0

    listing = project / "modules/__init__.py"
    check = [sys.executable, "-m", "ruff", "format", "--check", "--no-cache", str(listing)]
    done = subprocess.run(check, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stdout + listing.read_text()
    assert len(find_project().modules()) == count


def test_add_module_with_example_adds_a_resource_its_migration_and_tests(project: Path) -> None:
    runner.invoke(app, ["add", "module", "billing"])
    result = runner.invoke(app, ["add", "module", "team_notes", "--example"])
    assert result.exit_code == 0, result.output

    module = project / "modules/team_notes"
    assert (module / "services/notes/create.py").is_file()
    assert (module / "tests/api/test_notes.py").is_file()
    assert '"/api/team-notes/v1/notes"' in (module / "tests/api/test_notes.py").read_text()
    assert len(list((module / "migrations/versions").glob("*_team_notes_create_notes.py"))) == 1
    assert find_project().modules() == ["billing", "team_notes"]
    # No template syntax may be left in any generated file.
    leftovers = [p for p in project.rglob("*.py") if "{{" in p.read_text() or "{%" in p.read_text()]
    assert leftovers == []


@pytest.mark.parametrize("name", ["Billing", "2fast", "class", "shared", "orders_api", "my-module"])
def test_add_module_refuses_bad_names(project: Path, name: str) -> None:
    result = runner.invoke(app, ["add", "module", name])

    assert result.exit_code == 1
    assert find_project().modules() == []


def test_add_module_refuses_a_duplicate(project: Path) -> None:
    runner.invoke(app, ["add", "module", "billing"])

    result = runner.invoke(app, ["add", "module", "billing"])

    assert result.exit_code == 1
    assert "already exists" in result.output


def test_add_module_outside_a_project_says_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["add", "module", "billing"])

    assert result.exit_code == 1
    assert "Not inside a fastkiln project" in result.output


def test_shared_schema_prefixes_tables_and_project_history_chains_revisions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "shop"
    result = runner.invoke(app, ["new", str(path), "--schema", "shared", "--migrations", "project", "--yes"])
    assert result.exit_code == 0, result.output
    monkeypatch.chdir(path)

    runner.invoke(app, ["add", "module", "notes", "--example"])
    result = runner.invoke(app, ["add", "module", "wiki", "--example"])
    assert result.exit_code == 0, result.output

    assert not (path / "modules/notes/migrations").exists()
    assert not (path / "migrations/cross_module").exists()
    assert '__tablename__ = "wiki_notes"' in (path / "modules/wiki/models/note.py").read_text()
    first = next((path / "migrations/project/versions").glob("*_create_notes_notes.py")).read_text()
    second = next((path / "migrations/project/versions").glob("*_create_wiki_notes.py")).read_text()
    assert "down_revision: str | None = None" in first
    revision = first.split('revision: str = "')[1].split('"')[0]
    assert f'down_revision: str | None = "{revision}"' in second
    assert "schema=" not in second


def new_project(path: Path, *options: str) -> Path:
    result = runner.invoke(app, ["new", str(path), *options, "--yes"])
    assert result.exit_code == 0, result.output
    return path


def test_without_options_there_is_no_auth_jobs_or_tracing_code(project: Path) -> None:
    assert not (project / "shared/auth").exists()
    assert not (project / "shared/queue.py").exists()
    assert not (project / "worker.py").exists()
    assert not (project / "core/observability.py").exists()
    assert "structlog" not in (project / "pyproject.toml").read_text()
    assert find_project(project).config["auth"] == "none"


def test_auth_jwt_adds_the_users_module_first(tmp_path: Path) -> None:
    path = new_project(tmp_path / "shop", "--auth", "jwt")

    assert find_project(path).modules() == ["users"]
    assert (path / "shared/auth/tokens.py").is_file()
    assert (path / "shared/auth/passwords.py").is_file()
    assert not (path / "shared/auth/gateway.py").exists()
    assert (path / "modules/users/api/v1/public/sessions.py").is_file()
    assert len(list((path / "modules/users/migrations/versions").glob("*_create_users.py"))) == 1
    assert "JWT_SECRET" in (path / "core/config.py").read_text()
    assert "[importlinter:contract:users-public]" in (path / ".importlinter").read_text()


def test_auth_jwt_in_a_shared_schema_prefixes_the_users_table(tmp_path: Path) -> None:
    path = new_project(tmp_path / "shop", "--auth", "jwt", "--schema", "shared", "--migrations", "project")

    assert '__tablename__ = "users_users"' in (path / "modules/users/models/user.py").read_text()
    assert len(list((path / "migrations/project/versions").glob("*_create_users_users.py"))) == 1


@pytest.mark.parametrize(("auth", "file"), [("gateway", "gateway.py"), ("oidc", "oidc.py")])
def test_external_auth_adds_its_check_and_no_users_module(tmp_path: Path, auth: str, file: str) -> None:
    path = new_project(tmp_path / "shop", "--auth", auth)

    assert (path / "shared/auth" / file).is_file()
    assert (path / "tests/test_auth.py").is_file()
    assert not (path / "shared/auth/tokens.py").exists()
    assert find_project(path).modules() == []


def test_resources_require_sign_in_when_the_project_has_auth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = new_project(tmp_path / "shop", "--auth", "gateway")
    monkeypatch.chdir(path)
    runner.invoke(app, ["add", "module", "billing"])
    result = runner.invoke(app, ["add", "resource", "billing", "invoice"])
    assert result.exit_code == 0, result.output

    routes = (path / "modules/billing/api/v1/external/invoices.py").read_text()
    tests = (path / "modules/billing/tests/api/test_invoices.py").read_text()
    assert 'APIRouter(prefix="/invoices", dependencies=[Depends(get_current_user)])' in routes
    assert "async def test_invoices_need_a_signed_in_user(client: AsyncClient)" in tests
    assert "async def test_get_returns_the_invoice(authed_client: AsyncClient)" in tests


def test_jobs_taskiq_adds_the_broker_and_registers_generated_tasks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = new_project(tmp_path / "shop", "--jobs", "taskiq", "--observability")
    monkeypatch.chdir(path)
    runner.invoke(app, ["add", "module", "billing"])
    runner.invoke(app, ["add", "task", "billing", "send_reminders"])

    assert (path / "shared/queue.py").is_file()
    assert (path / "worker.py").is_file()
    assert (path / "core/observability.py").is_file()
    assert "redis:" in (path / "docker-compose.yml").read_text()
    task = (path / "modules/billing/tasks/send_reminders.py").read_text()
    assert "@broker.task\nasync def send_reminders_task() -> None:" in task
    leftovers = [p for p in path.rglob("*") if p.is_file() and ("{%" in p.name or "{%" in p.read_text())]
    assert leftovers == []


@pytest.mark.parametrize(
    ("ci", "file"), [("github", ".github/workflows/ci.yml"), ("gitlab", ".gitlab-ci.yml")]
)
def test_ci_adds_a_pipeline_that_parses(tmp_path: Path, ci: str, file: str) -> None:
    import yaml

    path = new_project(tmp_path / "shop", "--ci", ci)

    pipeline = (path / file).read_text()
    assert yaml.safe_load(pipeline)
    assert "make check" in pipeline
    assert "{%" not in pipeline
    assert len(list(path.glob(".git*"))) == 2  # .gitignore and the one pipeline asked for


def test_the_generated_github_pipeline_matches_the_job_that_exercises_it(tmp_path: Path) -> None:
    """This repository's `generated-ci` job runs the generated workflow's steps against its own
    Postgres service. That only proves something while the two declare the same service."""
    import yaml

    path = new_project(tmp_path / "shop", "--ci", "github")
    generated = yaml.safe_load((path / ".github/workflows/ci.yml").read_text())["jobs"]["check"]
    ours = yaml.safe_load((Path(__file__).parent.parent / ".github/workflows/ci.yml").read_text())["jobs"]

    assert generated["services"] == ours["generated-ci"]["services"]
    assert "localhost:5432/test" in generated["env"]["TEST_DATABASE_URL"]
    assert [step["run"] for step in generated["steps"] if "run" in step][:2] == ["uv sync", "make check"]


def test_new_saves_what_it_generated_and_no_machine_paths(project: Path) -> None:
    assert (project / ".fastkiln/base/core/app.py.base").read_text() == (project / "core/app.py").read_text()
    assert not list((project / ".fastkiln").rglob("*.py"))
    assert not (project / ".fastkiln/base/modules").exists()
    assert "_src_path" not in (project / ".copier-answers.yml").read_text()
