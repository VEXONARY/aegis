"""Puertos del correo transaccional."""

from __future__ import annotations

from typing import Protocol

EMAIL_UNAVAILABLE = "Ahora no podemos enviar correos. Inténtalo de nuevo en unos minutos."


class EmailSender(Protocol):
    def is_configured(self) -> bool: ...

    def send(self, to_email: str, to_name: str, subject: str, html: str, text: str) -> None:
        """Lanza Unavailable(EMAIL_UNAVAILABLE) si no se puede entregar."""
        ...


class EmailTemplates(Protocol):
    """Cada plantilla devuelve (asunto, html, texto)."""

    def verification_code(self, username: str, code: str, minutes: int) -> tuple[str, str, str]: ...

    def account_exists(self) -> tuple[str, str, str]: ...

    def password_reset_code(self, username: str, code: str, minutes: int) -> tuple[str, str, str]: ...

    def password_changed(self, username: str) -> tuple[str, str, str]: ...
