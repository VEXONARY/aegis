"""El navegador puede enviar las cabeceras que usa la app."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _preflight(path: str, headers: str):
    from shared.presentation.app import app

    # Sin `with`: la comprobación previa de CORS no necesita arrancar la app ni la base.
    client = TestClient(app)
    return client.options(
        path,
        headers={
            "Origin": "http://localhost:8081",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": headers,
        },
    )


def test_preflight_permite_idempotency_key_al_pedir_copias():
    response = _preflight(
        "/api/projects/1/backup-jobs", "authorization,content-type,idempotency-key"
    )
    assert response.status_code == 200
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "idempotency-key" in allowed


def test_preflight_sigue_rechazando_cabeceras_no_usadas():
    response = _preflight("/api/projects", "x-cabecera-inventada")
    assert response.status_code == 400


def test_preflight_permite_red_privada_a_un_origen_permitido():
    """Una web pública (https://…expo.app) que llama a la API en una IP privada:
    Chrome añade Access-Control-Request-Private-Network a la comprobación previa."""
    from shared.presentation.app import app

    response = TestClient(app).options(
        "/api/auth/login",
        headers={
            "Origin": "http://localhost:8081",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
            "Access-Control-Request-Private-Network": "true",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-private-network"] == "true"


def test_origen_comodin_para_desarrollo(monkeypatch):
    """CORS_ALLOWED_ORIGINS=* (solo en desarrollo) acepta cualquier origen."""
    from shared.infrastructure import config
    from shared.presentation.app import create_app

    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "*")
    monkeypatch.setattr(config, "_settings", None)
    response = TestClient(create_app()).options(
        "/api/auth/login",
        headers={
            "Origin": "https://cualquiera.on.expo.app",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "*"


def test_preflight_permite_patch_para_editar_el_perfil():
    from shared.presentation.app import app

    response = TestClient(app).options(
        "/api/auth/profile",
        headers={
            "Origin": "http://localhost:8081",
            "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert response.status_code == 200
    assert "PATCH" in response.headers["access-control-allow-methods"]
