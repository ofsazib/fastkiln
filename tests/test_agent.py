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
def agent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "helpdesk"
    fastkiln("new", str(path), "--type", "agent", "--yes")
    monkeypatch.chdir(path)
    return path


def test_an_agent_has_a_knowledge_base_an_assistant_and_chat_routes(agent: Path) -> None:
    project = find_project(agent)

    assert project.is_agent and project.single_package and not project.is_service
    assert project.modules() == ["app"]
    for file in (
        "app/agents/assistant.py",
        "app/models/chunk.py",
        "app/repositories/chunks.py",
        "app/services/documents/ingest.py",
        "app/services/chat/stream.py",
        "app/api/v1/external/chat.py",
        "app/tests/conftest.py",
        "shared/llm/embeddings.py",
        "shared/llm/errors.py",
        "shared/llm/startup.py",
        "app/tests/api/test_unconfigured_models.py",
    ):
        assert (agent / file).is_file(), file
    assert len(list((agent / "migrations/project/versions").glob("*_create_knowledge.py"))) == 1
    # Not a service: nothing for service-to-service calls.
    for absent in (
        "modules",
        "shared/clients",
        "shared/auth",
        "app/api/v1/internal",
        "tests/test_clients.py",
    ):
        assert not (agent / absent).exists(), absent
    assert "internal" not in (agent / "app/api/v1/__init__.py").read_text()


def test_an_agent_depends_on_pydantic_ai_and_pgvector_and_runs_on_a_pgvector_database(agent: Path) -> None:
    dependencies = (agent / "pyproject.toml").read_text().split("[dependency-groups]")[0]

    assert "pydantic-ai-slim[anthropic,openai]" in dependencies
    assert "pgvector" in dependencies
    assert "httpx" not in dependencies
    assert "image: pgvector/pgvector:pg17" in (agent / "docker-compose.yml").read_text()
    assert 'PostgresContainer("pgvector/pgvector:pg17"' in (agent / "conftest.py").read_text()
    config = (agent / "core/config.py").read_text()
    assert 'LLM_MODEL: str = "anthropic:claude-opus-5-6"' in config
    assert "An AI agent" in (agent / "README.md").read_text()
    assert "Experimental" in (agent / "README.md").read_text()


def test_creating_an_agent_says_it_is_experimental(tmp_path: Path) -> None:
    assert "experimental" in fastkiln("new", str(tmp_path / "helpdesk"), "--type", "agent", "--yes")
    assert "experimental" not in fastkiln("new", str(tmp_path / "orders"), "--type", "service", "--yes")


def test_the_other_types_have_no_agent_pieces(tmp_path: Path) -> None:
    fastkiln("new", str(tmp_path / "shop"), "--yes")
    fastkiln("new", str(tmp_path / "orders"), "--type", "service", "--yes")

    for project in ("shop", "orders"):
        root = tmp_path / project
        assert not (root / "shared/llm").exists()
        assert "pydantic-ai" not in (root / "pyproject.toml").read_text()
        assert "image: postgres:17-alpine" in (root / "docker-compose.yml").read_text()
    assert not (tmp_path / "orders/app/agents").exists()


def test_the_agents_layer_sits_between_services_and_repositories(agent: Path) -> None:
    contracts = (agent / ".importlinter").read_text()

    layers = contracts.split("layers =")[1].split("[importlinter")[0].split()
    assert layers.index("(services)") < layers.index("(agents)") < layers.index("(repositories)")
    assert "[importlinter:contract:clients]" not in contracts
    assert "No problems found." in fastkiln("doctor")
    assert "Already up to date" in fastkiln("update")


def test_generators_work_in_an_agent_project(agent: Path) -> None:
    fastkiln(
        "add", "resource", "feedback", "rating:int", "comment:text:optional", "--plural", "feedback_entries"
    )
    fastkiln("add", "service", "summarize_document", "--feature", "documents")
    fastkiln("add", "task", "reindex_documents")

    assert (agent / "app/models/feedback.py").is_file()
    assert (agent / "app/services/documents/summarize_document.py").is_file()
    assert (agent / "app/tasks/reindex_documents.py").is_file()
    errors = (agent / "app/errors.py").read_text()
    assert "class DocumentNotFoundError(NotFoundError):" in errors
    assert "class FeedbackNotFoundError(NotFoundError):" in errors
    assert "from shared.errors import AppError, NotFoundError\n" in errors
    # The new table's migration follows the knowledge base's.
    versions = agent / "migrations/project/versions"
    knowledge = next(versions.glob("*_create_knowledge.py")).read_text()
    feedback = next(versions.glob("*_create_feedback_entries.py")).read_text()
    revision = knowledge.split('revision: str = "')[1].split('"')[0]
    assert f'down_revision: str | None = "{revision}"' in feedback


def test_auth_guards_the_knowledge_base_and_the_chat(tmp_path: Path) -> None:
    path = tmp_path / "helpdesk"
    fastkiln("new", str(path), "--type", "agent", "--auth", "oidc", "--yes")

    for route in ("documents", "chat"):
        assert (
            "dependencies=[Depends(get_current_user)]"
            in (path / f"app/api/v1/external/{route}.py").read_text()
        )
    tests = (path / "app/tests/api/test_chat.py").read_text()
    assert "async def test_chat_needs_a_signed_in_user(client: AsyncClient)" in tests
    assert "authed_client: AsyncClient" in tests
    leftovers = [p for p in (path / "app").rglob("*.py") if "{{" in p.read_text() or "{%" in p.read_text()]
    assert leftovers == []


def test_what_an_agent_refuses(agent: Path, tmp_path: Path) -> None:
    assert "Only the monolith type has modules" in fastkiln("add", "module", "billing", code=1)
    refusal = fastkiln("add", "client", "billing", code=1)
    assert "for the service project type" in refusal
    assert "monolith" not in refusal
    assert "Use gateway or oidc" in fastkiln(
        "new", str(tmp_path / "a"), "--type", "agent", "--auth", "jwt", "-y", code=1
    )
    assert not (tmp_path / "a").exists()
