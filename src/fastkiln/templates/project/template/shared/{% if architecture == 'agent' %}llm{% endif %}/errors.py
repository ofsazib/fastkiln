"""What goes wrong with a model before it is ever called."""

import logging
from typing import Self

from shared.errors import AppError

logger = logging.getLogger(__name__)


class ModelNotConfiguredError(AppError):
    """A model can't be used as configured: most often its provider's API key is missing.

    The caller is told which setting to look at. The provider's own explanation, which names
    the environment variable to set, goes to the log.
    """

    status_code = 503
    code = "model_not_configured"
    message = "A model this service needs is not configured"

    @classmethod
    def for_setting(cls, setting: str, cause: Exception) -> Self:
        logger.error("%s is not usable: %s", setting, cause)
        return cls(details={"setting": setting})
