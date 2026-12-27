"""Puertos transversales: los usa más de un módulo o los implementa `shared/`."""

from __future__ import annotations

from typing import Protocol

class SecretCipher(Protocol):
    """Cifra y descifra secretos en reposo: PAT y cadenas de conexión.

    Lo usan los módulos accounts (PAT) y projects (conexión de cada proyecto).
    """

    def seal(self, plaintext: str) -> str: ...

    def unseal(self, sealed: str) -> str:
        """Lanza ValueError si el valor no se puede descifrar con la clave actual."""
        ...
