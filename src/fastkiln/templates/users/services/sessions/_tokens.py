from modules.users.models.user import User
from modules.users.schemas.sessions import TokenPair
from shared.auth.tokens import issue_token


def issue_token_pair(user: User) -> TokenPair:
    subject = str(user.id)
    return TokenPair(
        access_token=issue_token(subject=subject, kind="access", email=user.email, roles=user.roles),
        refresh_token=issue_token(subject=subject, kind="refresh"),
    )
