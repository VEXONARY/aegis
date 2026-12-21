"""Cliente de la API transaccional de Brevo, probado sin red."""

from __future__ import annotations

import json

import httpx
import pytest

from shared.infrastructure import brevo as email_brevo


@pytest.fixture()
def brevo_env(monkeypatch):
    import shared.infrastructure.config as cfg

    monkeypatch.setenv("BREVO_API_KEY", "xkeysib-clave-de-prueba")
    monkeypatch.setenv("BREVO_API_URL", "https://api.brevo.com/v3")
    monkeypatch.setenv("EMAIL_SENDER_ADDRESS", "avisos@ejemplo.com")
    monkeypatch.setenv("EMAIL_SENDER_NAME", "Aegis")
    cfg._settings = None
    yield
    cfg._settings = None


def _transport(status: int, captured: list):
    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(status, json={"messageId": "<1@brevo>"} if status < 300 else {"code": "unauthorized", "message": "Key not found"})
    return httpx.MockTransport(handler)


def test_envia_con_cabecera_api_key_y_contenido(monkeypatch, brevo_env):
    captured: list[httpx.Request] = []
    monkeypatch.setattr(email_brevo, "_transport", _transport(201, captured))

    email_brevo.deliver("ana@ejemplo.com", "ana", "Asunto", "<p>Hola</p>", "Hola")

    request = captured[0]
    assert str(request.url) == "https://api.brevo.com/v3/smtp/email"
    assert request.headers["api-key"] == "xkeysib-clave-de-prueba"
    body = json.loads(request.content)
    assert body["sender"] == {"email": "avisos@ejemplo.com", "name": "Aegis"}
    assert body["to"] == [{"email": "ana@ejemplo.com", "name": "ana"}]
    assert body["subject"] == "Asunto"
    assert body["htmlContent"] == "<p>Hola</p>"
    assert body["textContent"] == "Hola"


def test_error_de_brevo_no_filtra_la_clave(monkeypatch, brevo_env):
    monkeypatch.setattr(email_brevo, "_transport", _transport(401, []))
    with pytest.raises(email_brevo.EmailDeliveryError) as error:
        email_brevo.deliver("ana@ejemplo.com", "ana", "Asunto", "<p>x</p>", "x")
    assert "401" in str(error.value)
    assert "xkeysib" not in str(error.value)


def test_fallo_de_red_es_error_de_envio(monkeypatch, brevo_env):
    def boom(request):
        raise httpx.ConnectError("sin red")
    monkeypatch.setattr(email_brevo, "_transport", httpx.MockTransport(boom))
    with pytest.raises(email_brevo.EmailDeliveryError):
        email_brevo.deliver("ana@ejemplo.com", "ana", "Asunto", "<p>x</p>", "x")


def test_sin_configurar_no_envia(monkeypatch, brevo_env):
    import shared.infrastructure.config as cfg

    monkeypatch.setenv("BREVO_API_KEY", "")
    cfg._settings = None
    with pytest.raises(email_brevo.EmailDeliveryError):
        email_brevo.deliver("ana@ejemplo.com", "ana", "Asunto", "<p>x</p>", "x")
