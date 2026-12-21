"""Entidades del contexto de cuentas (grupos de conexión)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AccountRecord:
    """Fila de `accounts` tal como se guarda: el PAT sigue cifrado."""

    id: int
    nombre: str
    provider: str
    owner_user_id: int | None
    activo: bool
    created_at: str
    pat_sealed: str | None


@dataclass(frozen=True, slots=True)
class Account:
    """Cuenta lista para mostrar: el PAT nunca viaja, solo su máscara."""

    id: int
    nombre: str
    provider: str
    owner_user_id: int | None
    activo: bool
    created_at: str
    has_pat: bool
    pat_masked: str
