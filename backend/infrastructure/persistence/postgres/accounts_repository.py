"""Repositorio PostgreSQL de `accounts`."""

from __future__ import annotations

from domain.accounts.entities import AccountRecord
from infrastructure.persistence.postgres import database as db


class PostgresAccountRepository:
    def add(self, nombre, provider, pat_sealed, owner_user_id) -> int:
        return db.execute(
            "INSERT INTO accounts (nombre, provider, pat_encrypted, owner_user_id) "
            "VALUES (?, ?, ?, ?)",
            (nombre, provider, pat_sealed, owner_user_id),
        )

    def get(self, account_id, owner_user_id=None) -> AccountRecord | None:
        sql = "SELECT * FROM accounts WHERE id = ?"
        params: tuple = (account_id,)
        if owner_user_id is not None:
            sql += " AND owner_user_id = ?"
            params += (owner_user_id,)
        row = db.fetch_one(sql, params)
        return _to_record(row) if row is not None else None

    def list(self, owner_user_id=None) -> list[AccountRecord]:
        sql = "SELECT * FROM accounts"
        params: tuple = ()
        if owner_user_id is not None:
            sql += " WHERE owner_user_id = ?"
            params = (owner_user_id,)
        sql += " ORDER BY provider, nombre"
        return [_to_record(r) for r in db.fetch_all(sql, params)]

    def list_active(self, owner_user_id) -> list[AccountRecord]:
        if owner_user_id is None:
            rows = db.fetch_all("SELECT * FROM accounts WHERE activo = 1")
        else:
            rows = db.fetch_all(
                "SELECT * FROM accounts WHERE activo = 1 AND owner_user_id = ?",
                (owner_user_id,),
            )
        return [_to_record(r) for r in rows]

    def find_group(self, provider, nombre, owner_user_id) -> int | None:
        existing = db.fetch_one(
            "SELECT id FROM accounts WHERE activo = 1 AND provider = ? AND nombre = ? "
            "AND owner_user_id IS ?",
            (provider, nombre, owner_user_id),
        )
        return existing["id"] if existing is not None else None

    def find_default_group(self, owner_user_id) -> int | None:
        if owner_user_id is None:
            existing = db.fetch_one(
                "SELECT id FROM accounts WHERE provider = 'postgres' AND owner_user_id IS NULL "
                "ORDER BY id LIMIT 1"
            )
        else:
            existing = db.fetch_one(
                "SELECT id FROM accounts WHERE provider = 'postgres' AND owner_user_id = ? "
                "ORDER BY id LIMIT 1",
                (owner_user_id,),
            )
        return existing["id"] if existing is not None else None

    def rename(self, account_id, nombre, provider) -> None:
        db.execute(
            "UPDATE accounts SET nombre = ?, provider = ? WHERE id = ?",
            (nombre, provider, account_id),
        )

    def update(self, account_id, nombre, provider, pat_sealed, owner_user_id) -> None:
        db.execute(
            "UPDATE accounts SET nombre = ?, provider = ?, pat_encrypted = ? WHERE id = ?"
            + (" AND owner_user_id = ?" if owner_user_id is not None else ""),
            (nombre, provider, pat_sealed, account_id)
            + ((owner_user_id,) if owner_user_id is not None else ()),
        )

    def count_projects(self, account_id, owner_user_id) -> int:
        owner_clause, params = _owner_filter(account_id, owner_user_id)
        count = db.fetch_one(
            "SELECT COUNT(*) AS c FROM projects WHERE account_id = ?" + owner_clause,
            params,
        )
        return count["c"] if count else 0

    def delete(self, account_id, owner_user_id) -> None:
        owner_clause, params = _owner_filter(account_id, owner_user_id)
        db.execute("UPDATE accounts SET activo = 0 WHERE id = ?" + owner_clause, params)
        db.execute("DELETE FROM accounts WHERE id = ?" + owner_clause, params)

    def get_sealed_pat(self, account_id) -> str | None:
        row = db.fetch_one("SELECT pat_encrypted FROM accounts WHERE id = ?", (account_id,))
        if row is None:
            return None
        return row["pat_encrypted"] or ""


def _owner_filter(account_id, owner_user_id) -> tuple[str, tuple]:
    owner_clause = " AND owner_user_id = ?" if owner_user_id is not None else ""
    params: tuple = (account_id,) + ((owner_user_id,) if owner_user_id is not None else ())
    return owner_clause, params


def _to_record(row) -> AccountRecord:
    return AccountRecord(
        id=row["id"],
        nombre=row["nombre"],
        provider=row["provider"] if "provider" in row.keys() else "supabase",
        owner_user_id=row["owner_user_id"],
        activo=bool(row["activo"]),
        created_at=row["created_at"],
        pat_sealed=row["pat_encrypted"],
    )
