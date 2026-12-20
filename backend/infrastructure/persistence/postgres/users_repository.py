"""Repositorio PostgreSQL de `app_users`."""

from __future__ import annotations

from domain.identity.entities import AppUser
from domain.shared.errors import Conflict
from infrastructure.persistence.postgres import database as db

_TOTP_COLUMNS = frozenset({"totp_secret", "totp_pending_secret"})


def _to_user(row) -> AppUser | None:
    if row is None:
        return None
    return AppUser(
        id=row["id"],
        username=row["username"],
        rol=row["rol"],
        activo=bool(row["activo"]),
        email=row.get("email"),
        phone=row.get("phone"),
        email_verified=bool(row.get("email_verified", 1)),
        totp_enabled=bool(row["totp_enabled"]),
        created_at=row["created_at"],
        password_hash=row["password_hash"],
        totp_secret=row.get("totp_secret"),
        totp_pending_secret=row.get("totp_pending_secret"),
    )


class PostgresUserRepository:
    def get_by_id(self, user_id) -> AppUser | None:
        return _to_user(db.fetch_one("SELECT * FROM app_users WHERE id = ?", (user_id,)))

    def get_by_username(self, username) -> AppUser | None:
        return _to_user(db.fetch_one("SELECT * FROM app_users WHERE username = ?", (username,)))

    def find_by_email(self, email) -> AppUser | None:
        return _to_user(
            db.fetch_one("SELECT * FROM app_users WHERE lower(email) = lower(?)", (email,))
        )

    def list_all(self) -> list[AppUser]:
        return [_to_user(r) for r in db.fetch_all("SELECT * FROM app_users ORDER BY username")]

    def add(self, username, password_hash, rol, email, phone, email_verified) -> int:
        try:
            return db.execute(
                "INSERT INTO app_users (username, password_hash, rol, email, phone, email_verified) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (username, password_hash, rol, email, phone, int(email_verified)),
            )
        except db.INTEGRITY_ERRORS:
            raise Conflict("Ese nombre de usuario o correo ya existe.") from None

    def update(self, user_id, username, rol, activo, password_hash) -> None:
        if password_hash is not None:
            db.execute(
                "UPDATE app_users SET username = ?, password_hash = ?, rol = ?, activo = ?, "
                "failed_attempts = 0, locked_until = NULL WHERE id = ?",
                (username, password_hash, rol, activo, user_id),
            )
        else:
            db.execute(
                "UPDATE app_users SET username = ?, rol = ?, activo = ?, "
                "failed_attempts = 0, locked_until = NULL WHERE id = ?",
                (username, rol, activo, user_id),
            )

    def delete(self, user_id) -> None:
        db.execute("DELETE FROM app_users WHERE id = ?", (user_id,))

    def delete_unverified(self, user_id) -> None:
        db.execute("DELETE FROM app_users WHERE id = ? AND email_verified = 0", (user_id,))

    def count(self) -> int:
        row = db.fetch_one("SELECT COUNT(*) AS c FROM app_users")
        return row["c"] if row else 0

    def count_active_admins(self) -> int:
        row = db.fetch_one(
            "SELECT COUNT(*) AS c FROM app_users WHERE rol = 'admin' AND activo = 1"
        )
        return row["c"] if row else 0

    def username_taken(self, username) -> bool:
        return db.fetch_one(
            "SELECT id FROM app_users WHERE lower(username) = lower(?)", ((username or "").strip(),)
        ) is not None

    def username_used_by_other(self, username, user_id) -> bool:
        return db.fetch_one(
            "SELECT id FROM app_users WHERE username = ? AND id != ?",
            (username, user_id),
        ) is not None

    def set_password_hash(self, user_id, password_hash) -> None:
        db.execute(
            "UPDATE app_users SET password_hash = ? WHERE id = ?",
            (password_hash, user_id),
        )

    def set_totp_pending(self, user_id, sealed_secret) -> None:
        db.execute("UPDATE app_users SET totp_pending_secret = ? WHERE id = ?",
                   (sealed_secret, user_id))

    def enable_totp(self, user_id, sealed_secret) -> None:
        db.execute(
            "UPDATE app_users SET totp_secret = ?, totp_pending_secret = NULL, totp_enabled = 1 "
            "WHERE id = ?",
            (sealed_secret, user_id),
        )

    def disable_totp(self, user_id) -> None:
        db.execute("UPDATE app_users SET totp_secret = NULL, totp_enabled = 0 WHERE id = ?",
                   (user_id,))

    def stored_totp_secrets(self) -> list[tuple[int, str | None, str | None]]:
        rows = db.fetch_all(
            "SELECT id, totp_secret, totp_pending_secret FROM app_users "
            "WHERE totp_secret IS NOT NULL OR totp_pending_secret IS NOT NULL"
        )
        return [(row["id"], row["totp_secret"], row["totp_pending_secret"]) for row in rows]

    def update_totp_secrets(self, user_id, updates) -> None:
        if set(updates) - _TOTP_COLUMNS:
            raise ValueError("Solo se pueden actualizar columnas de secretos TOTP.")
        assignments = ", ".join(f"{column} = ?" for column in updates)
        db.execute(f"UPDATE app_users SET {assignments} WHERE id = ?",
                   (*updates.values(), user_id))
