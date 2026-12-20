"""TOTP (segundo factor) con pyotp y cifrado de sus secretos con Fernet."""

from __future__ import annotations

import logging

import pyotp

from infrastructure.security import crypto

TOTP_ISSUER = "Backups Supabase"

# Los secretos TOTP se guardan cifrados con ENCRYPTION_KEY (Fernet): quien lea
# la base no puede generar los códigos de 2FA. Los tokens Fernet empiezan por
# «gAAAA»; un secreto base32 en claro (formato antiguo) nunca lo hace.
_FERNET_PREFIX = "gAAAA"


class PyotpTotpService:
    def new_secret(self) -> str:
        return pyotp.random_base32()

    def provisioning_uri(self, secret: str, name: str) -> str:
        return pyotp.totp.TOTP(secret).provisioning_uri(name=name, issuer_name=TOTP_ISSUER)

    def verify(self, secret: str, code: str) -> bool:
        try:
            return pyotp.TOTP(secret).verify(code.strip(), valid_window=1)
        except Exception:  # noqa: BLE001
            return False


class FernetTotpCipher:
    def seal(self, secret: str) -> str:
        return crypto.encrypt(secret)

    def open(self, stored: str | None) -> str | None:
        """Devuelve el secreto en claro, o None si no hay o no se puede descifrar."""
        if not stored:
            return None
        if not stored.startswith(_FERNET_PREFIX):
            return stored  # formato antiguo en claro; EncryptLegacyTotp lo cifra
        try:
            return crypto.decrypt(stored)
        except ValueError:
            logging.getLogger("security").error(
                "No se pudo descifrar un secreto TOTP: ¿cambió ENCRYPTION_KEY?"
            )
            return None

    def is_sealed(self, stored: str) -> bool:
        return stored.startswith(_FERNET_PREFIX)
