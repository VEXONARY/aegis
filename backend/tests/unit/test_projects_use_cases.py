"""Reglas y casos de uso de proyectos con repositorio y proveedores en memoria."""

from __future__ import annotations

import pytest

# El módulo se importa con alias: pytest intentaría recoger la clase
# `TestConnection` como si fuera una clase de pruebas.
from modules.projects.application.use_cases import test_connection as probar_conexion
from modules.projects.application.use_cases.list_projects import ListProjects
from modules.projects.application.use_cases.resolve_connection import ResolveConnection
from modules.projects.domain import rules
from modules.projects.domain.entities import ConnectionTest, Project
from shared.domain.errors import Forbidden, InvalidInput, RateLimited


def _project(project_id, activo=True, provider="postgres", owner_user_id=1, runner="server"):
    return Project(
        id=project_id, slug=f"p{project_id}", nombre=f"P{project_id}", provider=provider,
        account_id=1, account_nombre="A", project_ref="", schedule=None, backup_options={},
        activo=activo, owner_user_id=owner_user_id, created_at="2026-12-20",
        connection_masked="postgresql://u:••••@h/db", connection_info={},
        ultimo_backup=None, ultimo_tamano=None,
        runner=runner,
    )


class FakeProjectRepository:
    def __init__(self, projects=(), connections=None):
        self.projects = list(projects)
        self.connections = connections or {}
        self.list_calls = []
        self.connection_calls = []

    def get(self, project_id, owner_user_id=None):
        return next((p for p in self.projects if p.id == project_id
                     and (owner_user_id is None or p.owner_user_id == owner_user_id)), None)

    def list(self, only_active=True, provider=None, owner_user_id=None):
        self.list_calls.append((only_active, provider, owner_user_id))
        return [p for p in self.projects
                if (not only_active or p.activo)
                and (provider is None or p.provider == provider)
                and (owner_user_id is None or p.owner_user_id == owner_user_id)]

    def get_connection(self, project_id, owner_user_id=None):
        self.connection_calls.append((project_id, owner_user_id))
        project = self.get(project_id, owner_user_id)
        return None if project is None else self.connections.get(project_id)


class FakeLimiter:
    def __init__(self, allowed):
        self.allowed = allowed
        self.calls = []

    def allow(self, user_id):
        self.calls.append(user_id)
        return self.allowed


class FakeGateway:
    def __init__(self):
        self.tested = []

    def build_dsn(self, *, host, port, dbname, username, password, sslmode):
        auth = f"{username}:{password}@" if password else (f"{username}@" if username else "")
        return f"postgresql://{auth}{host}:{port}/{dbname}"

    def stored_password(self, dsn):
        return dsn.split(":")[2].split("@")[0] if "@" in dsn else None

    def test_connection(self, provider, dsn, timeout=None):
        self.tested.append((provider, dsn, timeout))
        return ConnectionTest(ok=True, detalle="ok")


ADMIN = {"id": 1, "username": "admin", "rol": "admin"}
USUARIO = {"id": 2, "username": "user", "rol": "user"}


# --------------------------------------------------------------------------
# Reglas puras
# --------------------------------------------------------------------------

