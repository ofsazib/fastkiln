"""The single-file generators: `fastkiln add service`, `fastkiln add task`, `fastkiln add view`."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from fastkiln.editing import add_import
from fastkiln.migrations import plan_revision
from fastkiln.naming import camel, snake
from fastkiln.project import Project, ProjectError
from fastkiln.render import render_file, write_files

# What a column's Python annotation means when `mapped_column()` names no type.
_ANNOTATED = {
    "str": "String",
    "int": "Integer",
    "float": "Float",
    "bool": "Boolean",
    "UUID": "Uuid",
    "datetime": "DateTime(timezone=True)",
    "date": "Date",
    "Decimal": "Numeric",
}
_MIXIN_COLUMNS = {
    "UUIDPrimaryKeyMixin": {"id": "Uuid"},
    "TimestampMixin": {"created_at": "DateTime(timezone=True)", "updated_at": "DateTime(timezone=True)"},
}


def _new_file(project: Project, path: Path, content: str) -> Path:
    if path.exists():
        raise ProjectError(f"{path.relative_to(project.root)} already exists.")
    path.parent.mkdir(parents=True, exist_ok=True)
    init = path.parent / "__init__.py"
    if not init.exists():
        init.write_text("")
    path.write_text(content)
    return path


def add_service(project: Project, module: str, name: str, *, feature: str | None = None) -> Path:
    """`services/[<feature>/]<name>.py` with one `<Name>Service` class."""
    file = snake(name, "service").removesuffix("_service")
    folder = project.module_dir(module) / "services"
    if feature:
        folder /= snake(feature, "feature")
    return _new_file(
        project,
        folder / f"{file}.py",
        render_file("pieces/service.py.jinja", {"cls": f"{camel(file)}Service"}),
    )


def add_task(project: Project, module: str, name: str) -> Path:
    """`tasks/<name>.py` with one `<name>_task` function."""
    file = snake(name, "task").removesuffix("_task")
    path = project.module_dir(module) / "tasks" / f"{file}.py"
    return _new_file(
        project,
        path,
        render_file("pieces/task.py.jinja", {"function": f"{file}_task", "taskiq": project.has_taskiq}),
    )


def model_columns(model_file: Path) -> tuple[str, dict[str, str]]:
    """A model's table name and its columns as SQLAlchemy type expressions, read from its source."""
    for node in ast.parse(model_file.read_text()).body:
        if not isinstance(node, ast.ClassDef):
            continue
        table: str | None = None
        columns: dict[str, str] = {}
        for base in node.bases:
            columns.update(_MIXIN_COLUMNS.get(ast.unparse(base), {}))
        for item in node.body:
            if isinstance(item, ast.Assign) and ast.unparse(item.targets[0]) == "__tablename__":
                table = ast.literal_eval(item.value)
            elif (
                isinstance(item, ast.AnnAssign)
                and isinstance(item.target, ast.Name)
                and (type_ := _column_type(item))
            ):
                columns[item.target.id] = type_
        if table:
            return table, columns
    raise ProjectError(f"{model_file} has no model class with a __tablename__.")


def _column_type(item: ast.AnnAssign) -> str | None:
    annotation = ast.unparse(item.annotation)
    if not annotation.startswith("Mapped["):
        return None
    call = item.value
    if isinstance(call, ast.Call) and call.args:  # mapped_column(String(255)) names the type
        return ast.unparse(call.args[0])
    python_type = re.split(r"[\s|\]]", annotation.removeprefix("Mapped["), maxsplit=1)[0]
    return _ANNOTATED.get(python_type)


def add_view(project: Project, module: str, resource: str, columns: list[str]) -> list[Path]:
    """Publish a read-only view of one table for other modules to join, and describe it in `views.py`."""
    module_dir = project.module_dir(module)
    name = snake(resource, "resource")
    model_file = module_dir / "models" / f"{name}.py"
    if not model_file.is_file():
        raise ProjectError(
            f"{model_file.relative_to(project.root)} doesn't exist: the view needs that model."
        )
    table, known = model_columns(model_file)
    if not columns:
        raise ProjectError(f"Name the columns to publish with --columns. {name} has: {', '.join(known)}.")
    unknown = [column for column in columns if column not in known]
    if unknown:
        raise ProjectError(
            f"{name} has no column {', '.join(unknown)} that fastkiln can read. It has: {', '.join(known)}."
        )

    views_file = module_dir / "views.py"
    per_schema = project.schema_per_module
    source = (
        views_file.read_text()
        if views_file.exists()
        else render_file("pieces/views.py.jinja", {"schema": f"{module}_api" if per_schema else None})
    )
    # `<nouns>_v<n>`: a breaking change to a published view is a new version next to the old one.
    nouns = table.removeprefix(f"{module}_") if not per_schema else table
    versions = [int(n) for n in re.findall(rf"^{re.escape(nouns)}_v(\d+) = Table\(", source, re.M)]
    variable = f"{nouns}_v{max(versions, default=0) + 1}"
    view_name = variable if per_schema else f"{module}_api_{variable}"

    types = [known[column] for column in columns]
    lines = [
        f'    Column("{column}", {type_}{", primary_key=True" if column == "id" else ""}),'
        for column, type_ in zip(columns, types, strict=True)
    ]
    block = f'{variable} = Table(\n    "{view_name}",\n    api_metadata,\n' + "\n".join(lines) + "\n)\n"
    source = add_import(
        source, "sqlalchemy", ["Column", "MetaData", "Table", *(type_.split("(")[0] for type_ in types)]
    )
    source = source.rstrip("\n") + "\n\n" + block

    context: dict[str, object] = {
        "view": f"{module}_api.{view_name}" if per_schema else view_name,
        "view_schema": f"{module}_api" if per_schema else None,
        "columns": ", ".join(columns),
        "source": f"{module}.{table}" if per_schema else table,
    }
    migration, content, _ = plan_revision(
        project, module, f"publish_{view_name}", "migrations/create_view.py.jinja", context
    )
    return write_files({views_file: source.encode(), migration: content})
