"""Say at startup that a model isn't usable, instead of leaving it to the first request."""

import logging

from pydantic_ai import Embedder
from pydantic_ai.exceptions import UserError
from pydantic_ai.models import infer_model

from core.config import Settings

logger = logging.getLogger(__name__)


def warn_about_unusable_models(settings: Settings) -> list[str]:
    """Log a warning for each model setting that can't be used, and return those settings' names.

    Nothing is sent to a provider: this only builds the clients, which is where a missing API key
    or an unknown model name shows. The app still starts, so the routes that need no model work.
    """
    unusable: list[str] = []
    checks = {
        "LLM_MODEL": lambda: infer_model(settings.LLM_MODEL),
        "EMBEDDING_MODEL": lambda: Embedder(settings.EMBEDDING_MODEL, defer_model_check=False),
    }
    for setting, build in checks.items():
        try:
            build()
        except (UserError, ValueError) as error:
            logger.warning("%s is not usable, so requests that need it will answer 503: %s", setting, error)
            unusable.append(setting)
    return unusable
