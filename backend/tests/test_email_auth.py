"""Registro con correo verificado por código (Brevo simulado) e inicio de sesión."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

PASSWORD = "Contrasena-Segura-123"
GENERIC_REGISTER = "Te enviamos un código a tu correo. Escríbelo para activar tu cuenta."


@pytest.fixture()
def client(db, sent_emails):
    from shared.presentation.app import app

    with TestClient(app) as c:
        yield c


def _register(client, username="ana", email="ana@ejemplo.com", password=PASSWORD, phone=None):
    body = {"username": username, "email": email, "password": password}
    if phone is not None:
        body["phone"] = phone
    return client.post("/api/auth/register", json=body)


def _code(mail: dict) -> str:
    match = re.search(r"\b(\d{6})\b", mail["text"])
    assert match, "el correo debe incluir un código de 6 dígitos"
    return match.group(1)


def _user_row(db, username):
    return db.fetch_one("SELECT * FROM app_users WHERE lower(username) = lower(?)", (username,))


def _wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


# --------------------------------------------------------------------------
# Registro
# --------------------------------------------------------------------------

def test_registro_envia_codigo_y_no_inicia_sesion(client, db, sent_emails):
    r = _register(client, phone="+593 99 123 4567")
    assert r.status_code == 202
    assert r.json()["detail"] == GENERIC_REGISTER
    assert "access_token" not in r.json()

    assert len(sent_emails) == 1
    mail = sent_emails[0]
    assert mail["to"] == "ana@ejemplo.com"
    code = _code(mail)
    assert code in mail["html"]
    assert code not in mail["subject"]

    row = _user_row(db, "ana")
    assert row["email"] == "ana@ejemplo.com"
    assert row["phone"] == "+593991234567"
    assert row["email_verified"] == 0

    stored = db.fetch_one("SELECT * FROM email_verifications WHERE app_user_id = ?", (row["id"],))
    # El código se guarda como hash, nunca en claro.
    assert stored["code_hash"] != code
    assert code not in stored["code_hash"]
    assert len(stored["code_hash"]) == 64


def test_registro_normaliza_correo_y_celular_es_opcional(client, db, sent_emails):
    r = _register(client, email="  Ana@Ejemplo.COM ")
    assert r.status_code == 202
    row = _user_row(db, "ana")
    assert row["email"] == "ana@ejemplo.com"
    assert row["phone"] is None


@pytest.mark.parametrize("body,field", [
    ({"email": "ana@ejemplo.com", "password": PASSWORD}, "usuario"),
    ({"username": "ana", "password": PASSWORD}, "correo"),
    ({"username": "ana", "email": "ana@ejemplo.com"}, "contraseña"),
    ({"username": "a", "email": "ana@ejemplo.com", "password": PASSWORD}, "usuario"),
    ({"username": "ana con espacios", "email": "ana@ejemplo.com", "password": PASSWORD}, "usuario"),
    ({"username": "ana", "email": "no-es-correo", "password": PASSWORD}, "correo"),
    ({"username": "ana", "email": "ana@ejemplo.com", "password": "corta"}, "contraseña"),
    ({"username": "ana", "email": "ana@ejemplo.com", "password": "x" * 300}, "contraseña"),
    ({"username": "ana", "email": "ana@ejemplo.com", "password": "contrasena-segura-123"}, "mayúscula"),
    ({"username": "ana", "email": "ana@ejemplo.com", "password": "ContrasenaSegura123"}, "especial"),
    ({"username": "ana", "email": "ana@ejemplo.com", "password": PASSWORD, "phone": "12ab"}, "celular"),
])
def test_registro_valida_campos(client, sent_emails, body, field):
    r = client.post("/api/auth/register", json=body)
    assert r.status_code == 400
    assert field in r.json()["detail"].lower()
    assert sent_emails == []


def test_usuario_duplicado_sin_distinguir_mayusculas(client, db, sent_emails):
    assert _register(client).status_code == 202
    r = _register(client, username="ANA", email="otra@ejemplo.com")
    assert r.status_code == 409
    assert "usuario" in r.json()["detail"].lower()
    assert db.fetch_one("SELECT COUNT(*) AS c FROM app_users")["c"] == 1


def test_usuario_duplicado_gana_aunque_el_correo_exista(client, sent_emails):
    """Comprobar primero el usuario evita deducir si un correo está registrado."""
    _register(client)
    r = _register(client, username="ana", email="ana@ejemplo.com")
    assert r.status_code == 409


def test_correo_duplicado_da_409_sin_enviar_correo(client, db, sent_emails):
    _verified(client, sent_emails)
    sent_emails.clear()

    r = _register(client, username="intruso", email="ANA@ejemplo.com")

    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Ese correo ya tiene una cuenta. Inicia sesión o recupera tu contraseña.")
    assert _user_row(db, "intruso") is None
    assert sent_emails == []


def test_disponibilidad_de_usuario_y_correo(client, sent_emails):
    _verified(client, sent_emails)
    _register(client, username="bea", email="bea@ejemplo.com")  # pendiente

    def check(**body):
        r = client.post("/api/auth/availability", json=body)
        assert r.status_code == 200
        return r.json()

    assert check(username="ANA", email=" Ana@Ejemplo.com ") == {"username": False, "email": False}
    assert check(username="nuevo", email="nuevo@ejemplo.com") == {"username": True, "email": True}
    assert check(email="bea@ejemplo.com") == {"username": None, "email": True}
    assert check() == {"username": None, "email": None}


def test_correo_pendiente_reenvia_codigo_sin_cambiar_la_cuenta(client, db, sent_emails):
    _register(client)
    original = _user_row(db, "ana")
    db.execute("UPDATE email_verifications SET last_sent_at = now() - interval '5 minutes'")
    sent_emails.clear()

    r = _register(client, username="otro", email="ana@ejemplo.com", password="Otra-Clave-Distinta-1")
    assert r.status_code == 202
    assert _user_row(db, "otro") is None
    assert _user_row(db, "ana")["password_hash"] == original["password_hash"]
    assert len(sent_emails) == 1


def test_fallo_de_brevo_no_deja_la_cuenta_a_medias(client, db, monkeypatch):
    from shared.infrastructure import brevo as email_brevo

    def fail(*_args, **_kwargs):
        raise email_brevo.EmailDeliveryError("Brevo rechazó el envío (HTTP 500).")

    monkeypatch.setattr(email_brevo, "deliver", fail)
    r = _register(client)
    assert r.status_code == 503
    assert _user_row(db, "ana") is None


def test_sin_brevo_configurado_el_registro_no_esta_disponible(client, db, monkeypatch):
    import shared.infrastructure.config as cfg

    monkeypatch.setenv("BREVO_API_KEY", "")
    cfg._settings = None
    r = _register(client)
    assert r.status_code == 503
    assert _user_row(db, "ana") is None


def test_cuentas_pendientes_antiguas_se_liberan(client, db, sent_emails):
    _register(client)
    db.execute("UPDATE email_verifications SET created_at = now() - interval '25 hours'")
    r = _register(client, email="nuevo@ejemplo.com")
    assert r.status_code == 202
    assert _user_row(db, "ana")["email"] == "nuevo@ejemplo.com"


# --------------------------------------------------------------------------
# Verificación del código
# --------------------------------------------------------------------------

def test_verificacion_correcta_y_de_un_solo_uso(client, db, sent_emails):
    _register(client)
    code = _code(sent_emails[0])

    r = client.post("/api/auth/verify-email", json={"email": "Ana@Ejemplo.com", "code": code})
    assert r.status_code == 200
    row = _user_row(db, "ana")
    assert row["email_verified"] == 1
    assert row["email_verified_at"] is not None
    assert db.fetch_one("SELECT COUNT(*) AS c FROM email_verifications")["c"] == 0

    again = client.post("/api/auth/verify-email", json={"email": "ana@ejemplo.com", "code": code})
    assert again.status_code == 400


def test_codigo_incorrecto_correo_desconocido_responden_igual(client, sent_emails):
    _register(client)
    code = _code(sent_emails[0])
    bad = client.post("/api/auth/verify-email", json={"email": "ana@ejemplo.com", "code": _wrong(code)})
    unknown = client.post("/api/auth/verify-email", json={"email": "nadie@ejemplo.com", "code": code})
    assert bad.status_code == unknown.status_code == 400
    assert bad.json() == unknown.json()


def test_codigo_caducado(client, db, sent_emails):
    _register(client)
    code = _code(sent_emails[0])
    db.execute("UPDATE email_verifications SET expires_at = now() - interval '1 second'")
    r = client.post("/api/auth/verify-email", json={"email": "ana@ejemplo.com", "code": code})
    assert r.status_code == 400
    assert _user_row(db, "ana")["email_verified"] == 0


def test_demasiados_intentos_invalidan_el_codigo(client, db, sent_emails):
    from modules.identity.domain import codes

    _register(client)
    code = _code(sent_emails[0])
    for _ in range(codes.MAX_CODE_ATTEMPTS):
        client.post("/api/auth/verify-email", json={"email": "ana@ejemplo.com", "code": _wrong(code)})
    r = client.post("/api/auth/verify-email", json={"email": "ana@ejemplo.com", "code": code})
    assert r.status_code == 400
    assert _user_row(db, "ana")["email_verified"] == 0


# --------------------------------------------------------------------------
# Reenvío
# --------------------------------------------------------------------------

GENERIC_RESEND = "Si tu cuenta está pendiente de confirmar, te enviamos un código nuevo."


def test_reenvio_genera_codigo_nuevo_e_invalida_el_anterior(client, db, sent_emails):
    _register(client)
    first = _code(sent_emails[0])
    db.execute("UPDATE email_verifications SET last_sent_at = now() - interval '2 minutes'")

    r = client.post("/api/auth/resend-code", json={"email": "ana@ejemplo.com"})
    assert r.status_code == 202
    assert r.json()["detail"] == GENERIC_RESEND
    assert len(sent_emails) == 2
    second = _code(sent_emails[1])

    if second != first:
        old = client.post("/api/auth/verify-email", json={"email": "ana@ejemplo.com", "code": first})
        assert old.status_code == 400
    ok = client.post("/api/auth/verify-email", json={"email": "ana@ejemplo.com", "code": second})
    assert ok.status_code == 200


def test_reenvio_respeta_la_espera_entre_envios(client, sent_emails):
    _register(client)
    r = client.post("/api/auth/resend-code", json={"email": "ana@ejemplo.com"})
    assert r.status_code == 202
    assert r.json()["detail"] == GENERIC_RESEND
    assert len(sent_emails) == 1  # demasiado pronto: no se envía otro


def test_reenvio_tiene_limite_diario(client, db, sent_emails):
    from modules.identity.domain import codes

    _register(client)
    for _ in range(codes.MAX_SENDS_PER_WINDOW + 2):
        db.execute("UPDATE email_verifications SET last_sent_at = now() - interval '2 minutes'")
        from shared.presentation.rate_limit import limiter
        limiter._storage.reset()
        client.post("/api/auth/resend-code", json={"email": "ana@ejemplo.com"})
    assert len(sent_emails) == codes.MAX_SENDS_PER_WINDOW


def test_reenvio_reinicia_los_intentos(client, db, sent_emails):
    from modules.identity.domain import codes

    _register(client)
    code = _code(sent_emails[0])
    for _ in range(codes.MAX_CODE_ATTEMPTS):
        client.post("/api/auth/verify-email", json={"email": "ana@ejemplo.com", "code": _wrong(code)})
    db.execute("UPDATE email_verifications SET last_sent_at = now() - interval '2 minutes'")
    client.post("/api/auth/resend-code", json={"email": "ana@ejemplo.com"})
    r = client.post("/api/auth/verify-email", json={"email": "ana@ejemplo.com", "code": _code(sent_emails[-1])})
    assert r.status_code == 200


def test_reenvio_a_correo_desconocido_o_verificado_responde_igual(client, sent_emails):
    _register(client)
    client.post("/api/auth/verify-email", json={"email": "ana@ejemplo.com", "code": _code(sent_emails[0])})
    sent_emails.clear()
    for email in ("nadie@ejemplo.com", "ana@ejemplo.com"):
        r = client.post("/api/auth/resend-code", json={"email": email})
        assert r.status_code == 202
        assert r.json()["detail"] == GENERIC_RESEND
    assert sent_emails == []


# --------------------------------------------------------------------------
# Inicio de sesión
# --------------------------------------------------------------------------

def _verified(client, sent_emails, **kwargs):
    _register(client, **kwargs)
    code = _code(sent_emails[-1])
    email = kwargs.get("email", "ana@ejemplo.com")
    assert client.post("/api/auth/verify-email", json={"email": email, "code": code}).status_code == 200


def test_login_bloqueado_hasta_verificar(client, sent_emails):
    _register(client)
    r = client.post("/api/auth/login", json={"email": "ana@ejemplo.com", "password": PASSWORD})
    assert r.status_code == 403
    body = r.json()
    assert body["email_verification_required"] is True
    assert body["email"] == "ana@ejemplo.com"
    assert "access_token" not in body


def test_cuenta_sin_verificar_con_clave_mala_no_revela_nada(client, sent_emails):
    _register(client)
    r = client.post("/api/auth/login", json={"email": "ana@ejemplo.com", "password": "Clave-Incorrecta-1"})
    assert r.status_code == 401
    assert "email" not in r.json()


@pytest.mark.parametrize("email", ["ana@ejemplo.com", "Ana@Ejemplo.com", "  ana@ejemplo.com "])
def test_login_con_correo(client, sent_emails, email):
    _verified(client, sent_emails)
    r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200
    body = r.json()
    assert body["access_token"] and body["refresh_token"]
    assert body["user"]["username"] == "ana"
    assert body["user"]["email"] == "ana@ejemplo.com"


@pytest.mark.parametrize("body", [
    {"username": "ana", "password": PASSWORD},
    {"email": "ana", "password": PASSWORD},
    {"identifier": "ana", "password": PASSWORD},
])
def test_login_con_nombre_de_usuario_se_rechaza(client, sent_emails, body):
    """Solo se inicia sesión con el correo (2026-12-17)."""
    _verified(client, sent_emails)
    r = client.post("/api/auth/login", json=body)
    assert r.status_code == 400
    assert "correo" in r.json()["detail"]
    assert "access_token" not in r.json()


def test_login_acepta_el_campo_identifier_con_correo(client, sent_emails):
    """Versiones anteriores de la app envían «identifier»: vale si es un correo."""
    _verified(client, sent_emails)
    r = client.post("/api/auth/login", json={"identifier": "ana@ejemplo.com", "password": PASSWORD})
    assert r.status_code == 200


def test_login_fallido_es_uniforme(client, sent_emails):
    _verified(client, sent_emails)
    bad_password = client.post("/api/auth/login", json={"email": "ana@ejemplo.com", "password": "Otra-Clave-123"})
    unknown = client.post("/api/auth/login", json={"email": "nadie@ejemplo.com", "password": "Otra-Clave-123"})
    assert bad_password.status_code == unknown.status_code == 401
    assert bad_password.json() == unknown.json()


def test_login_de_usuario_inexistente_tambien_calcula_un_hash(db, monkeypatch):
    """Sin este hash ficticio, la respuesta rápida revelaría qué cuentas existen."""
    from modules.identity.infrastructure import passwords as security
    import helpers

    calls = []
    original = security.verify_password
    monkeypatch.setattr(security, "verify_password",
                        lambda p, s: calls.append(s) or original(p, s))
    assert helpers.authenticate("nadie@ejemplo.com", "Clave-Cualquiera-1") is None
    assert len(calls) == 1


def test_login_con_contrasena_enorme_se_rechaza_sin_hash(client, sent_emails, monkeypatch):
    from modules.identity.infrastructure import passwords as security

    _verified(client, sent_emails)
    monkeypatch.setattr(security, "verify_password",
                        lambda *_: pytest.fail("no debe calcular PBKDF2 con 1 MB"))
    r = client.post("/api/auth/login", json={"email": "ana@ejemplo.com", "password": "x" * 1_000_000})
    assert r.status_code == 401


def test_bloqueo_por_cuenta_desde_muchas_ip(db):
    import helpers

    user = "objetivo"
    for i in range(helpers.ACCOUNT_MAX_FAILED_ATTEMPTS):
        helpers.record_failed_login(user, f"10.0.0.{i}")
    # Una IP nueva también queda bloqueada para esta cuenta…
    assert helpers.get_lock_seconds(user, "10.9.9.9") > 0
    # …pero no otras cuentas.
    assert helpers.get_lock_seconds("otra", "10.9.9.9") == 0


def test_contador_de_fallos_por_cuenta(client, sent_emails):
    import helpers

    _verified(client, sent_emails)
    assert helpers.lockout_key("ANA@ejemplo.com") == helpers.lockout_key("ana@ejemplo.com") == "ana"
    assert helpers.lockout_key("Nadie@Ejemplo.com") == "nadie@ejemplo.com"


def test_auditoria_del_flujo(client, db, sent_emails):
    _verified(client, sent_emails)
    client.post("/api/auth/login", json={"email": "ana@ejemplo.com", "password": PASSWORD})
    actions = {r["accion"] for r in db.fetch_all("SELECT accion FROM audit_log")}
    assert {"account_register", "email_verify", "app_login"} <= actions
    # Ningún registro de auditoría guarda el código ni la contraseña.
    for row in db.fetch_all("SELECT detalle FROM audit_log"):
        assert PASSWORD not in (row["detalle"] or "")
        assert not re.search(r"\b\d{6}\b", row["detalle"] or "")


# --------------------------------------------------------------------------
# Migración de cuentas existentes
# --------------------------------------------------------------------------

def test_migracion_mantiene_habilitadas_las_cuentas_antiguas(db):
    from modules.identity.infrastructure import passwords as security

    db.execute("DROP TABLE identity.email_verifications")
    db.execute("DROP INDEX IF EXISTS identity.app_users_email_lower_key")
    db.execute("DROP INDEX IF EXISTS identity.app_users_username_lower_key")
    for column in ("email", "phone", "email_verified", "email_verified_at"):
        db.execute(f"ALTER TABLE identity.app_users DROP COLUMN {column}")
    db.execute("DELETE FROM public.schema_migrations WHERE version = '0004'")
    db.execute("INSERT INTO app_users (username, password_hash, rol) VALUES (?, ?, 'admin')",
               ("veterano", security.hash_password(PASSWORD)))

    db.init_db()

    row = db.fetch_one("SELECT * FROM app_users WHERE username = 'veterano'")
    assert row["email_verified"] == 1
    assert row["email"] is None
