"""`fastkiln new` without --yes, answered key by key in a real terminal session.

Every other test passes flags. This is the path a new user takes first.
"""

import re
import shutil
import sys
from pathlib import Path

import pytest

from fastkiln.project import find_project

pexpect = pytest.importorskip("pexpect")
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="needs a pseudo-terminal")

DOWN, ENTER = "\x1b[B", "\r"
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[=>]|\r")


class Session:
    def __init__(self, path: Path) -> None:
        command = shutil.which("fastkiln")
        assert command, "the fastkiln command is not installed in this environment"
        self.child = pexpect.spawn(
            command, ["new", str(path)], encoding="utf-8", timeout=30, dimensions=(40, 160)
        )
        self.screen = ""

    def answer(self, question: str, *keys: str) -> None:
        """Wait for a question, then press these keys."""
        self.child.expect(re.escape(question))
        self.screen += ANSI.sub("", self.child.before + self.child.after)
        for key in keys:
            self.child.send(key)

    def finish(self) -> str:
        self.child.expect(pexpect.EOF)
        self.screen += ANSI.sub("", self.child.before)
        self.child.close()
        assert self.child.exitstatus == 0, self.screen[-2000:]
        return self.screen


def test_every_question_is_asked_and_the_answers_are_recorded(tmp_path: Path) -> None:
    session = Session(tmp_path / "shop")
    session.answer("Human-readable project name", ENTER)
    session.answer("One-line description", ENTER)
    session.answer("Minimum Python version", ENTER)
    session.answer("What are you building?", ENTER)  # the monolith
    session.answer("Where do a module's tables live?", DOWN, ENTER)  # one shared schema
    session.answer("How are migrations kept?", DOWN, ENTER)  # one project-wide history
    session.answer("How are requests authenticated?", DOWN, ENTER)  # built-in JWT
    session.answer("Background jobs?", DOWN, ENTER)  # TaskIQ
    session.answer("Structured logs", "y")
    session.answer("A pipeline that runs the checks?", DOWN, ENTER)  # GitHub Actions
    screen = session.finish()

    assert "Created" in screen
    config = find_project(tmp_path / "shop").config
    assert config == {
        "version": config["version"],
        "architecture": "monolith",
        "schema_strategy": "shared",
        "migration_strategy": "project",
        "auth": "jwt",
        "jobs": "taskiq",
        "observability": True,
        "ci": "github",
    }
    assert find_project(tmp_path / "shop").modules() == ["users"]
    assert (tmp_path / "shop/.github/workflows/ci.yml").is_file()


def test_a_service_is_not_asked_about_layouts_and_cannot_pick_built_in_jwt(tmp_path: Path) -> None:
    session = Session(tmp_path / "orders")
    session.answer("Human-readable project name", ENTER)
    session.answer("One-line description", ENTER)
    session.answer("Minimum Python version", ENTER)
    session.answer("What are you building?", DOWN, ENTER)  # the microservice
    # One step down from "No auth code" is built-in JWT, which is greyed out: the step lands on gateway.
    session.answer("How are requests authenticated?", DOWN, ENTER)
    session.answer("Background jobs?", ENTER)
    session.answer("Structured logs", "n")
    session.answer("A pipeline that runs the checks?", ENTER)
    screen = session.finish()

    assert "monolith only: it adds a users module" in screen
    assert "Where do a module's tables live?" not in screen
    assert "How are migrations kept?" not in screen
    config = find_project(tmp_path / "orders").config
    assert (config["architecture"], config["auth"]) == ("service", "gateway")
    assert (tmp_path / "orders/app/api/v1/internal").is_dir()
