"""Who is calling. Routes ask for `CurrentUser`; a router guards itself with `Depends(get_current_user)`."""

from shared.auth.context import UserContext
from shared.auth.guards import CurrentUser, get_current_user, require_roles

__all__ = ["CurrentUser", "UserContext", "get_current_user", "require_roles"]
