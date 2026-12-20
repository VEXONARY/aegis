"""Caso de uso: cifrar los secretos TOTP guardados en claro (formato antiguo)."""

from __future__ import annotations

from modules.identity.application.ports import Cipher, UserRepository


class EncryptLegacyTotp:
    def __init__(self, users: UserRepository, cipher: Cipher):
        self._users = users
        self._cipher = cipher

    def execute(self) -> int:
        """Devuelve cuántas cuentas cambió."""
        changed = 0
        for user_id, totp_secret, pending_secret in self._users.stored_totp_secrets():
            updates = {}
            for column, value in (("totp_secret", totp_secret),
                                  ("totp_pending_secret", pending_secret)):
                if value and not self._cipher.is_sealed(value):
                    updates[column] = self._cipher.seal(value)
            if updates:
                self._users.update_totp_secrets(user_id, updates)
                changed += 1
        return changed
