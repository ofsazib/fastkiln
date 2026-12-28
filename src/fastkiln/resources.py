"""`fastkiln add resource`: a model, its migration, repository, schemas, services, routes and tests."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fastkiln.editing import LINE_LENGTH, add_import, append_block, format_import
from fastkiln.fields import Field, parse_fields
from fastkiln.migrations import plan_revision
from fastkiln.naming import camel, kebab, plural, snake
from fastkiln.project import Project, ProjectError
from fastkiln.render import TEMPLATES, planned_tree, write_files


@dataclass(frozen=True)
class Resource:
    module: str
    name: str  # invoice_line
    plural: str  # invoice_lines
    fields: list[Field]

    @property
    def cls(self) -> str:
        return camel(self.name)


def _stdlib_imports(fields: list[Field], always: dict[str, set[str]]) -> list[str]:
    """`from x import a, b` lines for the types the fields use, sorted the way isort sorts them."""
    wanted = {module: set(names) for module, names in always.items()}
    for field in fields:
        if field.kind.stdlib:
            module, name = field.kind.stdlib
            wanted.setdefault(module, set()).add(name)
    return [format_import(module, names) for module, names in sorted(wanted.items())]


def _decorator(required: list[str]) -> str:
    """`@field_validator(...)` over the required fields, wrapped the way ruff wraps it when long."""
    names = [f'"{name}"' for name in required]
    line = f"    @field_validator({', '.join(names)})"
    if len(line) <= LINE_LENGTH:
        return line
    return "    @field_validator(\n" + "".join(f"        {name},\n" for name in names) + "    )"


def _context(project: Project, resource: Resource) -> dict[str, object]:
    fields = resource.fields
    required = [field.name for field in fields if not field.optional]
    sqlalchemy = sorted({field.kind.sqlalchemy for field in fields if field.kind.sqlalchemy})
    pydantic = ["BaseModel", "ConfigDict"]
    if any(field.kind_name == "str" for field in fields):
        pydantic.append("Field")
    if required:
        pydantic.append("field_validator")

    model_imports = _stdlib_imports(fields, {})
    if model_imports:
        model_imports.append("")
    if sqlalchemy:
        model_imports.append(format_import("sqlalchemy", sqlalchemy))
    base_types = {"datetime": {"datetime"}, "uuid": {"UUID"}}
    pkg = project.package(resource.module)
    return {
        "pkg": pkg,
        "api_base": project.api_base(resource.module),
        # Error codes are unique across the app: a module's name keeps two modules' codes apart.
        "code_prefix": "" if project.single_package else f"{resource.module}_",
        "r": resource.name,
        "rs": resource.plural,
        "R": resource.cls,
        "Rs": camel(resource.plural),
        "route": kebab(resource.plural),
        "label": resource.name.replace("_", " ").capitalize(),
        "table": project.table_name(resource.module, resource.plural),
        "schema": resource.module if project.schema_per_module and not project.single_package else None,
        "fields": fields,
        "auth": project.has_auth,
        # Signed-in tests use the fixture that skips the real auth check.
        "client": "authed_client" if project.has_auth else "client",
        "summary_fields": [field for field in fields if not field.kind.long],
        "detail_fields": [field for field in fields if field.kind.long],
        "validator": _decorator(required),
        "required_first": required[0] if required else None,
        "model_imports": model_imports,
        # `app` sorts before `db`, `modules` after it.
        "first_party_imports": sorted(
            ["from db.base import TimestampMixin, UUIDPrimaryKeyMixin", f"from {pkg}.models.base import Base"]
        ),
        "schema_imports": [*_stdlib_imports(fields, base_types), "", format_import("pydantic", pydantic)],
        "read_imports": [
            *_stdlib_imports(fields, base_types),
            "",
            "from pydantic import BaseModel, ConfigDict",
        ],
    }


def add_resource(
    project: Project, module: str, name: str, field_specs: list[str], *, plural_name: str | None = None
) -> list[Path]:
    module_dir = project.module_dir(module)
    resource = Resource(
        module=module,
        name=snake(name, "resource"),
        plural=snake(plural_name, "plural") if plural_name else plural(snake(name, "resource")),
        fields=parse_fields(field_specs or ["name:str"]),
    )
    if resource.plural == resource.name:
        raise ProjectError(f"The plural of '{resource.name}' must differ from it: pass --plural.")
    context = _context(project, resource)

    # Plan everything first, so a refusal leaves the project untouched.
    files = planned_tree(TEMPLATES / "resource", module_dir, context)
    existing = [path for path in files if path.exists() and path.name != "__init__.py"]
    if existing:
        raise ProjectError(
            f"{existing[0].relative_to(project.root)} already exists: is '{resource.name}' there already?"
        )
    migration, content, _ = plan_revision(
        project, module, f"create_{context['table']}", "migrations/create_table.py.jinja", context
    )
    files[migration] = content

    errors = module_dir / "errors.py"
    source = add_import(errors.read_text(), "shared.errors", ["NotFoundError"])
    files[errors] = append_block(
        source,
        f"class {resource.cls}NotFoundError(NotFoundError):\n"
        f'    code = "{context["code_prefix"]}{resource.name}_not_found"\n'
        f'    message = "{context["label"]} not found"\n',
    ).encode()
    return write_files(files)
