"""Caso de uso: obtener el PAT en claro para llamar a la API de Supabase.

Solo lo usan servicios internos; ningún presenter lo expone.
"""

from __future__ import annotations

from modules.accounts.application.ports import AccountRepository
from shared.application.ports import PatCipher
from shared.domain.errors import InvalidInput


class RevealPat:
    def __init__(self, repo: AccountRepository, cipher: PatCipher):
        self._repo = repo
        self._cipher = cipher

    def execute(self, account_id: int) -> str:
        sealed = self._repo.get_sealed_pat(account_id)
        if sealed is None:
            raise InvalidInput("La cuenta no existe.")
        return self._cipher.unseal(sealed) if sealed else ""