def test_slug_y_parametros_libpq_prohibidos():
    # Mismos casos que test_slug_schedule.py
    assert rules.slugify("Proyecto Múevo") == "proyecto-muevo"
    assert rules.slugify("  Mi   DB  ") == "mi-db"
    assert rules.slugify("Café para dos") == "cafe-para-dos"
    assert rules.slugify("") == ""
    assert rules.MAX_SLUG_LENGTH == 63
    assert rules.PROVIDERS == ("supabase", "postgres")

    # Conexiones: marcador de Supabase, esquema, host y lista blanca libpq.
    with pytest.raises(InvalidInput, match=r"YOUR-PASSWORD"):
        rules.require_real_connection("postgresql://postgres.ref:[YOUR-PASSWORD]@h:5432/postgres")
    with pytest.raises(InvalidInput, match=r"postgresql://"):
        rules.require_real_connection("mysql://u:p@h/db")
    with pytest.raises(InvalidInput, match=r"host"):
        rules.require_real_connection("postgresql://")
    with pytest.raises(InvalidInput, match=r"options"):
        rules.require_real_connection("postgresql://u:p@h/db?options=-csearch_path%3Devil")
    with pytest.raises(InvalidInput, match=r"host, port"):
        rules.require_real_connection("postgresql://u:p@h/db?port=1&host=10.0.0.5")
    rules.require_real_connection("postgresql://u:p@h/db?sslmode=require&connect_timeout=5")
    stripped = rules.without_connection_password(
        "postgresql://alice:secret@db.example.com:5432/app?sslmode=verify-full"
    )
    assert stripped == "postgresql://alice@db.example.com:5432/app?sslmode=verify-full"
    assert not rules.connection_has_password(stripped)
    assert rules.LIBPQ_ALLOWED_PARAMS == frozenset({
        "sslmode", "sslrootcert", "sslcert", "sslkey",
        "connect_timeout", "application_name", "target_session_attrs",
        "gssencmode", "channel_binding", "keepalives", "keepalives_idle",
    })

    # Proveedor y opciones de backup.
    assert rules.validate_provider(" Postgres ") == "postgres"
    with pytest.raises(InvalidInput, match=r"Proveedor inválido"):
        rules.validate_provider("mysql")
    assert rules.validate_backup_options(None, "postgres") == {"no_owner": True, "no_privileges": True}
    assert rules.validate_backup_options(None, "supabase") == {}
    with pytest.raises(InvalidInput, match=r"desconocida"):
        rules.validate_backup_options({"clean": True}, "postgres")

    # Cron: 5 campos y validación delegada en el puerto.
    def check(expr):
        if expr.startswith("61"):
            raise ValueError("minuto fuera de rango")

    assert rules.validate_schedule(None, check) is None
    assert rules.validate_schedule("", check) is None
    assert rules.validate_schedule("30 3 * * *", check) == "30 3 * * *"
    with pytest.raises(InvalidInput, match=r"5 campos"):
        rules.validate_schedule("30 3 * *", check)
    with pytest.raises(InvalidInput, match=r"Expresión cron inválida: minuto fuera de rango"):
        rules.validate_schedule("61 25 * * *", check)


# --------------------------------------------------------------------------
# Casos de uso
# --------------------------------------------------------------------------

def test_listar_eliminados_sin_admin_da_forbidden():
    repo = FakeProjectRepository([_project(1), _project(2, activo=False)])
    listar = ListProjects(repo)

    for estado in ("eliminados", "todos"):
        with pytest.raises(Forbidden, match="Solo los administradores pueden ver proyectos desactivados."):
            listar.execute(USUARIO, estado, None)
    assert repo.list_calls == []

    assert [p.id for p in listar.execute(ADMIN, "eliminados", None)] == [2]
    assert [p.id for p in listar.execute(ADMIN, "todos", None)] == [1, 2]
    assert [p.id for p in listar.execute(ADMIN, "activos", "postgres")] == [1]
    assert repo.list_calls[-1] == (True, "postgres", 1)


def test_probar_conexion_supera_limite_da_rate_limited():
    repo = FakeProjectRepository()
    gateway = FakeGateway()
    limiter = FakeLimiter(allowed=False)
    probar = probar_conexion.TestConnection(limiter, ResolveConnection(repo, gateway), gateway)

    with pytest.raises(RateLimited, match="Probaste muchas conexiones seguidas") as exc:
        probar.execute(ADMIN, {"connection": "postgresql://u:p@h:5432/db"})
    assert exc.value.retry_after is None
    assert limiter.calls == [1]
    assert gateway.tested == []

    limiter.allowed = True
    result = probar.execute(ADMIN, {"connection": "postgresql://u:p@h:5432/db"})
    assert result.ok is True
    assert gateway.tested == [("postgres", "postgresql://u:p@h:5432/db", None)]


