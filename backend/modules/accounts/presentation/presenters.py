"""Cuentas → dicts con la forma exacta que hoy devuelve la API."""

from __future__ import annotations

from modules.accounts.domain.entities import Account


def account(a: Account) -> dict:
    """Cuenta para la API: solo la máscara del PAT, nunca el PAT."""
    return {
        "id": a.id,
        "nombre": a.nombre,
        "provider": a.provider,
        "activo": a.activo,
        "created_at": a.created_at,
        "pat_masked": a.pat_masked,
        "has_pat": a.has_pat,
    }
