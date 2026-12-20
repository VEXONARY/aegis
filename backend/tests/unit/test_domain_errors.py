"""Los errores de dominio se traducen a respuestas HTTP con el cuerpo esperado."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from shared.domain import errors as dominio
from shared.presentation.errors import STATUS_BY_ERROR, register_error_handlers

SUBCLASES = [
    dominio.InvalidInput,
    dominio.Unauthorized,
    dominio.Forbidden,
    dominio.NotFound,
    dominio.Conflict,
    dominio.RateLimited,
    dominio.BadGateway,
    dominio.Unavailable,
]


def _app() -> FastAPI:
    app = FastAPI()
    register_error_handlers(app)

    for clase in SUBCLASES:
        def lanzar(clase=clase):
            raise clase("fallo de prueba")

        app.add_api_route(f"/simple/{clase.__name__}", lanzar, methods=["GET"])

    @app.get("/extra")
    def con_extra():
        raise dominio.Unauthorized("Código incorrecto.", extra={"totp_required": True})

    @app.get("/espera")
    def con_espera():
        raise dominio.RateLimited("Espera.", retry_after=900)

    @app.get("/subclase")
    def subclase_propia():
        raise ProyectoBloqueado("Proyecto bloqueado.")

    @app.get("/base")
    def base_pelada():
        raise dominio.DomainError("Algo no cuadra.")

    return app


class ProyectoBloqueado(dominio.Conflict):
    """Subclase sin entrada en STATUS_BY_ERROR: hereda el estado de Conflict."""


def test_estados_por_error_son_los_acordados():
    assert STATUS_BY_ERROR == {
        dominio.InvalidInput: 400,
        dominio.Unauthorized: 401,
        dominio.Forbidden: 403,
        dominio.NotFound: 404,
        dominio.Conflict: 409,
        dominio.RateLimited: 429,
        dominio.BadGateway: 502,
        dominio.Unavailable: 503,
    }


def test_atributos_por_defecto():
    error = dominio.DomainError("hola")
    assert (error.message, error.extra, error.retry_after) == ("hola", {}, None)
    assert str(error) == "hola"


@pytest.mark.parametrize("clase", SUBCLASES)
def test_handler_traduce_cada_error(clase):
    r = TestClient(_app()).get(f"/simple/{clase.__name__}")
    assert r.status_code == STATUS_BY_ERROR[clase]
    assert r.json() == {"detail": "fallo de prueba"}
    assert "Retry-After" not in r.headers


def test_handler_mezcla_extra_en_el_cuerpo():
    r = TestClient(_app()).get("/extra")
    assert r.status_code == 401
    assert r.json() == {"detail": "Código incorrecto.", "totp_required": True}


def test_handler_anade_retry_after():
    r = TestClient(_app()).get("/espera")
    assert r.status_code == 429
    assert r.headers["Retry-After"] == "900"


def test_subclase_sin_entrada_usa_el_estado_de_su_ancestro():
    r = TestClient(_app()).get("/subclase")
    assert r.status_code == 409
    assert r.json() == {"detail": "Proyecto bloqueado."}


def test_domain_error_pelado_responde_400():
    r = TestClient(_app()).get("/base")
    assert r.status_code == 400
    assert r.json() == {"detail": "Algo no cuadra."}
