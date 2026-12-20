"""Puertos transversales: los usa más de un módulo o los implementa `shared/`."""

from __future__ import annotations

from typing import Protocol

EMAIL_UNAVAILABLE = "Ahora no podemos enviar correos. Inténtalo de nuevo en unos minutos."


class EmailSender(Protocol):
    def is_configured(self) -> bool: ...

    def send(self, to_email: str, to_name: str, subject: str, html: str, text: str) -> None:
        """Lanza Unavailable(EMAIL_UNAVAILABLE) si no se puede entregar."""
        ...


class SecretCipher(Protocol):
    """Cifra y descifra secretos en reposo: PAT y cadenas de conexión.

    Lo usan los módulos accounts (PAT) y projects (conexión de cada proyecto).
    """

    def seal(self, plaintext: str) -> str: ...

    def unseal(self, sealed: str) -> str:
        """Lanza ValueError si el valor no se puede descifrar con la clave actual."""
        ...
