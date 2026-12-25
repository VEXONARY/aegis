"""Repositorio PostgreSQL de `app_users`."""

from __future__ import annotations

from modules.identity.domain.entities import AppUser
from shared.domain.errors import Conflict
from shared.infrastructure import database as db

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

    def find_by_email(self, email) -> AppUser | None:
        return _to_user(
            db.fetch_one("SELECT * FROM app_users WHERE lower(email) = lower(?)", (email,))
        )

    def find_by_username(self, username) -> AppUser | None:
        return _to_user(
            db.fetch_one("SELECT * FROM app_users WHERE lower(username) = lower(?)", (username,))
        )

    def add(self, username, password_hash, rol, email, phone, email_verified) -> int:
        try:
            return db.execute(
                "INSERT INTO app_users (username, password_hash, rol, email, phone, email_verified) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (username, password_hash, rol, email, phone, int(email_verified)),
            )
        except db.INTEGRITY_ERRORS:
            raise Conflict("Ese nombre de usuario o correo ya existe.") from None

    def delete_unverified(self, user_id) -> None:
        db.execute("DELETE FROM app_users WHERE id = ? AND email_verified = 0", (user_id,))

    def username_taken(self, username) -> bool:
        return db.fetch_one(
            "SELECT id FROM app_users WHERE lower(username) = lower(?)", ((username or "").strip(),)
        ) is not None

    def update_username(self, user_id, username) -> None:
        try:
            db.execute("UPDATE app_users SET username = ? WHERE id = ?", (username, user_id))
        except db.INTEGRITY_ERRORS:
            raise Conflict("Ese nombre de usuario ya está en uso. Prueba con otro.") from None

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
