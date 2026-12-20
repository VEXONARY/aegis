"""Restablecer la contraseña con un código enviado por correo (Brevo simulado)."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

OLD_PASSWORD = "Contrasena-Antigua-123"
NEW_PASSWORD = "Contrasena-Nueva-456"
GENERIC = "Si hay una cuenta con ese correo, te enviamos un código para cambiar tu contraseña."


@pytest.fixture()
def client(db, sent_emails):
    from shared.presentation.app import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def user(db):
    from services.app_users import create_app_user

    return create_app_user("ana", OLD_PASSWORD, rol="admin", email="ana@ejemplo.com")


def _code(mail: dict) -> str:
    match = re.search(r"\b(\d{6})\b", mail["text"])
    assert match, "el correo debe incluir un código de 6 dígitos"
    return match.group(1)


def _wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


def _forgot(client, email="ana@ejemplo.com"):
    return client.post("/api/auth/forgot-password", json={"email": email})


def _reset(client, code, password=NEW_PASSWORD, email="ana@ejemplo.com"):
    return client.post("/api/auth/reset-password",
                       json={"email": email, "code": code, "password": password})


def _login(client, password, email="ana@ejemplo.com"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def _clear_cooldown(db):
    db.execute("UPDATE password_resets SET last_sent_at = last_sent_at - interval '2 minutes'")


def _clear_block(db):
    db.execute("DELETE FROM password_reset_requests")


# --------------------------------------------------------------------------
# Pedir el código
# --------------------------------------------------------------------------

def test_pedir_codigo_envia_correo(client, user, sent_emails):
    r = _forgot(client)
    assert r.status_code == 202
    assert r.json()["detail"] == GENERIC
    assert len(sent_emails) == 1
    mail = sent_emails[0]
    assert mail["to"] == "ana@ejemplo.com"
    code = _code(mail)
    assert code in mail["html"]
    assert code not in mail["subject"]
    assert "contraseña" in mail["subject"].lower()


def test_el_codigo_se_guarda_como_hash(client, db, user, sent_emails):
    _forgot(client)
    code = _code(sent_emails[0])
    row = db.fetch_one("SELECT code_hash FROM password_resets WHERE app_user_id = ?", (user,))
    assert row["code_hash"] != code
    assert code not in row["code_hash"]


@pytest.mark.parametrize("email", ["nadie@ejemplo.com", "ana", ""])
def test_respuesta_uniforme_sin_cuenta(client, user, sent_emails, email):
    r = _forgot(client, email)
    assert r.status_code == 202
    assert r.json()["detail"] == GENERIC
    assert sent_emails == []


def test_cuenta_sin_verificar_o_desactivada_no_recibe_codigo(client, db, sent_emails):
    from services.app_users import create_app_user

    create_app_user("pendiente", OLD_PASSWORD, rol="admin", email="p@ejemplo.com",
                    email_verified=False)
    inactive = create_app_user("baja", OLD_PASSWORD, rol="admin", email="b@ejemplo.com")
    db.execute("UPDATE app_users SET activo = 0 WHERE id = ?", (inactive,))
    assert _forgot(client, "p@ejemplo.com").status_code == 202
    assert _forgot(client, "b@ejemplo.com").status_code == 202
    assert sent_emails == []


def test_correo_sin_distinguir_mayusculas(client, user, sent_emails):
    _forgot(client, "  ANA@Ejemplo.com ")
    assert len(sent_emails) == 1


def test_espera_entre_envios_y_limite_diario(client, db, user, sent_emails):
    from modules.identity.application.use_cases import request_password_reset as password_reset
    from bootstrap.container import get_container
    from modules.identity.domain import codes

    def ask():
        # Directo al caso de uso: el límite por IP del endpoint cortaría antes.
        outcome, deliver = get_container().identity.request_password_reset.execute("ana@ejemplo.com")
        if deliver:
            deliver()
        return outcome

    assert ask() == password_reset.SENT
    assert ask() == password_reset.THROTTLED  # dentro de la espera
    assert len(sent_emails) == 1
    for _ in range(codes.MAX_SENDS_PER_WINDOW + 2):
        _clear_cooldown(db)
        _clear_block(db)
        ask()
    assert len(sent_emails) == codes.MAX_SENDS_PER_WINDOW


def test_fallo_de_brevo_no_revela_nada(client, user, monkeypatch):
    from shared.infrastructure import brevo as email_brevo

    def broken(*args, **kwargs):
        raise email_brevo.EmailDeliveryError("caído")

    monkeypatch.setattr(email_brevo, "deliver", broken)
    r = _forgot(client)
    assert r.status_code == 202
    assert r.json()["detail"] == GENERIC


# --------------------------------------------------------------------------
# Cambiar la contraseña con el código
# --------------------------------------------------------------------------

def test_restablecer_cambia_la_contrasena(client, user, sent_emails):
    _forgot(client)
    r = _reset(client, _code(sent_emails[0]))
    assert r.status_code == 200, r.text
    assert "access_token" not in r.json()
    assert _login(client, OLD_PASSWORD).status_code == 401
    assert _login(client, NEW_PASSWORD).status_code == 200


def test_avisa_por_correo_del_cambio(client, user, sent_emails):
    _forgot(client)
    _reset(client, _code(sent_emails[0]))
    assert len(sent_emails) == 2
    notice = sent_emails[1]
    assert notice["to"] == "ana@ejemplo.com"
    assert not re.search(r"\b\d{6}\b", notice["text"])
    assert NEW_PASSWORD not in notice["text"] + notice["html"]


def test_el_codigo_solo_sirve_una_vez(client, user, sent_emails):
    _forgot(client)
    code = _code(sent_emails[0])
    assert _reset(client, code).status_code == 200
    assert _reset(client, code, password="Otra-Contrasena-789").status_code == 400
    assert _login(client, NEW_PASSWORD).status_code == 200


def test_codigo_incorrecto(client, user, sent_emails):
    _forgot(client)
    r = _reset(client, _wrong(_code(sent_emails[0])))
    assert r.status_code == 400
    assert "código" in r.json()["detail"]
    assert _login(client, OLD_PASSWORD).status_code == 200


def test_intentos_limitados(client, user, sent_emails):
    from modules.identity.domain import codes

    _forgot(client)
    code = _code(sent_emails[0])
    for _ in range(codes.MAX_CODE_ATTEMPTS):
        assert _reset(client, _wrong(code)).status_code == 400
    # Agotados los intentos, ni el código correcto sirve.
    assert _reset(client, code).status_code == 400
    assert _login(client, OLD_PASSWORD).status_code == 200


def test_codigo_vencido(client, db, user, sent_emails):
    _forgot(client)
    code = _code(sent_emails[0])
    db.execute("UPDATE password_resets SET expires_at = ?",
               (datetime.now(timezone.utc) - timedelta(seconds=1),))
    assert _reset(client, code).status_code == 400


def test_pedir_otro_codigo_invalida_el_anterior(client, db, user, sent_emails):
    _forgot(client)
    first = _code(sent_emails[0])
    _clear_cooldown(db)
    _forgot(client)
    second = _code(sent_emails[1])
    if first != second:
        assert _reset(client, first).status_code == 400
    assert _reset(client, second).status_code == 200


def test_codigo_de_otra_cuenta_no_sirve(client, user, sent_emails):
    from services.app_users import create_app_user

    create_app_user("luis", OLD_PASSWORD, rol="admin", email="luis@ejemplo.com")
    _forgot(client, "luis@ejemplo.com")
    code = _code(sent_emails[0])
    assert _reset(client, code, email="ana@ejemplo.com").status_code == 400


@pytest.mark.parametrize("password", ["corta", "x" * 300])
def test_contrasena_nueva_no_valida_no_gasta_el_codigo(client, user, sent_emails, password):
    _forgot(client)
    code = _code(sent_emails[0])
    r = _reset(client, code, password=password)
    assert r.status_code == 400
    assert "contraseña" in r.json()["detail"]
    assert _reset(client, code).status_code == 200


def test_restablecer_cierra_todas_las_sesiones(client, user, sent_emails):
    session = _login(client, OLD_PASSWORD).json()
    _forgot(client)
    _reset(client, _code(sent_emails[0]))
    r = client.post("/api/auth/refresh", json={"refresh_token": session["refresh_token"]})
    assert r.status_code == 401


def test_restablecer_quita_el_bloqueo_por_intentos(client, user, sent_emails):
    from services import app_users

    for i in range(app_users.ACCOUNT_MAX_FAILED_ATTEMPTS):
        app_users.record_failed_login("ana", f"10.0.0.{i}")
    assert _login(client, OLD_PASSWORD).status_code == 401
    _forgot(client)
    _reset(client, _code(sent_emails[0]))
    assert _login(client, NEW_PASSWORD).status_code == 200


def test_auditoria_sin_secretos(client, db, user, sent_emails):
    _forgot(client)
    _reset(client, _code(sent_emails[0]))
    actions = {r["accion"] for r in db.fetch_all("SELECT accion FROM audit_log")}
    assert {"password_reset_request", "password_reset"} <= actions
    for row in db.fetch_all("SELECT detalle FROM audit_log"):
        assert NEW_PASSWORD not in (row["detalle"] or "")
        assert not re.search(r"\b\d{6}\b", row["detalle"] or "")


# --------------------------------------------------------------------------
# Comprobar el código antes de elegir la contraseña (paso 1 de la app)
# --------------------------------------------------------------------------

def _check(client, code, email="ana@ejemplo.com"):
    return client.post("/api/auth/verify-reset-code", json={"email": email, "code": code})


def test_comprobar_codigo_correcto_no_lo_gasta(client, user, sent_emails):
    _forgot(client)
    code = _code(sent_emails[0])
    r = _check(client, code)
    assert r.status_code == 200
    assert r.json()["ok"] is True
    # Sigue sirviendo para cambiar la contraseña, y la actual no cambió.
    assert _login(client, OLD_PASSWORD).status_code == 200
    assert _reset(client, code).status_code == 200


def test_comprobar_codigo_incorrecto(client, user, sent_emails):
    _forgot(client)
    r = _check(client, _wrong(_code(sent_emails[0])))
    assert r.status_code == 400
    assert "código" in r.json()["detail"]


@pytest.mark.parametrize("email", ["nadie@ejemplo.com", "ana", ""])
def test_comprobar_codigo_sin_cuenta(client, user, sent_emails, email):
    assert _check(client, "123456", email).status_code == 400


def test_comprobar_comparte_los_intentos_con_el_cambio(client, user, sent_emails):
    """Comprobar no da intentos extra: los fallos de los dos pasos se suman."""
    from modules.identity.domain import codes

    _forgot(client)
    code = _code(sent_emails[0])
    for i in range(codes.MAX_CODE_ATTEMPTS):
        bad = _check(client, _wrong(code)) if i % 2 else _reset(client, _wrong(code))
        assert bad.status_code == 400
    assert _check(client, code).status_code == 400
    assert _reset(client, code).status_code == 400


def test_comprobar_codigo_vencido(client, db, user, sent_emails):
    _forgot(client)
    code = _code(sent_emails[0])
    db.execute("UPDATE password_resets SET expires_at = ?",
               (datetime.now(timezone.utc) - timedelta(seconds=1),))
    assert _check(client, code).status_code == 400


def test_comprobar_no_envia_correos_ni_cierra_sesiones(client, user, sent_emails):
    session = _login(client, OLD_PASSWORD).json()
    _forgot(client)
    _check(client, _code(sent_emails[0]))
    assert len(sent_emails) == 1
    r = client.post("/api/auth/refresh", json={"refresh_token": session["refresh_token"]})
    assert r.status_code == 200


# --------------------------------------------------------------------------
# Bloqueo tras 3 peticiones de código (15 minutos)
# --------------------------------------------------------------------------

BLOCKED_TEXT = "Pediste 3 códigos seguidos"


def _ask(email="ana@ejemplo.com"):
    from bootstrap.container import get_container

    outcome, deliver = get_container().identity.request_password_reset.execute(email)
    if deliver:
        deliver()
    return outcome


def _age_block(db, minutes):
    db.execute(
        "UPDATE password_reset_requests SET window_started_at = window_started_at - make_interval(mins => ?), "
        "blocked_until = blocked_until - make_interval(mins => ?)",
        (minutes, minutes),
    )


def test_cuarta_peticion_queda_bloqueada(client, db, user, sent_emails):
    from modules.identity.domain import codes
    from shared.domain.errors import RateLimited

    for _ in range(codes.MAX_REQUESTS_BEFORE_BLOCK):
        _clear_cooldown(db)
        _ask()
    _clear_cooldown(db)
    with pytest.raises(RateLimited) as blocked:
        _ask()
    assert 14 * 60 < blocked.value.retry_after <= 15 * 60
    assert len(sent_emails) == codes.MAX_REQUESTS_BEFORE_BLOCK


def test_el_bloqueo_dura_15_minutos(client, db, user, sent_emails):
    from modules.identity.application.use_cases import request_password_reset as password_reset
    from shared.domain.errors import RateLimited

    for _ in range(3):
        _clear_cooldown(db)
        _ask()
    _age_block(db, 14)
    _clear_cooldown(db)
    with pytest.raises(RateLimited):
        _ask()
    _age_block(db, 2)
    _clear_cooldown(db)
    assert _ask() == password_reset.SENT


def test_peticiones_separadas_no_bloquean(client, db, user, sent_emails):
    from modules.identity.application.use_cases import request_password_reset as password_reset

    for _ in range(5):
        _clear_cooldown(db)
        _age_block(db, 16)  # la anterior fue hace más de 15 minutos
        assert _ask() == password_reset.SENT


def test_el_bloqueo_no_revela_si_la_cuenta_existe(client, db, user):
    from shared.domain.errors import RateLimited

    for email in ("ana@ejemplo.com", "nadie@ejemplo.com"):
        for _ in range(3):
            _clear_cooldown(db)
            _ask(email)
        with pytest.raises(RateLimited):
            _ask(email)


def test_el_bloqueo_guarda_el_correo_como_hash(client, db, user):
    _ask("nadie@ejemplo.com")
    rows = db.fetch_all("SELECT * FROM password_reset_requests")
    assert len(rows) == 1
    assert "nadie" not in str(dict(rows[0]))


def test_bloqueo_por_endpoint_responde_429(client, db, user, monkeypatch):
    from shared.presentation.rate_limit import limiter

    monkeypatch.setattr(limiter, "enabled", False)
    for _ in range(3):
        _clear_cooldown(db)
        assert _forgot(client).status_code == 202
    r = _forgot(client)
    assert r.status_code == 429
    assert r.json()["detail"].startswith(BLOCKED_TEXT)
    assert "15 minutos" in r.json()["detail"]
    assert int(r.headers["Retry-After"]) > 14 * 60
