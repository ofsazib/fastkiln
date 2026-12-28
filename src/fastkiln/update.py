"""`fastkiln update`: bring a project's platform files up to the installed version of fastkiln.

A project keeps, in `.fastkiln/base/`, the files fastkiln generated for it. An update renders the
current templates with the project's recorded answers and merges three ways per file: what was
generated before (base), what the file is now (yours), and what fastkiln generates today (new).
Your changes and the template's both survive; where they touch the same lines, the file gets
conflict markers and is listed.

Only what `fastkiln new` writes is covered. Modules, and anything `fastkiln add` created, are yours.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from fastkiln import __version__
from fastkiln.project import Project

PROJECT_TEMPLATE = Path(__file__).parent / "templates" / "project"
BASE = Path(".fastkiln") / "base"
# Saved copies end in this, so no linter, type checker or editor takes them for the project's code.
BASE_SUFFIX = ".base"
ANSWERS = ".copier-answers.yml"
# Generated once and then the project's own: never merged, never snapshotted.
UNMANAGED = {"modules/__init__.py", ANSWERS, ".importlinter"}
_SKIP_DIRS = {".git", ".venv", ".fastkiln", "__pycache__"}


@dataclass
class UpdateResult:
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    merged: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)  # the template dropped or changed it; your version stays

    @property
    def changed(self) -> bool:
        return bool(self.added or self.updated or self.merged or self.conflicts or self.removed)


def render_project(answers: dict[str, object], destination: Path, *, ask: bool = False) -> None:
    """Render the project template with these answers.

    Every other question takes its default, or is put to the user when `ask` is set.
    """
    from copier import run_copy  # imported here: it is slow, and most commands don't need it

    run_copy(str(PROJECT_TEMPLATE), destination, data=answers, defaults=not ask, quiet=True)
    # Keep only the answers: where the template was installed on this machine is nobody else's business.
    recorded = destination / ANSWERS
    answered = {
        key: value for key, value in yaml.safe_load(recorded.read_text()).items() if not key.startswith("_")
    }
    recorded.write_text(
        "# Written by fastkiln. Do not edit by hand.\n" + yaml.safe_dump(answered, sort_keys=True)
    )


def managed_files(root: Path) -> dict[str, Path]:
    """The files fastkiln generated under `root`, by their path relative to it."""
    files: dict[str, Path] = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if (
            path.is_file()
            and not _SKIP_DIRS.intersection(relative.parts)
            and relative.as_posix() not in UNMANAGED
        ):
            files[relative.as_posix()] = path
    return files


def save_base(rendered: Path, project_root: Path) -> None:
    """Remember what fastkiln generated, as the common ancestor for the next update."""
    base = project_root / BASE
    if base.exists():
        shutil.rmtree(base)
    for relative, path in managed_files(rendered).items():
        target = base / (relative + BASE_SUFFIX)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    (project_root / ".fastkiln" / "README.md").write_text(
        "`base/` holds a copy of each file fastkiln generated for this project. `fastkiln update` merges\n"
        "against them, so your changes to those files survive an update. Commit this folder; don't edit it.\n"
    )


def recorded_answers(project: Project) -> dict[str, object]:
    answers = yaml.safe_load((project.root / ANSWERS).read_text()) or {}
    return {key: value for key, value in answers.items() if not key.startswith("_")} | {
        "fastkiln_version": __version__
    }


def _merge(yours: Path, base: Path, new: Path) -> tuple[bytes, bool]:
    """A three-way merge of one file. Returns the result and whether it has conflict markers."""
    done = subprocess.run(
        [
            "git",
            "merge-file",
            "-p",
            "-L",
            "yours",
            "-L",
            "generated before",
            "-L",
            "fastkiln now",
            yours,
            base,
            new,
        ],
        capture_output=True,
        check=False,
    )
    if done.returncode < 0 or done.returncode > 127:
        raise RuntimeError(f"git merge-file failed on {yours}: {done.stderr.decode().strip()}")
    return done.stdout, done.returncode > 0


def update_project(project: Project, *, dry_run: bool = False) -> UpdateResult:
    result = UpdateResult()
    base_root = project.root / BASE
    with tempfile.TemporaryDirectory() as temporary:
        rendered = Path(temporary) / "rendered"
        render_project(recorded_answers(project), rendered)
        new_files = managed_files(rendered)
        writes: dict[Path, bytes] = {}
        deletes: list[Path] = []

        for relative, new in new_files.items():
            yours, base = project.root / relative, base_root / (relative + BASE_SUFFIX)
            new_content = new.read_bytes()
            if not yours.exists():
                if base.exists() and base.read_bytes() == new_content:
                    continue  # you deleted it and the template didn't change: it stays deleted
                writes[yours] = new_content
                result.added.append(relative)
            elif yours.read_bytes() == new_content:
                continue
            elif not base.exists():
                # No common ancestor (a project from before `fastkiln update` existed): don't guess.
                writes[yours.with_name(yours.name + ".fastkiln-new")] = new_content
                result.conflicts.append(relative)
            elif base.read_bytes() == new_content:
                continue  # only you changed it
            elif base.read_bytes() == yours.read_bytes():
                writes[yours] = new_content
                result.updated.append(relative)
            else:
                merged, conflicted = _merge(yours, base, new)
                writes[yours] = merged
                (result.conflicts if conflicted else result.merged).append(relative)

        for saved, base in managed_files(base_root).items() if base_root.is_dir() else ():
            relative = saved.removesuffix(BASE_SUFFIX)
            yours = project.root / relative
            if relative in new_files or not yours.exists():
                continue
            if yours.read_bytes() == base.read_bytes():
                deletes.append(yours)
                result.removed.append(relative)
            else:
                result.kept.append(relative)

        if not dry_run:
            for path, content in writes.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            for path in deletes:
                path.unlink()
            save_base(rendered, project.root)
            shutil.copyfile(rendered / ANSWERS, project.root / ANSWERS)
    return result
