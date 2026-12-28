"""A resource's fields, as typed on the command line: `number:str amount:decimal memo:text:optional`."""

from __future__ import annotations

import json
import keyword
from dataclasses import dataclass

from forge_cli.project import ProjectError

RESERVED = {"id", "created_at", "updated_at", "metadata", "registry", "date", "datetime"}
STRING_LENGTH = 255


@dataclass(frozen=True)
class Kind:
    python: str  # the annotation
    column: str  # what goes inside mapped_column(...)
    sqlalchemy: str | None  # the name to import from sqlalchemy for `column`
    migration: str  # the type in a migration
    stdlib: tuple[str, str] | None  # (module, name) to import for `python`
    samples: tuple[object, object]  # two JSON values for the generated tests
    long: bool = False  # left out of list rows


KINDS = {
    "str": Kind("str", f"String({STRING_LENGTH})", "String", f"sa.String(length={STRING_LENGTH})", None, ("First", "Second")),
    "text": Kind("str", "Text", "Text", "sa.Text()", None, ("Some text", "Other text"), long=True),
    "int": Kind("int", "", None, "sa.Integer()", None, (1, 2)),
    "float": Kind("float", "", None, "sa.Float()", None, (1.5, 2.5)),
    "bool": Kind("bool", "", None, "sa.Boolean()", None, (True, False)),
    "decimal": Kind(
        "Decimal", "Numeric(12, 2)", "Numeric", "sa.Numeric(precision=12, scale=2)", ("decimal", "Decimal"), ("10.50", "20.25")
    ),
    "datetime": Kind(
        "datetime", "DateTime(timezone=True)", "DateTime", "sa.DateTime(timezone=True)", ("datetime", "datetime"),
        ("2026-01-02T03:04:05Z", "2027-02-03T04:05:06Z"),
    ),
    "date": Kind("date", "", None, "sa.Date()", ("datetime", "date"), ("2026-01-02", "2027-02-03")),
    "uuid": Kind(
        "UUID", "", None, "sa.Uuid()", ("uuid", "UUID"),
        ("0b0e7a52-7d5c-4d1e-9a51-2f6a1f0c9d11", "7c9e6679-7425-40de-944b-e07fc1f90ae7"),
    ),
}  # fmt: skip


def _literal(value: object) -> str:
    """A JSON value as Python source, formatted the way ruff would."""
    return json.dumps(value) if isinstance(value, str) else repr(value)


@dataclass(frozen=True)
class Field:
    name: str
    kind_name: str
    optional: bool

    @property
    def kind(self) -> Kind:
        return KINDS[self.kind_name]

    @property
    def _type(self) -> str:
        return f"{self.kind.python} | None" if self.optional else self.kind.python

    @property
    def model_line(self) -> str:
        return f"{self.name}: Mapped[{self._type}] = mapped_column({self.kind.column})"

    @property
    def create_line(self) -> str:
        if self.kind_name == "str":
            limits = f"max_length={STRING_LENGTH}"
            default = "default=None, " if self.optional else "min_length=1, "
            return f"{self.name}: {self._type} = Field({default}{limits})"
        return f"{self.name}: {self._type}{' = None' if self.optional else ''}"

    @property
    def update_line(self) -> str:
        if self.kind_name == "str":
            limits = "" if self.optional else "min_length=1, "
            return f"{self.name}: str | None = Field(default=None, {limits}max_length={STRING_LENGTH})"
        return f"{self.name}: {self.kind.python} | None = None"

    @property
    def read_line(self) -> str:
        return f"{self.name}: {self._type}"

    @property
    def migration_line(self) -> str:
        return f'sa.Column("{self.name}", {self.kind.migration}, nullable={self.optional}),'

    @property
    def sample(self) -> str:
        return _literal(self.kind.samples[0])

    @property
    def other_sample(self) -> str:
        return _literal(self.kind.samples[1])


def parse_fields(specs: list[str]) -> list[Field]:
    fields: list[Field] = []
    for spec in specs:
        name, _, rest = spec.partition(":")
        kind, _, flag = rest.partition(":")
        if not name.isidentifier() or name != name.lower() or keyword.iskeyword(name) or name.startswith("_"):
            raise ProjectError(f"'{name}' is not a valid field name: use snake_case.")
        if name in RESERVED:
            raise ProjectError(f"'{name}' is reserved and can't be a field name.")
        if name in {field.name for field in fields}:
            raise ProjectError(f"Field '{name}' is given twice.")
        if kind not in KINDS:
            raise ProjectError(
                f"Field '{spec}': the type must be one of {', '.join(KINDS)} (written name:type)."
            )
        if flag not in {"", "optional"}:
            raise ProjectError(f"Field '{spec}': the only flag is ':optional'.")
        fields.append(Field(name, kind, optional=flag == "optional"))
    return fields
