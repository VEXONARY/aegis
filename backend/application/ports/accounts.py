"""Puertos del contexto de cuentas."""

from __future__ import annotations

from typing import Protocol

from domain.accounts.entities import AccountRecord


class PatCipher(Protocol):
    def seal(self, pat: str) -> str: ...

    def unseal(self, sealed: str) -> str:
        """Lanza ValueError si el valor no se puede descifrar con la clave actual."""
        ...


class AccountRepository(Protocol):
    def add(self, nombre: str, provider: str, pat_sealed: str, owner_user_id: int | None) -> int: ...

    def get(self, account_id: int, owner_user_id: int | None = None) -> AccountRecord | None:
        """Con `owner_user_id`, solo si la cuenta es suya."""
        ...

    def list(self, owner_user_id: int | None = None) -> list[AccountRecord]:
        """Ordenadas por proveedor y nombre."""
        ...

    def list_active(self, owner_user_id: int | None) -> list[AccountRecord]:
        """Cuentas activas del propietario (todas si es None)."""
        ...

    def find_group(self, provider: str, nombre: str, owner_user_id: int | None) -> int | None:
        """Id de la cuenta activa con ese proveedor, nombre y propietario."""
        ...

    def find_default_group(self, owner_user_id: int | None) -> int | None:
        """Id del primer grupo PostgreSQL directo del propietario."""
        ...

    def rename(self, account_id: int, nombre: str, provider: str) -> None: ...

    def update(
        self,
        account_id: int,
        nombre: str,
        provider: str,
        pat_sealed: str | None,
        owner_user_id: int | None,
    ) -> None: ...

    def count_projects(self, account_id: int, owner_user_id: int | None) -> int: ...

    def delete(self, account_id: int, owner_user_id: int | None) -> None: ...

    def get_sealed_pat(self, account_id: int) -> str | None:
        """PAT cifrado ("" si no tiene), o None si la cuenta no existe."""
        ...
