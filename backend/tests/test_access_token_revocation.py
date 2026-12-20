"""Tests de revocación de access tokens (jti + blacklist) al logout."""

import pytest


def test_blacklist_revoca_y_detecta():
    from modules.identity.infrastructure.access_blacklist import AccessBlacklist

    bl = AccessBlacklist()
    assert bl.is_revoked("abc") is False
    bl.revoke("abc", exp=2_000_000_000)
    assert bl.is_revoked("abc") is True
    # jti sin revocar no se ve afectado.
    assert bl.is_revoked("def") is False
    # None nunca pasa por la lista.
    assert bl.is_revoked(None) is False


def test_blacklist_poda_expirados():
    from modules.identity.infrastructure.access_blacklist import AccessBlacklist

    bl = AccessBlacklist()
    import time

    old = int(time.time()) - 10
    bl.revoke("viejo", exp=old)
    assert bl.is_revoked("viejo") is True  # aún en la lista
    bl._last_prune = 0.0  # fuerza la siguiente poda
    assert bl.is_revoked("viejo") is False  # la poda lo descarta al consultar


def test_blacklist_no_se_vacia_al_llenarse():
    """Regresión: al alcanzar el límite se expulsa lo más próximo a expirar,
    pero el resto de las revocadas sigue invalidado (antes se limpiaba todo)."""
    import time

    from modules.identity.infrastructure.access_blacklist import AccessBlacklist

    bl = AccessBlacklist(max_size=5)
    now = int(time.time())
    for i in range(5):
        bl.revoke(f"jti{i}", now + 100 + i)

    # El sexto dispara la expulsión de la más próxima a expirar.
    bl.revoke("jti5", now + 500)
    assert not bl.is_revoked("jti0")          # expulsada (la que antes moría)
    for jti in ("jti1", "jti2", "jti3", "jti4", "jti5"):
        assert bl.is_revoked(jti) is True     # el resto sigue revocado
    assert len(bl._entries) <= bl._max_size


def test_jwt_lleva_jti(db):
    from modules.identity.infrastructure import jwt
    import helpers

    uid = helpers.create_app_user("u1", "LargaSegura-2026", rol="admin", email="u1@ejemplo.com")
    user = helpers.get_app_user_by_id(uid)
    token = jwt.create_token({"id": user["id"], "username": user["username"], "rol": user["rol"]})
    claims = jwt.decode_token(token)
    assert isinstance(claims.get("jti"), str) and len(claims["jti"]) > 8


def test_jwt_lleva_audiencia_y_se_valida(db):
    import pytest

    from modules.identity.infrastructure import jwt
    import helpers

    uid = helpers.create_app_user("u1", "LargaSegura-2026", rol="admin", email="u1@ejemplo.com")
    user = helpers.get_app_user_by_id(uid)
    token = jwt.create_token({"id": user["id"], "username": user["username"], "rol": user["rol"]})
    claims = jwt.decode_token(token)
    assert claims.get("aud") == "supabase-backups-api"

    # Mismo emisor y clave, pero sin aud: no debe validarse (una audiencia no
    # debe aceptar tokens firmados para otra aplicación por el mismo secreto).
    sin_aud = jwt._encode({k: v for k, v in claims.items() if k != "aud"})
    with pytest.raises(jwt.InvalidToken):
        jwt.decode_token(sin_aud)

    # Y con una audiencia distinta: tampoco.
    otra_aud = jwt._encode({**claims, "aud": "otra-app"})
    with pytest.raises(jwt.InvalidToken):
        jwt.decode_token(otra_aud)


def test_token_revocado_queda_invalido_en_deps(db):
    from fastapi.testclient import TestClient
    from shared.presentation.app import app
    from modules.identity.infrastructure import jwt
    from modules.identity.infrastructure.token_revocations_repository import (
        PostgresTokenRevocationRepository,
    )
    import helpers

    helpers.create_app_user("admin", "AdminPass-12345", rol="admin", email="admin@ejemplo.com")
    with TestClient(app) as c:
        tok = c.post("/api/auth/login", json={"email": "admin@ejemplo.com", "password": "AdminPass-12345"}).json()["access_token"]
        claims = jwt.decode_token(tok)
        assert c.get("/api/backups", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
        PostgresTokenRevocationRepository().revoke(claims["jti"], int(claims["exp"]))
        assert c.get("/api/backups", headers={"Authorization": f"Bearer {tok}"}).status_code == 401


def test_logout_revoca_access_token(db):
    from fastapi.testclient import TestClient
    from shared.presentation.app import app
    from modules.identity.infrastructure import jwt
    import helpers

    helpers.create_app_user("admin", "AdminPass-12345", rol="admin", email="admin@ejemplo.com")
    with TestClient(app) as c:
        resp = c.post("/api/auth/login", json={"email": "admin@ejemplo.com", "password": "AdminPass-12345"})
        tok = resp.json()["access_token"]
        assert c.post("/api/auth/logout", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
        # El mismo access token ya no sirve tras el logout.
        assert c.get("/api/backups", headers={"Authorization": f"Bearer {tok}"}).status_code == 401