from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class UserContext:
    """The signed-in caller, as the rest of the code sees them whatever proved who they are."""

    id: str
    email: str | None = None
    roles: tuple[str, ...] = ()

    def has_any_role(self, *roles: str) -> bool:
        return bool(set(roles) & set(self.roles))
