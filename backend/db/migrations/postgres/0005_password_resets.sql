-- Restablecimiento de contraseña con un código enviado por correo.
-- Solo se guarda el hash HMAC del código vigente de cada cuenta.

CREATE TABLE IF NOT EXISTS identity.password_resets (
    app_user_id BIGINT PRIMARY KEY REFERENCES identity.app_users(id) ON DELETE CASCADE,
    code_hash TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    send_count INTEGER NOT NULL DEFAULT 1,
    window_started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_sent_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE identity.password_resets ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE identity.password_resets FROM PUBLIC;
