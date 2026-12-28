import shutil
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from fastkiln import update as update_module
from fastkiln.cli import app
from fastkiln.project import find_project

runner = CliRunner()


def fastkiln(*arguments: str, code: int = 0) -> str:
    result = runner.invoke(app, list(arguments))
    assert result.exit_code == code, result.output
    return result.output


def edit(path: Path, old: str, new: str) -> None:
    source = path.read_text()
    assert old in source, f"{old!r} not in {path}"
    path.write_text(source.replace(old, new))


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "shop"
    fastkiln("new", str(path), "--yes")
    monkeypatch.chdir(path)
    fastkiln("add", "module", "billing")
    return path


@pytest.fixture
def newer_fastkiln(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stands in for a later release of fastkiln: a copy of the project template, changed in five ways."""
    template = tmp_path / "newer-template"
    shutil.copytree(update_module.PROJECT_TEMPLATE, template)
    files = template / "template"
    edit(
        files / "core/context.py",
        "default=None)\n",
        'default=None)\ntenant_id: ContextVar[str | None] = ContextVar("tenant_id", default=None)\n',
    )
    edit(files / "core/config.py.jinja", "DB_POOL_SIZE: int = 10", "DB_POOL_SIZE: int = 20")
    edit(files / "shared/time.py", "Timestamps are timezone-aware UTC everywhere.", "Every timestamp is UTC.")
    (files / "core/feature_flags.py").write_text('"""New in this release."""\n')
    (files / "tests/test_health.py").unlink()
    monkeypatch.setattr(update_module, "PROJECT_TEMPLATE", template)
    return template


def test_a_new_project_is_up_to_date(project: Path) -> None:
    assert "Already up to date" in fastkiln("update")


def test_update_merges_the_new_release_with_local_changes(project: Path, newer_fastkiln: Path) -> None:
    # What a developer does to generated files between releases.
    edit(
        project / "core/config.py",
        '    LOG_LEVEL: str = "INFO"\n',
        '    LOG_LEVEL: str = "INFO"\n    STRIPE_KEY: str = ""\n',
    )
    edit(
        project / "shared/time.py", "Timestamps are timezone-aware UTC everywhere.", "We only ever store UTC."
    )
    edit(project / "main.py", "app = create_app()", "app = create_app()  # ours")
    modules_before = (project / "modules/__init__.py").read_text()

    output = fastkiln("update")

    # Untouched here, changed in the release: replaced.
    assert "tenant_id" in (project / "core/context.py").read_text()
    # Changed in both, in different places: both changes survive.
    config = (project / "core/config.py").read_text()
    assert "DB_POOL_SIZE: int = 20" in config
    assert 'STRIPE_KEY: str = ""' in config
    assert "<<<<<<<" not in config
    # Changed in both on the same line: marked, and reported.
    assert "<<<<<<< yours" in (project / "shared/time.py").read_text()
    assert "Conflicts to resolve by hand" in output
    assert "shared/time.py" in output.split("Conflicts to resolve by hand")[1]
    # New in the release: added. Gone from the release and untouched here: removed.
    assert (project / "core/feature_flags.py").is_file()
    assert not (project / "tests/test_health.py").exists()
    # Changed only here: left alone. Never generated again: the module list.
    assert "# ours" in (project / "main.py").read_text()
    assert (project / "modules/__init__.py").read_text() == modules_before
    assert find_project(project).modules() == ["billing"]
    assert (project / "modules/billing/interface.py").is_file()

    # The next update starts from this release: nothing left to do, and the local changes stay.
    assert "Already up to date" in fastkiln("update")
    assert 'STRIPE_KEY: str = ""' in (project / "core/config.py").read_text()


def test_dry_run_reports_and_writes_nothing(project: Path, newer_fastkiln: Path) -> None:
    before = {path: path.read_bytes() for path in project.rglob("*") if path.is_file()}

    output = fastkiln("update", "--dry-run")

    assert "core/context.py" in output
    assert "core/feature_flags.py" in output
    assert "Dry run: nothing was written." in output
    assert {path: path.read_bytes() for path in project.rglob("*") if path.is_file()} == before


def test_a_file_deleted_locally_stays_deleted_unless_the_release_changes_it(
    project: Path, newer_fastkiln: Path
) -> None:
    (project / "Dockerfile").unlink()  # unchanged in the release
    (project / "core/context.py").unlink()  # changed in the release

    fastkiln("update")

    assert not (project / "Dockerfile").exists()
    assert (project / "core/context.py").is_file()


def test_update_refuses_uncommitted_changes_in_a_git_repository(project: Path, newer_fastkiln: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)

    refused = fastkiln("update", code=1)

    assert "Commit or stash your changes first" in refused
    assert "tenant_id" not in (project / "core/context.py").read_text()
    assert "Updated:" in fastkiln("update", "--allow-dirty")


def test_without_a_saved_base_update_writes_the_new_file_beside_yours(
    project: Path, newer_fastkiln: Path
) -> None:
    shutil.rmtree(project / ".fastkiln")  # a project made before fastkiln kept a base

    output = fastkiln("update")

    assert "core/context.py" in output.split("Conflicts to resolve by hand")[1]
    assert "tenant_id" not in (project / "core/context.py").read_text()
    assert "tenant_id" in (project / "core/context.py.fastkiln-new").read_text()


def test_doctor_passes_a_new_project_and_names_what_is_wrong(project: Path) -> None:
    assert "No problems found." in fastkiln("doctor")

    (project / "modules/orphan").mkdir()
    (project / "modules/billing/interface.py").unlink()
    (project / ".importlinter").write_text("stale")
    output = fastkiln("doctor", code=1)

    assert "modules/orphan/ exists but is not listed" in output
    assert "modules/billing/interface.py is missing." in output
    assert "run `fastkiln sync`" in output


def test_doctor_checks_table_names_in_a_shared_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "shop"
    fastkiln("new", str(path), "--schema", "shared", "--yes")
    monkeypatch.chdir(path)
    fastkiln("add", "module", "billing")
    fastkiln("add", "resource", "billing", "invoice")
    assert "No problems found." in fastkiln("doctor")

    edit(path / "modules/billing/models/invoice.py", '"billing_invoices"', '"invoices"')

    assert "Table 'invoices' in modules/billing/models/invoice.py must be named 'billing_<noun>'" in fastkiln(
        "doctor", code=1
    )


def test_a_preset_answers_the_questions_and_a_flag_wins_over_it(tmp_path: Path) -> None:
    preset = tmp_path / "team.yml"
    preset.write_text(
        "schema: shared\nmigrations: project\nauth: gateway\nobservability: true\nci: gitlab\npython: 3.12\n"
    )

    fastkiln("new", str(tmp_path / "shop"), "--preset", str(preset), "--auth", "oidc", "--yes")

    config = find_project(tmp_path / "shop").config
    assert config["schema_strategy"] == "shared"
    assert config["migration_strategy"] == "project"
    assert config["auth"] == "oidc"
    assert config["observability"] is True
    assert (tmp_path / "shop/.gitlab-ci.yml").is_file()
    assert not (tmp_path / "shop/.github").exists()
    assert 'requires-python = ">=3.12"' in (tmp_path / "shop/pyproject.toml").read_text()


@pytest.mark.parametrize("content", ["auth: saml\n", "database: mysql\n", "- auth\n"])
def test_a_bad_preset_is_refused_before_anything_is_written(tmp_path: Path, content: str) -> None:
    preset = tmp_path / "team.yml"
    preset.write_text(content)

    fastkiln("new", str(tmp_path / "shop"), "--preset", str(preset), "--yes", code=1)

    assert not (tmp_path / "shop").exists()
