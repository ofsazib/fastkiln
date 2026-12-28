from pathlib import Path

import pytest
from typer.testing import CliRunner

from fastkiln.cli import app
from fastkiln.project import find_project

runner = CliRunner()


def fastkiln(*arguments: str, code: int = 0) -> str:
    result = runner.invoke(app, list(arguments))
    assert result.exit_code == code, result.output
    return result.output


@pytest.fixture
def service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "orders"
    fastkiln("new", str(path), "--type", "service", "--yes")
    monkeypatch.chdir(path)
    return path


def test_a_service_is_one_module_in_app_with_one_history(service: Path) -> None:
    project = find_project(service)

    assert project.is_service
    assert project.config["schema_strategy"] == "single"
    assert project.config["migration_strategy"] == "project"
    assert project.modules() == ["app"]
    for file in ("app/api/v1/internal/__init__.py", "app/models/base.py", "migrations/project/env.py"):
        assert (service / file).is_file(), file
    for file in ("shared/clients/http.py", "shared/auth/internal.py", "tests/test_clients.py"):
        assert (service / file).is_file(), file
    for absent in ("modules", "app/interface.py", "migrations/cross_module", "shared/auth/guards.py"):
        assert not (service / absent).exists(), absent
    assert "A microservice" in (service / "README.md").read_text()
    assert "[importlinter:contract:clients]" in (service / ".importlinter").read_text()
    assert "schema_strategy" not in (service / ".copier-answers.yml").read_text()
    assert "No problems found." in fastkiln("doctor")
    assert "Already up to date" in fastkiln("update")


def test_a_monolith_has_none_of_the_service_pieces(tmp_path: Path) -> None:
    fastkiln("new", str(tmp_path / "shop"), "--yes")

    for absent in ("app", "shared/clients", "shared/auth", "tests/test_clients.py"):
        assert not (tmp_path / "shop" / absent).exists(), absent
    assert "httpx" not in (tmp_path / "shop/pyproject.toml").read_text().split("[dependency-groups]")[0]


def test_add_resource_takes_no_module_in_a_service(service: Path) -> None:
    fastkiln("add", "resource", "invoice_line", "sku:str", "qty:int")

    routes = (service / "app/api/v1/external/invoice_lines.py").read_text()
    tests = (service / "app/tests/api/test_invoice_lines.py").read_text()
    model = (service / "app/models/invoice_line.py").read_text()
    assert "from app.api.deps.invoice_lines import (" in routes
    assert 'URL = "/api/v1/invoice-lines"' in tests
    assert '"invoice_line_not_found"' in tests
    assert '__tablename__ = "invoice_lines"' in model
    assert 'code = "invoice_line_not_found"' in (service / "app/errors.py").read_text()
    migration = next((service / "migrations/project/versions").glob("*_create_invoice_lines.py")).read_text()
    assert "schema=" not in migration
    leftovers = [
        p for p in (service / "app").rglob("*.py") if "{{" in p.read_text() or "modules." in p.read_text()
    ]
    assert leftovers == []


def test_add_service_and_task_take_no_module_in_a_service(service: Path) -> None:
    fastkiln("add", "service", "mark_invoice_paid", "--feature", "invoices")
    fastkiln("add", "task", "send_reminders")

    assert (service / "app/services/invoices/mark_invoice_paid.py").is_file()
    assert (service / "app/tasks/send_reminders.py").is_file()
    assert "give only the service name" in fastkiln("add", "service", "billing", "mark_paid", code=1)


def test_add_client_writes_the_client_and_its_setting(service: Path) -> None:
    output = fastkiln("add", "client", "billing")

    client = (service / "shared/clients/billing.py").read_text()
    assert "class BillingClient(ServiceClient):" in client
    assert "return BillingClient(get_settings().BILLING_URL)" in client
    assert '    BILLING_URL: str = "http://billing:8000"\n' in (service / "core/config.py").read_text()
    assert "BILLING_URL" in output
    assert "already exists" in fastkiln("add", "client", "billing", code=1)


def test_what_a_service_refuses(service: Path, tmp_path: Path) -> None:
    assert "Only the monolith type has modules" in fastkiln("add", "module", "billing", code=1)
    assert "Only the monolith type has modules" in fastkiln(
        "add", "view", "app", "invoice", "--columns", "id", code=1
    )

    jwt = fastkiln("new", str(tmp_path / "a"), "--type", "service", "--auth", "jwt", "--yes", code=1)
    layout = fastkiln("new", str(tmp_path / "b"), "--type", "service", "--schema", "shared", "--yes", code=1)
    assert "Use gateway or oidc" in jwt
    assert "drop --schema and --migrations" in layout
    assert not (tmp_path / "a").exists()
    assert not (tmp_path / "b").exists()


def test_a_monolith_still_needs_the_module_and_has_no_clients(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fastkiln("new", str(tmp_path / "shop"), "--yes")
    monkeypatch.chdir(tmp_path / "shop")
    fastkiln("add", "module", "billing")

    assert "Give the module, then the resource name." in fastkiln(
        "add", "resource", "invoice", "n:str", code=1
    )
    assert "for the service project type" in fastkiln("add", "client", "billing", code=1)
    fastkiln("add", "resource", "billing", "invoice", "n:str")
    assert (tmp_path / "shop/modules/billing/models/invoice.py").is_file()
