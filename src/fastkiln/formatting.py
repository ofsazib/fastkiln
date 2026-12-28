"""Format what a generator wrote, so a long name can't leave a line the project's own lint refuses."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path


def format_python(paths: Iterable[Path]) -> None:
    """Sort the imports of these files and format them, with the settings of the project they are in.

    ruff finds the project's configuration from where each file is. A failure here is not worth
    stopping for: the files are valid either way, and the project's `make format` does the same.
    """
    files = [str(path) for path in paths if path.suffix == ".py" and path.is_file()]
    if not files:
        return
    for arguments in (["check", "--select", "I", "--fix"], ["format"]):
        # --no-cache: leave no .ruff_cache behind in a project that hasn't asked for one yet.
        command = [sys.executable, "-m", "ruff", *arguments, "--quiet", "--no-cache", *files]
        subprocess.run(command, capture_output=True, check=False)
