"""Reglas de dependencia de la arquitectura modular por dominio (estilo NestJS).

Estructura vigilada:

    shared/                  lo transversal (sin dominio de negocio)
    modules/<m>/             un módulo por dominio
        <m>_module.py        composición: imports, providers, exports y router
        domain/              entidades y reglas puras
        application/         puertos y casos de uso
        infrastructure/      repositorios y adaptadores propios
        presentation/        controller (APIRouter) y presenters
    app_module.py            compone los módulos (solo lo importan main.py,
                             shared/presentation/dependencies.py y las pruebas)
    main.py                  punto de entrada

`main.py` y `app_module.py` solo usan de `modules.*` los archivos de módulo
(`<m>_module.py`); lo demás lo piden a los módulos ya compuestos.

"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
STDLIB = set(sys.stdlib_module_names)
CAPAS = ("domain", "application", "infrastructure", "presentation")

# Excepciones explícitas a «nadie importa app_module»: el punto de entrada y
# el proveedor de `Depends` de las rutas (las pruebas no se recorren).
PUEDEN_IMPORTAR_APP_MODULE = frozenset({"main.py", "shared/presentation/dependencies.py"})


# --- Lectura de imports ------------------------------------------------------

def _es_modulo(nombre: str) -> bool:
    ruta = BACKEND.joinpath(*nombre.split("."))
    return ruta.with_suffix(".py").is_file() or (ruta / "__init__.py").is_file()


def _importados(archivo: Path) -> set[str]:
    """Nombres con puntos de lo que importa el archivo. En `from a.b import c`
    se toma `a.b.c` si `c` es un submódulo y `a.b` si es un nombre. Los imports
    relativos se devuelven como `.relativo` para marcarlos como violación."""
    arbol = ast.parse(archivo.read_text(encoding="utf-8"), filename=str(archivo))
    nombres: set[str] = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            nombres.update(alias.name for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom):
            if nodo.level:
                nombres.add(".relativo")
                continue
            for alias in nodo.names:
                completo = f"{nodo.module}.{alias.name}"
                nombres.add(completo if _es_modulo(completo) else nodo.module)
    return nombres


def _bajo(nombre: str, prefijo: str) -> bool:
    return nombre == prefijo or nombre.startswith(prefijo + ".")


def _py(carpeta: Path) -> list[Path]:
    return sorted(carpeta.rglob("*.py")) if carpeta.is_dir() else []


def _rel(archivo: Path) -> str:
    return archivo.relative_to(BACKEND).as_posix()


def _modulos() -> list[str]:
    carpeta = BACKEND / "modules"
    if not carpeta.is_dir():
        return []
    return sorted(p.name for p in carpeta.iterdir() if p.is_dir() and p.name != "__pycache__")


# --- Clasificación de un import ----------------------------------------------

def _es_stdlib(nombre: str) -> bool:
    return nombre.split(".")[0] in STDLIB


def _modulo_y_capa(nombre: str) -> tuple[str, str] | None:
    """`modules.accounts.application.ports` → ("accounts", "application");
    `modules.accounts.accounts_module` → ("accounts", "module")."""
    partes = nombre.split(".")
    if partes[0] != "modules" or len(partes) < 2:
        return None
    if len(partes) == 2:
        return partes[1], "paquete"
    capa = partes[2]
    if capa == f"{partes[1]}_module":
        return partes[1], "module"
    return partes[1], capa


# --- Reglas ------------------------------------------------------------------

def _reglas_shared(fallos: list[str]) -> None:
    for archivo in _py(BACKEND / "shared"):
        rel = _rel(archivo)
        capa = rel.split("/")[1] if rel.count("/") >= 2 else "raiz"
        for nombre in sorted(_importados(archivo)):
            if nombre == ".relativo":
                fallos.append(f"{rel}: usa imports relativos")
            elif _bajo(nombre, "modules"):
                fallos.append(f"{rel}: importa {nombre} (shared no importa ningún módulo)")
            elif _bajo(nombre, "app_module") and rel not in PUEDEN_IMPORTAR_APP_MODULE:
                fallos.append(f"{rel}: importa {nombre} (solo dependencies.py importa app_module)")
            elif capa == "domain" and not (_es_stdlib(nombre) or _bajo(nombre, "shared.domain")):
                fallos.append(f"{rel}: importa {nombre} (shared.domain solo usa stdlib)")
            elif capa == "application" and not (
                _es_stdlib(nombre) or _bajo(nombre, "shared.domain")
                or _bajo(nombre, "shared.application")
            ):
                fallos.append(f"{rel}: importa {nombre} (shared.application solo usa stdlib "
                              "y shared.domain)")
            elif capa == "infrastructure" and _bajo(nombre, "shared.presentation"):
                fallos.append(f"{rel}: importa {nombre} (infrastructure no depende de presentation)")


def _permitido_en_capa(propio: str, capa: str, nombre: str) -> str | None:
    """Motivo si `nombre` no se puede importar desde `modules/<propio>/<capa>`."""
    if nombre == ".relativo":
        return "usa imports relativos"
    if _bajo(nombre, "app_module"):
        return "solo main.py y dependencies.py importan app_module"
    destino = _modulo_y_capa(nombre)

    if capa == "domain":
        if _es_stdlib(nombre) or _bajo(nombre, "shared.domain"):
            return None
        if destino and destino[1] == "domain":
            return None
        return "domain solo importa stdlib, shared.domain y domain"

    if capa == "application":
        if _es_stdlib(nombre) or _bajo(nombre, "shared.domain") or _bajo(nombre, "shared.application"):
            return None
        if destino and destino[1] in ("domain", "application"):
            return None
        return ("application solo importa stdlib, shared.domain, shared.application "
                "y domain/application de los módulos")

    # infrastructure, presentation y el archivo de módulo
    if destino:
        otro, capa_destino = destino
        if otro != propio:
            if capa_destino in ("domain", "application"):
                return None
            if capa_destino == "module" and capa == "module":
                return None
            return f"de otro módulo solo se usan domain y application (no {capa_destino})"
        if capa == "infrastructure" and capa_destino == "presentation":
            return "infrastructure no depende de presentation"
        if capa == "presentation" and capa_destino == "infrastructure":
            return "presentation usa los casos de uso, no la infraestructura de su módulo"
        if capa_destino == "module" and capa != "module":
            return "el archivo de módulo solo lo importan app_module y otros archivos de módulo"
    if capa == "infrastructure" and _bajo(nombre, "shared.presentation"):
        return "infrastructure no depende de presentation"
    return None


def _reglas_modulos(fallos: list[str]) -> None:
    for propio in _modulos():
        raiz = BACKEND / "modules" / propio
        for archivo in _py(raiz):
            rel = _rel(archivo)
            partes = rel.split("/")
            if len(partes) == 3:
                capa = "module" if partes[2] == f"{propio}_module.py" else "raiz"
            else:
                capa = partes[2]
            if capa == "raiz":
                if partes[2] != "__init__.py":
                    fallos.append(f"{rel}: en la raíz del módulo solo va {propio}_module.py")
                continue
            if capa not in CAPAS and capa != "module":
                fallos.append(f"{rel}: capa desconocida «{capa}»")
                continue
            for nombre in sorted(_importados(archivo)):
                motivo = _permitido_en_capa(propio, capa, nombre)
                if motivo:
                    fallos.append(f"{rel}: importa {nombre} ({motivo})")


def _reglas_app_module(fallos: list[str]) -> None:
    for archivo in sorted(BACKEND.rglob("*.py")):
        rel = _rel(archivo)
        if rel.startswith(("tests/", "shared/", "modules/", ".venv/", "venv/")):
            continue  # shared y modules se revisan arriba; las pruebas pueden importarlo
        if rel in PUEDEN_IMPORTAR_APP_MODULE or rel == "app_module.py":
            continue
        for nombre in _importados(archivo):
            if _bajo(nombre, "app_module"):
                fallos.append(f"{rel}: importa app_module (solo main.py y dependencies.py)")


def _prohibido_en_composicion(nombre: str) -> bool:
    destino = _modulo_y_capa(nombre)
    return destino is not None and destino[1] != "module"


def _reglas_composicion(fallos: list[str]) -> None:
    """`main.py` y `app_module.py` solo importan de `modules.*` los archivos
    de módulo: nunca su infrastructure, presentation ni casos de uso sueltos."""
    for rel in ("main.py", "app_module.py"):
        archivo = BACKEND / rel
        if not archivo.is_file():
            continue
        for nombre in sorted(_importados(archivo)):
            if _prohibido_en_composicion(nombre):
                fallos.append(f"{rel}: importa {nombre} (de modules.* solo los <m>_module)")


def _violaciones() -> list[str]:
    fallos: list[str] = []
    _reglas_shared(fallos)
    _reglas_modulos(fallos)
    _reglas_app_module(fallos)
    _reglas_composicion(fallos)
    return fallos


# --- Pruebas -----------------------------------------------------------------

def test_dependencias_entre_capas_y_modulos():
    assert _violaciones() == []


def test_cada_capa_vigilada_tiene_codigo():
    """Una carpeta de capa vacía (solo `__init__.py`) haría pasar las reglas
    sin vigilar nada."""
    carpetas = [BACKEND / "shared" / capa for capa in CAPAS]
    for modulo in _modulos():
        carpetas += [BACKEND / "modules" / modulo / capa for capa in CAPAS]
    vacias = [
        _rel(c) for c in carpetas
        if c.is_dir() and not [p for p in _py(c) if p.name != "__init__.py"]
    ]
    assert vacias == []


def test_las_reglas_detectan_una_violacion():
    """La prueba de reglas no es trivial: un import de la infraestructura de
    otro módulo se marca."""
    motivo = _permitido_en_capa("projects", "application",
                                "modules.accounts.infrastructure.accounts_repository")
    assert motivo is not None
    motivo = _permitido_en_capa("projects", "presentation",
                                "modules.accounts.infrastructure.accounts_repository")
    assert motivo is not None
    assert _permitido_en_capa("projects", "module", "modules.accounts.accounts_module") is None
    assert _permitido_en_capa("projects", "presentation", "modules.accounts.accounts_module")
    # presentation no usa la infraestructura de su propio módulo.
    assert _permitido_en_capa("projects", "presentation",
                              "modules.projects.infrastructure.projects_repository")
    assert _permitido_en_capa("projects", "module",
                              "modules.projects.infrastructure.projects_repository") is None


def test_no_quedan_capas_globales():
    """Las capas globales del paso intermedio no vuelven a aparecer: todo vive
    en `shared/` o en `modules/<dominio>/`."""
    globales = ("domain", "application", "infrastructure", "presentation", "bootstrap")
    assert [c for c in globales if (BACKEND / c).exists()] == []


def test_no_vuelven_los_paquetes_legados():
    """Los paquetes de antes de la arquitectura modular no reaparecen, ni como
    carpeta ni como import."""
    legados = ("services", "backup", "core", "api")
    assert [p for p in legados if (BACKEND / p).exists()] == []
    usos = []
    for archivo in sorted(BACKEND.rglob("*.py")):
        rel = _rel(archivo)
        if rel.startswith((".venv/", "venv/")):
            continue
        for nombre in _importados(archivo):
            if nombre.split(".")[0] in legados:
                usos.append(f"{rel}: importa {nombre}")
    assert usos == []



def test_composicion_solo_importa_archivos_de_modulo():
    """La regla de `main.py`/`app_module.py` marca la infraestructura y la
    presentación de un módulo, pero no su archivo de módulo ni `shared`."""
    assert _prohibido_en_composicion("modules.backups.infrastructure.requested_jobs")
    assert _prohibido_en_composicion("modules.projects.presentation.controller")
    assert not _prohibido_en_composicion("modules.backups.backups_module")
    assert not _prohibido_en_composicion("shared.infrastructure.database")
