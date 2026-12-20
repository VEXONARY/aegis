"""Repositorio PostgreSQL de `password_resets` y `password_reset_requests`.

Las comprobaciones de límites, intentos y bloqueo se hacen dentro de una
transacción con la fila bloqueada (FOR UPDATE), usando las reglas de
`modules.identity.domain.codes`.
"""

from __future__ import annotations

import hmac

from modules.identity.domain.codes import ResetRequestCounter, code_usable, count_reset_request, next_send
from shared.infrastructure import database as db


def _code_matches(conn, user_id, code_hash, now) -> bool:
    """Comprueba el código dentro de una transacción; un fallo gasta un intento."""
    row = conn.execute(
        "SELECT * FROM password_resets WHERE app_user_id = ? FOR UPDATE", (user_id,)
    ).fetchone()
    if row is None:
        return False
    valid = hmac.compare_digest(code_hash, row["code_hash"])
    if valid and code_usable(row["attempts"], row["expires_at"], now):
        return True
    conn.execute(
        "UPDATE password_resets SET attempts = attempts + 1 WHERE app_user_id = ?", (user_id,)
    )
    return False


class PostgresPasswordResetRepository:
    def count_request(self, email_key, now) -> None:
        with db.connect() as conn:
            conn.execute(
                "INSERT INTO password_reset_requests (email_key, request_count, window_started_at) "
                "VALUES (?, 0, ?) ON CONFLICT (email_key) DO NOTHING",
                (email_key, now),
            )
            row = conn.execute(
                "SELECT * FROM password_reset_requests WHERE email_key = ? FOR UPDATE",
                (email_key,),
            ).fetchone()
            counter = count_reset_request(
                ResetRequestCounter(row["request_count"], row["window_started_at"],
                                    row["blocked_until"]),
                now,
            )
            conn.execute(
                "UPDATE password_reset_requests SET request_count = ?, window_started_at = ?, "
                "blocked_until = ? WHERE email_key = ?",
                (counter.request_count, counter.window_started_at, counter.blocked_until,
                 email_key),
            )

    def rotate(self, user_id, code_hash, expires_at, now) -> bool:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM password_resets WHERE app_user_id = ? FOR UPDATE", (user_id,)
            ).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO password_resets (app_user_id, code_hash, expires_at) "
                    "VALUES (?, ?, ?)",
                    (user_id, code_hash, expires_at),
                )
                return True
            sent = next_send(row["send_count"], row["window_started_at"], row["last_sent_at"], now)
            if sent is None:
                return False
            send_count, window_started = sent
            conn.execute(
                """UPDATE password_resets
                   SET code_hash = ?, expires_at = ?, attempts = 0,
                       send_count = ?, window_started_at = ?, last_sent_at = ?
                   WHERE app_user_id = ?""",
                (code_hash, expires_at, send_count, window_started, now, user_id),
            )
        return True

    def check(self, user_id, code_hash, now) -> bool:
        with db.connect() as conn:
            return _code_matches(conn, user_id, code_hash, now)

    def reset(self, user_id, code_hash, now, password_hash) -> bool:
        with db.connect() as conn:
            if not _code_matches(conn, user_id, code_hash, now):
                return False
            conn.execute("UPDATE app_users SET password_hash = ? WHERE id = ?",
                         (password_hash, user_id))
            conn.execute("DELETE FROM password_resets WHERE app_user_id = ?", (user_id,))
        return True

    def purge_expired(self, cutoff, now) -> int:
        with db.connect() as conn:
            rows = conn.execute(
                "DELETE FROM password_resets WHERE expires_at < ? AND window_started_at < ? "
                "RETURNING app_user_id",
                (cutoff, cutoff),
            ).fetchall()
            conn.execute(
                "DELETE FROM password_reset_requests WHERE window_started_at < ? "
                "AND (blocked_until IS NULL OR blocked_until < ?)",
                (cutoff, now),
            )
        return len(rows)
