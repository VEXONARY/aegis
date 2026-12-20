"""Traduce los errores de dominio a respuestas HTTP."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from domain.shared.errors import (
    BadGateway,
    Conflict,
    DomainError,
    Forbidden,
    InvalidInput,
    NotFound,
    RateLimited,
    Unauthorized,
    Unavailable,
)

STATUS_BY_ERROR: dict[type[DomainError], int] = {
    InvalidInput: 400,
    Unauthorized: 401,
    Forbidden: 403,
    NotFound: 404,
    Conflict: 409,
    RateLimited: 429,
    BadGateway: 502,
    Unavailable: 503,
}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain_error_handler(request, exc: DomainError):
        # Una subclase propia sin entrada en la tabla hereda el estado de su
        # ancestro más cercano; la base pelada cuenta como petición inválida.
        status = next(
            (STATUS_BY_ERROR[clase] for clase in type(exc).__mro__ if clase in STATUS_BY_ERROR),
            400,
        )
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after is not None else None
        return JSONResponse(
            {"detail": exc.message, **exc.extra},
            status_code=status,
            headers=headers,
        )
