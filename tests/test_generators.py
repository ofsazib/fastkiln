from pathlib import Path

import pytest
from typer.testing import CliRunner

from fastkiln.cli import app
from fastkiln.editing import add_import
from fastkiln.fields import parse_fields
from fastkiln.naming import plural, snake
from fastkiln.pieces import model_columns
from fastkiln.project import ProjectError

runner = CliRunner()


def fastkiln(*arguments: str) -> str:
    result = runner.invoke(app, list(arguments))
    assert result.exit_code == 0, result.output
    return result.output


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "shop"
    fastkiln("new", str(path), "--yes")
    monkeypatch.chdir(path)
    fastkiln("add", "module", "billing")
    return path


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        ("invoice", "invoices"),
        ("category", "categories"),
        ("box", "boxes"),
        ("day", "days"),
        ("invoice_line", "invoice_lines"),
    ],
)
def test_plural(word: str, expected: str) -> None:
    assert plural(word) == expected


def test_snake_accepts_camel_case_and_refuses_the_rest() -> None:
    assert snake("InvoiceLine", "resource") == "invoice_line"
    with pytest.raises(ProjectError):
        snake("2fast", "resource")


def test_parse_fields() -> None:
    number, memo = parse_fields(["number:str", "memo:text:optional"])

    assert number.model_line == "number: Mapped[str] = mapped_column(String(255))"
    assert number.create_line == "number: str = Field(min_length=1, max_length=255)"
    assert memo.model_line == "memo: Mapped[str | None] = mapped_column(Text)"
    assert memo.migration_line == 'sa.Column("memo", sa.Text(), nullable=True),'


@pytest.mark.parametrize(
    "spec", ["id:str", "number", "number:varchar", "number:str:unique", "Number:str", "date:date"]
)
def test_parse_fields_refuses(spec: str) -> None:
    with pytest.raises(ProjectError):
        parse_fields([spec])


def test_add_import_merges_into_an_existing_import() -> None:
    source = '"""Doc."""\n\nfrom shared.errors import NotFoundError\n\n\nclass A(NotFoundError): ...\n'

    merged = add_import(source, "shared.errors", ["ConflictError"])

    assert "from shared.errors import ConflictError, NotFoundError\n" in merged
    assert merged.count("import") == 1
    assert add_import(merged, "shared.errors", ["NotFoundError"]) == merged


def test_add_import_after_a_docstring() -> None:
    assert add_import('"""Doc."""\n', "shared.errors", ["NotFoundError"]) == (
        '"""Doc."""\n\nfrom shared.errors import NotFoundError\n'
    )


def test_add_resource_writes_every_layer_and_registers_the_error(project: Path) -> None:
    fastkiln("add", "resource", "billing", "InvoiceLine", "sku:str", "qty:int", "note:text:optional")

    module = project / "modules/billing"
    for file in (
        "models/invoice_line.py",
        "repositories/invoice_lines.py",
        "schemas/invoice_lines.py",
        "services/invoice_lines/create.py",
        "api/deps/invoice_lines.py",
        "api/v1/external/invoice_lines.py",
        "api/v1/schemas/invoice_lines.py",
        "tests/api/test_invoice_lines.py",
    ):
        assert (module / file).is_file(), file
    assert 'APIRouter(prefix="/invoice-lines")' in (module / "api/v1/external/invoice_lines.py").read_text()
    assert 'code = "billing_invoice_line_not_found"' in (module / "errors.py").read_text()
    migration = next((module / "migrations/versions").glob("*_create_invoice_lines.py")).read_text()
    assert 'sa.Column("qty", sa.Integer(), nullable=False),' in migration
    assert 'schema="billing"' in migration
    leftovers = [p for p in module.rglob("*.py") if "{{" in p.read_text() or "{%" in p.read_text()]
    assert leftovers == []


def test_resources_in_one_module_chain_their_migrations(project: Path) -> None:
    fastkiln("add", "resource", "billing", "invoice")
    fastkiln("add", "resource", "billing", "payment")

    versions = project / "modules/billing/migrations/versions"
    first = next(versions.glob("*_create_invoices.py")).read_text()
    second = next(versions.glob("*_create_payments.py")).read_text()
    revision = first.split('revision: str = "')[1].split('"')[0]
    assert f'down_revision: str | None = "{revision}"' in second
    assert (project / "modules/billing/errors.py").read_text().count("from shared.errors import") == 1


def test_add_resource_refuses_a_duplicate_and_an_unknown_module(project: Path) -> None:
    fastkiln("add", "resource", "billing", "invoice")

    again = runner.invoke(app, ["add", "resource", "billing", "invoice"])
    elsewhere = runner.invoke(app, ["add", "resource", "sales", "invoice"])

    assert again.exit_code == 1
    assert "already exists" in again.output
    assert elsewhere.exit_code == 1
    assert "no module 'sales'" in elsewhere.output
    assert len(list((project / "modules/billing/migrations/versions").glob("*.py"))) == 1


def test_add_view_reads_the_model_and_versions_the_view(project: Path) -> None:
    fastkiln("add", "resource", "billing", "invoice", "number:str", "amount:decimal", "memo:text:optional")
    module = project / "modules/billing"
    assert model_columns(module / "models/invoice.py") == (
        "invoices",
        {
            "id": "Uuid",
            "created_at": "DateTime(timezone=True)",
            "updated_at": "DateTime(timezone=True)",
            "number": "String(255)",
            "amount": "Numeric(12, 2)",
            "memo": "Text",
        },
    )

    fastkiln("add", "view", "billing", "invoice", "--columns", "id,number")
    fastkiln("add", "view", "billing", "invoice", "--columns", "id,amount,created_at")

    views = (module / "views.py").read_text()
    assert 'api_metadata = MetaData(schema="billing_api")' in views
    assert "invoices_v1 = Table(" in views
    assert "invoices_v2 = Table(" in views
    assert "from sqlalchemy import Column, DateTime, MetaData, Numeric, String, Table, Uuid\n" in views
    migration = next((module / "migrations/versions").glob("*_publish_invoices_v1.py")).read_text()
    assert "CREATE VIEW billing_api.invoices_v1 AS" in migration
    assert "SELECT id, number" in migration
    assert "FROM billing.invoices" in migration


def test_add_view_refuses_unknown_columns(project: Path) -> None:
    fastkiln("add", "resource", "billing", "invoice")

    result = runner.invoke(app, ["add", "view", "billing", "invoice", "--columns", "id,total"])

    assert result.exit_code == 1
    assert "no column total" in result.output
    assert not (project / "modules/billing/views.py").exists()


def test_add_service_and_task(project: Path) -> None:
    fastkiln("add", "service", "billing", "MarkInvoicePaid", "--feature", "invoices")
    fastkiln("add", "task", "billing", "send_reminders")

    service = (project / "modules/billing/services/invoices/mark_invoice_paid.py").read_text()
    task = (project / "modules/billing/tasks/send_reminders.py").read_text()
    assert "class MarkInvoicePaidService:" in service
    assert "async def send_reminders_task() -> None:" in task
    assert (project / "modules/billing/tasks/__init__.py").is_file()
    assert runner.invoke(app, ["add", "task", "billing", "send_reminders"]).exit_code == 1
