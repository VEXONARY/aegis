"""Contrato de rutas: la API no pierde ni cambia rutas al mover código de capa.

Los códigos de estado se fijan en las demás pruebas; aquí se vigila el
conjunto `[método, ruta]`. Para regenerar el snapshot de forma deliberada:
`UPDATE_SNAPSHOT=1 pytest tests/test_openapi_contract.py`.
"""

from __future__ import annotations

import json
import os
from pathlib import Path


SNAPSHOT = Path(__file__).parent / "snapshots" / "openapi_paths.json"
DOCS = {"/api/docs", "/api/redoc", "/api/openapi.json", "/api/docs/oauth2-redirect"}


def _rutas_actuales() -> list[list[str]]:
    from shared.presentation.app import create_app

    # Se lee el esquema OpenAPI y no `app.routes`: FastAPI incluye los
    # routers de forma diferida y `routes` no los expande.
    paths = create_app().openapi()["paths"]
    pares = {
        (method.upper(), path)
        for path, operaciones in paths.items()
        if path not in DOCS
        for method in operaciones
        if method.upper() != "HEAD"
    }
    return [list(par) for par in sorted(pares, key=lambda par: (par[1], par[0]))]


def test_rutas_iguales_a_snapshot():
    actuales = _rutas_actuales()
    if os.environ.get("UPDATE_SNAPSHOT") == "1":
        SNAPSHOT.write_text("[\n" + ",\n".join("  " + json.dumps(par) for par in actuales) + "\n]\n", encoding="utf-8")
        return
    esperadas = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert actuales == esperadas
