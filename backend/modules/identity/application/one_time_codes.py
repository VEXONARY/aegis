"""Utilidades de los códigos de un solo uso (verificación de correo y recuperación)."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

from modules.identity.application.ports import Clock
from modules.identity.domain.codes import CODE_DIGITS


def new_code() -> str:
    return f"{secrets.randbelow(10 ** CODE_DIGITS):0{CODE_DIGITS}d}"


def utc_now(clock: Clock) -> datetime:
    return datetime.fromtimestamp(clock.now(), timezone.utc)
