"""Import every file of a package, so adding a file is all it takes to register what it defines."""

from collections.abc import Iterable
from importlib import import_module
from pkgutil import iter_modules
from types import ModuleType


def import_submodules(package: str, path: Iterable[str]) -> list[ModuleType]:
    """Import the direct submodules of a package, in name order. Call it as `(__name__, __path__)`."""
    names = sorted(info.name for info in iter_modules(path))
    return [import_module(f"{package}.{name}") for name in names]
