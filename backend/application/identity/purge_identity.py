"""Caso de uso: purga de retención de los códigos de recuperación."""

from __future__ import annotations

from datetime import timedelta

from application.identity.email_verification import utc_now
from application.ports.clock import Clock
from application.ports.identity import PasswordResetStore
from domain.identity.codes import SEND_WINDOW_HOURS


class PurgeIdentity:
    def __init__(self, resets: PasswordResetStore, clock: Clock):
        self._resets = resets
        self._clock = clock

    def execute(self) -> int:
        """Borra códigos vencidos hace más de un día. Devuelve cuántos borró."""
        now = utc_now(self._clock)
        return self._resets.purge_expired(now - timedelta(hours=SEND_WINDOW_HOURS), now)
