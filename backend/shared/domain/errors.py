"""Errores de dominio: la capa HTTP los traduce a respuestas, sin que el
dominio conozca códigos de estado ni cabeceras."""

from __future__ import annotations


class DomainError(Exception):
    """Base de los errores esperados. `extra` son claves adicionales del cuerpo
    de respuesta y `retry_after` los segundos de espera sugeridos."""

    def __init__(
        self,
        message: str,
        *,
        extra: dict | None = None,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.extra = extra if extra is not None else {}
        self.retry_after = retry_after


class InvalidInput(DomainError):
    """Datos de entrada no válidos."""


class Unauthorized(DomainError):
    """Credenciales ausentes o incorrectas."""


class Forbidden(DomainError):
    """Autenticado, pero sin permiso."""


class NotFound(DomainError):
    """El recurso no existe o no pertenece al usuario."""


class Conflict(DomainError):
    """El estado actual impide la operación."""


class RateLimited(DomainError):
    """Demasiadas peticiones."""


class BadGateway(DomainError):
    """Un servicio externo del que dependemos falló."""


class Unavailable(DomainError):
    """Servicio no disponible."""
