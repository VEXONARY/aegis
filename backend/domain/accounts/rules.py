"""Reglas puras de las cuentas."""

from __future__ import annotations

from shared.domain.errors import InvalidInput

PROVIDERS = ("supabase", "postgres")
DEFAULT_GROUP_NAME = "Conexiones directas"

PAT_REQUIRED = "El Personal Access Token es obligatorio para cuentas Supabase."


def validate_provider(provider: str | None) -> str:
    value = (provider or "supabase").strip().lower()
    if value not in PROVIDERS:
        raise InvalidInput("Proveedor inválido. Usa 'supabase' o 'postgres'.")
    return value


def mask_pat(pat: str) -> str:
    """Máscara segura para la interfaz: solo los últimos 4 caracteres."""
    return "••••" + pat[-4:] if pat else "(sin PAT)"
