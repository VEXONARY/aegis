"""Reglas de dependencia entre capas (solo las capas nuevas; los paquetes
viejos `api/`, `core/`, `services/` y `backup/` no se vigilan todavía)."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
STDLIB = set(sys.stdlib_module_names)


def _importados(archivo: Path) -> set[str]:
    """Paquetes de primer nivel que importa el archivo (los relativos se ignoran)."""
    arbol = ast.parse(archivo.read_text(encoding="utf-8"), filename=str(archivo))
    nombres: set[str] = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            nombres.update(alias.name.split(".")[0] for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.level == 0 and nodo.module:
            nombres.add(nodo.module.split(".")[0])
    return nombres


def _archivos(capa: str):
    carpeta = BACKEND / capa
    return sorted(carpeta.rglob("*.py")) if carpeta.is_dir() else []


def _violaciones() -> list[str]:
    fallos: list[str] = []

    def comprobar(capa: str, prohibido, motivo: str, omitir: frozenset[str] = frozenset()):
        for archivo in _archivos(capa):
            if archivo.name in omitir:
                continue
            for nombre in sorted(_importados(archivo)):
                if prohibido(nombre):
                    fallos.append(f"{archivo.relative_to(BACKEND)}: importa {nombre} ({motivo})")

    comprobar("domain", lambda n: n not in STDLIB and n != "domain",
              "domain solo importa stdlib y domain")
    comprobar(
        "application",
        lambda n: n in {"infrastructure", "presentation", "bootstrap", "fastapi", "psycopg"},
        "application no depende de infraestructura ni de frameworks",
    )
    comprobar("infrastructure", lambda n: n == "presentation",
              "infrastructure no depende de presentation")
    comprobar("presentation", lambda n: n == "bootstrap",
              "solo dependencies.py puede importar bootstrap",
              omitir=frozenset({"dependencies.py"}))
    return fallos


def test_dependencias_entre_capas():
    assert _violaciones() == []
