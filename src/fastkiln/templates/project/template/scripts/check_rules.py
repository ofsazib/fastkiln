"""Rules a linter can't express, checked by text search. Run by `make check`."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = {"__pycache__", "scripts"}
# Where the business code lives: modules/ in a monolith, app/ in a service.
CODE = {"modules", "app"}

# (rule, pattern, applies to this path?)
RULES = [
    (
        "only db/session.py commits (services and repositories flush)",
        re.compile(r"\.commit\("),
        lambda p: p.parts[0] in {"core", "shared", *CODE} and "tests" not in p.parts,
    ),
    (
        "only db/ creates an engine",
        re.compile(r"create_async_engine\("),
        lambda p: p.parts[0] != "db",
    ),
    (
        "routes have no try: services raise AppError and the handlers answer",
        re.compile(r"^\s*try:", re.M),
        lambda p: p.parts[0] in CODE and "api" in p.parts and "tests" not in p.parts,
    ),
    (
        "business code raises AppError subclasses, not HTTPException",
        re.compile(r"\bHTTPException\b"),
        lambda p: p.parts[0] in CODE and "tests" not in p.parts,
    ),
    (
        "no blocking calls in async code",
        re.compile(r"\btime\.sleep\(|^\s*import requests\b|^\s*from requests\b", re.M),
        lambda p: p.parts[0] in {"core", "db", "shared", *CODE},
    ),
]


def main() -> int:
    failures = 0
    for path in sorted(ROOT.rglob("*.py")):
        relative = path.relative_to(ROOT)
        # Hidden folders hold other people's code: the virtual environment, caches, a CI runner's files.
        if SKIP.intersection(relative.parts) or any(part.startswith(".") for part in relative.parts):
            continue
        source = path.read_text()
        for rule, pattern, applies in RULES:
            if not applies(relative):
                continue
            for match in pattern.finditer(source):
                line = source.count("\n", 0, match.start()) + 1
                print(f"{relative}:{line}: {rule}")
                failures += 1
    if failures:
        print(f"\ncheck_rules: {failures} finding(s)")
        return 1
    print("check_rules: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
