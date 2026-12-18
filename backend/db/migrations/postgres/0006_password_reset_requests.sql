-- Límite de peticiones de código para restablecer la contraseña: tras 3
-- peticiones seguidas para un mismo correo, se bloquea 15 minutos.
-- Se aplica a cualquier correo (exista o no la cuenta) para no revelar cuáles
-- tienen cuenta; el correo se guarda solo como hash HMAC.

CREATE TABLE IF NOT EXISTS identity.password_reset_requests (
    email_key TEXT PRIMARY KEY,
    request_count INTEGER NOT NULL DEFAULT 0,
    window_started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    blocked_until TIMESTAMPTZ
);

ALTER TABLE identity.password_reset_requests ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE identity.password_reset_requests FROM PUBLIC;
