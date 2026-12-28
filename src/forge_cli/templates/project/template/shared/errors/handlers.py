"""Turn every error into the response envelope. An unexpected error never shows its text."""

import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from shared.errors.base import AppError
from shared.responses import ErrorBody, ResponseModel

logger = logging.getLogger(__name__)


def _response(status_code: int, message: str, code: str, details: object = None) -> JSONResponse:
    body = ResponseModel[None](success=False, message=message, error=ErrorBody(code=code, details=details))
    return JSONResponse(status_code=status_code, content=jsonable_encoder(body))


async def _app_error(_request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, AppError)  # noqa: S101
    return _response(error.status_code, error.message, error.code, error.details)


async def _validation_error(_request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, RequestValidationError)  # noqa: S101
    details = [{"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in error.errors()]
    return _response(422, "Validation failed", "validation_error", details)


async def _http_error(_request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, StarletteHTTPException)  # noqa: S101
    return _response(error.status_code, str(error.detail), f"http_{error.status_code}")


async def _unexpected_error(_request: Request, error: Exception) -> JSONResponse:
    logger.exception("Unhandled error", exc_info=error)
    return _response(500, AppError.message, AppError.code)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected_error)
