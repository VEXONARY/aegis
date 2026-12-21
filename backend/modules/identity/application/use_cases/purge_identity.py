"""Caso de uso: purga de retención de los códigos de recuperación."""

from __future__ import annotations

from datetime import timedelta

from modules.identity.application.one_time_codes import utc_now
from modules.identity.application.ports import Clock
from modules.identity.application.ports import PasswordResetStore
from modules.identity.domain.codes import SEND_WINDOW_HOURS


class PurgeIdentity:
    def __init__(self, resets: PasswordResetStore, clock: Clock):
        self._resets = resets
        self._clock = clock

    def execute(self) -> int:
        """Borra códigos vencidos hace más de un día. Devuelve cuántos borró."""
        now = utc_now(self._clock)
        return self._resets.purge_expired(now - timedelta(hours=SEND_WINDOW_HOURS), now)
