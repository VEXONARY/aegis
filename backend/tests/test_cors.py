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
