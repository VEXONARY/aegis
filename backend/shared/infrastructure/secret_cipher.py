"""Cifrado de secretos en reposo (PAT y cadenas de conexión) con Fernet.

Usa la misma clave (ENCRYPTION_KEY) y el mismo formato que `crypto.encrypt`,
así que los valores guardados antes siguen descifrándose.
"""

from __future__ import annotations

from shared.infrastructure import crypto


class FernetSecretCipher:
    def seal(self, plaintext: str) -> str:
        return crypto.encrypt(plaintext)

    def unseal(self, sealed: str) -> str:
        return crypto.decrypt(sealed)
