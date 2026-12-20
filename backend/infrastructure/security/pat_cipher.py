"""Cifrado del PAT de las cuentas con Fernet (ENCRYPTION_KEY)."""

from __future__ import annotations

from infrastructure.security import crypto


class FernetPatCipher:
    def seal(self, pat: str) -> str:
        return crypto.encrypt(pat)

    def unseal(self, sealed: str) -> str:
        return crypto.decrypt(sealed)
