"""Business errors. The service layer raises them; this file turns them into HTTP responses."""

from collections.abc import Mapping

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError


class AppError(Exception):
    status_code = status.HTTP_400_BAD_REQUEST
    headers: Mapping[str, str] | None = None

    def __init__(self, message: str, **extra: object) -> None:
        """`extra` holds more JSON fields for the response, next to `detail`."""
        super().__init__(message)
        self.message = message
        self.extra = extra

    @property
    def content(self) -> dict[str, object]:
        return {"detail": self.message, **self.extra}


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND


class NotAuthenticatedError(AppError):
    status_code = status.HTTP_401_UNAUTHORIZED
    headers = {"WWW-Authenticate": "Bearer"}


class ForbiddenError(AppError):
    status_code = status.HTTP_403_FORBIDDEN


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT


class TooManyRequestsError(AppError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS

    def __init__(self, wait_seconds: int) -> None:
        minutes = max(1, -(-wait_seconds // 60))
        unit = "minute" if minutes == 1 else "minutes"
        super().__init__(f"Too many attempts. Please try again in {minutes} {unit}.")
        self.headers = {"Retry-After": str(wait_seconds)}


class InvalidInputError(AppError):
    """The input has the right shape but breaks a business rule."""

    status_code = 422


class InvalidFieldError(AppError):
    """Like InvalidInputError, for one field. The answer has the same form as for a value of the
    wrong shape, so the pages show it next to the field."""

    status_code = 422

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field

    @property
    def content(self) -> dict[str, object]:
        problem = {"type": "value_error", "loc": ["body", self.field], "msg": self.message}
        return {"detail": [problem]}


def _handle_app_error(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=exc.content,
        headers=exc.headers,
    )


async def _handle_invalid_request(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Like FastAPI's own answer, but without repeating the input: it may contain a password."""
    errors = [{k: v for k, v in error.items() if k != "input"} for error in exc.errors()]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": jsonable_encoder(errors)},
    )


async def _handle_data_error(_: Request, exc: DataError) -> JSONResponse:
    """PostgreSQL cannot store the invisible character number 0. Only programs send it."""
    if "NUL" not in str(exc.orig):
        raise exc  # A mistake of ours, which must stay visible.
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": "The text contains a character that cannot be saved"},
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _handle_invalid_request)
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(DataError, _handle_data_error)
