"""The response envelope every route answers with."""

from typing import Any, Self

from pydantic import BaseModel


class ErrorBody(BaseModel):
    code: str
    details: Any = None


class ResponseModel[T](BaseModel):
    success: bool = True
    message: str = "OK"
    data: T | None = None
    error: ErrorBody | None = None

    @classmethod
    def ok(cls, data: T, message: str = "OK") -> Self:
        return cls(success=True, message=message, data=data)
