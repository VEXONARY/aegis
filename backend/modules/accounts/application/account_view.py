"""Convierte una fila guardada en la cuenta que se muestra (sin PAT)."""

from __future__ import annotations

from modules.accounts.domain.entities import Account, AccountRecord
from modules.accounts.domain.rules import mask_pat
from shared.application.ports import SecretCipher


def to_account(record: AccountRecord, cipher: SecretCipher) -> Account:
    pat = cipher.unseal(record.pat_sealed) if record.pat_sealed else ""
    return Account(
        id=record.id,
        nombre=record.nombre,
        provider=record.provider,
        owner_user_id=record.owner_user_id,
        activo=record.activo,
        created_at=record.created_at,
        has_pat=bool(pat),
        pat_masked=mask_pat(pat),
    )
