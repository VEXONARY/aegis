"""Repositorio PostgreSQL de `email_verifications`.

Las comprobaciones de límites y de intentos se hacen dentro de una
transacción con la fila bloqueada (FOR UPDATE), usando las reglas de
`modules.identity.domain.codes`.
"""

from __future__ import annotations

import hmac

from modules.identity.domain.codes import code_usable, next_send
from shared.infrastructure import database as db


class PostgresEmailCodeRepository:
    def start(self, user_id, code_hash, expires_at) -> None:
        db.execute(
            """INSERT INTO email_verifications (app_user_id, code_hash, expires_at)
               VALUES (?, ?, ?)
               ON CONFLICT (app_user_id) DO UPDATE SET code_hash = EXCLUDED.code_hash,
                   expires_at = EXCLUDED.expires_at, attempts = 0""",
            (user_id, code_hash, expires_at),
        )

    def rotate(self, user_id, code_hash, expires_at, now) -> bool:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM email_verifications WHERE app_user_id = ? FOR UPDATE",
                (user_id,),
            ).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO email_verifications (app_user_id, code_hash, expires_at) "
                    "VALUES (?, ?, ?)",
                    (user_id, code_hash, expires_at),
                )
                return True
            sent = next_send(row["send_count"], row["window_started_at"], row["last_sent_at"], now)
            if sent is None:
                return False
            send_count, window_started = sent
            conn.execute(
                """UPDATE email_verifications
                   SET code_hash = ?, expires_at = ?, attempts = 0,
                       send_count = ?, window_started_at = ?, last_sent_at = ?
                   WHERE app_user_id = ?""",
                (code_hash, expires_at, send_count, window_started, now, user_id),
            )
        return True

    def confirm(self, user_id, code_hash, now) -> bool:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM email_verifications WHERE app_user_id = ? FOR UPDATE",
                (user_id,),
            ).fetchone()
            if row is None:
                return False
            valid = hmac.compare_digest(code_hash, row["code_hash"])
            if not (valid and code_usable(row["attempts"], row["expires_at"], now)):
                conn.execute(
                    "UPDATE email_verifications SET attempts = attempts + 1 WHERE app_user_id = ?",
                    (user_id,),
                )
                return False
            conn.execute(
                "UPDATE app_users SET email_verified = 1, email_verified_at = now() WHERE id = ?",
                (user_id,),
            )
            conn.execute("DELETE FROM email_verifications WHERE app_user_id = ?", (user_id,))
        return True

    def purge_stale_pending_accounts(self, cutoff) -> int:
        with db.connect() as conn:
            rows = conn.execute(
                """DELETE FROM app_users u USING email_verifications v
                   WHERE v.app_user_id = u.id AND u.email_verified = 0 AND v.created_at < ?
                   RETURNING u.id""",
                (cutoff,),
            ).fetchall()
        return len(rows)