def test_probar_conexion_sin_password_usa_la_guardada_del_propio_proyecto():
    repo = FakeProjectRepository(
        [_project(7, owner_user_id=1), _project(8, owner_user_id=99)],
        connections={7: "postgresql://alice:guardada@old:5432/db",
                     8: "postgresql://alice:ajena@old:5432/db"},
    )
    gateway = FakeGateway()
    probar = probar_conexion.TestConnection(FakeLimiter(True), ResolveConnection(repo, gateway), gateway)
    fields = {"host": "new", "port": 5432, "maintenance_db": "db", "username": "alice", "password": ""}

    probar.execute(ADMIN, {"project_id": "7", "connection_fields": fields})
    probar.execute(ADMIN, {"project_id": 8, "connection_fields": fields})

    assert gateway.tested[0][1] == "postgresql://alice:guardada@new:5432/db"
    # El proyecto de otro propietario no aporta su contraseña.
    assert gateway.tested[1][1] == "postgresql://alice@new:5432/db"


def test_actualizar_a_device_no_lee_password_guardada_en_el_servidor():
    repo = FakeProjectRepository(
        [_project(7, owner_user_id=1)],
        connections={7: "postgresql://alice:guardada@old:5432/db"},
    )
    resolver = ResolveConnection(repo, FakeGateway())

    connection = resolver.execute(
        {
            "runner": "device",
            "connection_fields": {
                "host": "new",
                "port": 5432,
                "maintenance_db": "db",
                "username": "alice",
                "password": "",
            },
        },
        owner_user_id=1,
        project_id=7,
        allow_empty=True,
    )

    assert connection == "postgresql://alice@new:5432/db"
    assert repo.connection_calls == []


def test_probar_conexion_device_no_llama_al_gateway():
    repo = FakeProjectRepository([_project(7, runner="device")])
    gateway = FakeGateway()
    probar = probar_conexion.TestConnection(
        FakeLimiter(True), ResolveConnection(repo, gateway), gateway, repo
    )

    with pytest.raises(InvalidInput, match="dispositivo Android"):
        probar.execute(ADMIN, {"project_id": 7, "connection": "postgresql://u:p@192.168.1.5/db"})
    with pytest.raises(InvalidInput, match="dispositivo Android"):
        probar.execute(ADMIN, {"runner": "device", "connection": "postgresql://u:p@192.168.1.5/db"})
    assert gateway.tested == []


def test_importar_sin_respuesta_de_supabase_da_bad_gateway():
    from modules.projects.application.use_cases.fetch_importable import FetchImportable
    from shared.domain.errors import BadGateway

    class GatewaySupabase(FakeGateway):
        def __init__(self, error=None):
            super().__init__()
            self.error = error

        def list_supabase_projects(self, pat):
            if self.error is not None:
                raise self.error
            return [{"ref": "ya"}, {"ref": "nuevo"}]

    project = Project(**{**{f: getattr(_project(1), f) for f in Project.__slots__}, "project_ref": "ya"})
    repo = FakeProjectRepository([project])

    with pytest.raises(InvalidInput, match="Debes ingresar un PAT."):
        FetchImportable(repo, GatewaySupabase()).execute(1, "")
    with pytest.raises(BadGateway, match="No se pudo consultar a Supabase. Inténtalo de nuevo.") as exc:
        FetchImportable(repo, GatewaySupabase(RuntimeError("tls 10.0.0.1"))).execute(1, "sbp")
    assert "10.0.0.1" not in exc.value.message
    with pytest.raises(InvalidInput, match="PAT"):
        FetchImportable(repo, GatewaySupabase(InvalidInput("El token (PAT) no es válido."))).execute(1, "sbp")

    assert FetchImportable(repo, GatewaySupabase()).execute(1, "sbp") == ([{"ref": "nuevo"}], 1)
