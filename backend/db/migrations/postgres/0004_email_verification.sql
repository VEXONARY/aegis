-- Registro con correo verificado: correo y celular en las cuentas, y códigos
-- de verificación de un solo uso guardados como hash.
ALTER TABLE identity.app_users ADD COLUMN IF NOT EXISTS email TEXT;
ALTER TABLE identity.app_users ADD COLUMN IF NOT EXISTS phone TEXT;
ALTER TABLE identity.app_users ADD COLUMN IF NOT EXISTS email_verified SMALLINT NOT NULL DEFAULT 0;
ALTER TABLE identity.app_users ADD COLUMN IF NOT EXISTS email_verified_at TIMESTAMPTZ;

-- Las cuentas creadas antes de esta migración no tenían correo: se mantienen
-- habilitadas para no dejar fuera a sus dueños. Solo las cuentas nuevas
-- (con correo) deben verificarlo antes de entrar.
UPDATE identity.app_users SET email_verified = 1 WHERE email IS NULL;

-- Unicidad sin distinguir mayúsculas: «Ana» y «ana» son el mismo usuario y
-- «Ana@Correo.com» y «ana@correo.com» el mismo correo.
CREATE UNIQUE INDEX IF NOT EXISTS app_users_username_lower_key
    ON identity.app_users (lower(username));
CREATE UNIQUE INDEX IF NOT EXISTS app_users_email_lower_key
    ON identity.app_users (lower(email)) WHERE email IS NOT NULL;

CREATE TABLE IF NOT EXISTS identity.email_verifications (
    app_user_id BIGINT PRIMARY KEY REFERENCES identity.app_users(id) ON DELETE CASCADE,
    code_hash TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    send_count INTEGER NOT NULL DEFAULT 1,
    window_started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_sent_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_email_verifications_created
    ON identity.email_verifications (created_at);

ALTER TABLE identity.email_verifications ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE identity.email_verifications FROM PUBLIC;
