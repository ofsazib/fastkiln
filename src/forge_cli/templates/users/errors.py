"""This module's errors: subclasses of the `shared.errors` classes, each with a stable, unique code."""

from shared.errors import ConflictError, NotFoundError, UnauthorizedError


class UserNotFoundError(NotFoundError):
    code = "users_user_not_found"
    message = "User not found"


class EmailTakenError(ConflictError):
    code = "users_email_taken"
    message = "An account with this email already exists"


class InvalidCredentialsError(UnauthorizedError):
    """One error for an unknown email, a wrong password and a disabled account, so none can be told apart."""

    code = "users_invalid_credentials"
    message = "Invalid email or password"
