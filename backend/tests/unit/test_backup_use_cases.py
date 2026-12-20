"""Casos de uso de backups con repositorios y proyectos en memoria."""

from __future__ import annotations

import pytest

from modules.backups.application.use_cases.enqueue_backup import EnqueueBackup
from modules.backups.application.use_cases.purge_retention import PurgeRetention
from modules.backups.application.use_cases.run_requested_jobs import RunNextRequestedJob
from modules.backups.application.use_cases.run_scheduled_backup import RunScheduledBackup
from modules.backups.domain.entities import BackupJob, BackupResult
from modules.projects.domain.entities import BackupTarget, Project
from shared.domain.errors import Conflict, InvalidInput, NotFound

ADMIN = {"id": 1, "username": "admin", "rol": "admin"}


def _project(project_id=7, activo=True):
    return Project(
        id=project_id, slug="ventas", nombre="Ventas", provider="postgres",
        account_id=1, account_nombre="A", project_ref="", schedule=None, backup_options={},
        activo=activo, owner_user_id=1, created_at="2026-12-20",
        connection_masked="postgresql://u:••••@h/db", connection_info={},
        ultimo_backup=None, ultimo_tamano=None,
    )


class FakeGetProject:
    def __init__(self, project=None):
        self.project = project

    def execute(self, user, project_id):
        if self.project is None or self.project.id != project_id:
            raise NotFound("Proyecto no encontrado.")
        return self.project


class FakeJobs:
    def __init__(self, conflict=False):
        self.created = []
        self.conflict = conflict

    def create(self, project_id, requested_by, idempotency_key):
        if self.conflict:
            raise Conflict("La clave idempotente ya se usó para otro proyecto.")
        self.created.append((project_id, requested_by, idempotency_key))
        return BackupJob(
            id="j1", project_id=project_id, requested_by=requested_by,
            idempotency_key=idempotency_key, status="queued", created_at="2026-12-20",
            started_at=None, finished_at=None, history_id=None, detail=None,
        )


class FakeLog:
    def __init__(self):
        self.calls = []

    def execute(self, accion, resultado, **kwargs):
        self.calls.append((accion, resultado, kwargs))


def _enqueue(project=None, jobs=None, log=None):
    return EnqueueBackup(FakeGetProject(project), jobs or FakeJobs(), log or FakeLog())


@pytest.mark.parametrize("key", [None, "", "   ", "x" * 201])
def test_encolar_sin_idempotency_key_da_invalid(key):
    jobs = FakeJobs()
    with pytest.raises(InvalidInput) as error:
        _enqueue(_project(), jobs).execute(ADMIN, 7, key)
    assert error.value.message == "Envía una cabecera Idempotency-Key válida."
    assert jobs.created == []


def test_encolar_proyecto_inactivo_da_not_found():
    with pytest.raises(NotFound) as error:
        _enqueue(_project(activo=False)).execute(ADMIN, 7, "clave-1")
    assert error.value.message == "Proyecto no encontrado."


def test_encolar_proyecto_inexistente_da_not_found_antes_que_la_clave():
    # Hoy se responde 404 aunque falte la cabecera: el proyecto se mira primero.
    with pytest.raises(NotFound):
        _enqueue(None).execute(ADMIN, 7, None)


def test_encolar_crea_el_trabajo_y_audita():
    jobs, log = FakeJobs(), FakeLog()
    job = _enqueue(_project(), jobs, log).execute(ADMIN, 7, "  clave-1  ")
    assert jobs.created == [(7, 1, "clave-1")]
    assert job.id == "j1"
    assert log.calls == [("app_backup_solicitado", "ok",
                          {"app_user_id": 1, "project_id": 7, "detalle": "job=j1"})]


def test_encolar_con_clave_de_otro_proyecto_da_conflict():
    log = FakeLog()
    with pytest.raises(Conflict):
        _enqueue(_project(), FakeJobs(conflict=True), log).execute(ADMIN, 7, "clave-1")
    assert log.calls == []


# --- Backups pedidos desde la app y programados -------------------------------


class FakeTargets:
    def __init__(self, target=None):
        self.target = target

    def execute(self, project_id):
        return self.target


class FakeRunner:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def run(self, project, connection):
        self.calls.append((project.slug, connection))
        return self.result


class FakeHistory:
    def __init__(self):
        self.records = []

    def record(self, project_id, resultado, tamaño_archivo=None, ruta_archivo=None, detalle=None):
        self.records.append((project_id, resultado, ruta_archivo, detalle))
        return len(self.records)

    def purge_older_than(self, days):
        return days


class FakeOffsite:
    def __init__(self):
        self.calls = 0

    def sync_new_backups(self, report_errors=True):
        self.calls += 1
        return {"enabled": False, "uploaded": 0}


class QueueJobs:
    def __init__(self, job=None):
        self.job = job
        self.finished = []

    def claim_next(self):
        job, self.job = self.job, None
        return job

    def finish(self, job_id, status, detail, history_id):
        self.finished.append((job_id, status, detail, history_id))


def _job():
    return BackupJob(
        id="j1", project_id=7, requested_by=1, idempotency_key="k", status="running",
        created_at="2026-12-20", started_at="2026-12-20", finished_at=None,
        history_id=None, detail=None,
    )


def _target(activo=True):
    return BackupTarget(project=_project(activo=activo), connection="postgresql://u:p@h/db")


def test_worker_sin_trabajos_devuelve_false():
    use_case = RunNextRequestedJob(QueueJobs(), FakeTargets(), FakeRunner(None), FakeHistory(),
                                   FakeLog(), FakeOffsite())
    assert use_case.execute() is False


def test_worker_completa_el_trabajo_registra_audita_y_sube_la_copia():
    jobs, history, log, offsite = QueueJobs(_job()), FakeHistory(), FakeLog(), FakeOffsite()
    runner = FakeRunner(BackupResult(ok=True, detalle="ok", ruta_archivo="/b/v.dump.enc"))
    use_case = RunNextRequestedJob(jobs, FakeTargets(_target()), runner, history, log, offsite)
    assert use_case.execute() is True
    assert runner.calls == [("ventas", "postgresql://u:p@h/db")]
    assert history.records == [(7, "ok", "/b/v.dump.enc", "ok")]
    assert jobs.finished == [("j1", "completed", "ok", 1)]
    assert log.calls == [("app_backup", "ok",
                          {"app_user_id": 1, "project_id": 7, "detalle": "job=j1: ok"})]
    assert offsite.calls == 1


def test_worker_con_proyecto_inactivo_falla_sin_ejecutar_el_backup():
    jobs, history = QueueJobs(_job()), FakeHistory()
    runner = FakeRunner(BackupResult(ok=True))
    RunNextRequestedJob(jobs, FakeTargets(_target(activo=False)), runner, history, FakeLog(),
                        FakeOffsite()).execute()
    assert runner.calls == []
    assert history.records == [(7, "error", None, "El proyecto ya no está activo.")]
    assert jobs.finished == [("j1", "failed", "El proyecto ya no está activo.", 1)]


class ExplodingRunner:
    def run(self, project, connection):
        raise RuntimeError("pg_dump reventó con /ruta/secreta")


class ExplodingTargets:
    def execute(self, project_id):
        raise RuntimeError("base caída")


def test_worker_con_runner_que_lanza_falla_con_detalle_interno():
    jobs, history, log, offsite = QueueJobs(_job()), FakeHistory(), FakeLog(), FakeOffsite()
    use_case = RunNextRequestedJob(jobs, FakeTargets(_target()), ExplodingRunner(), history,
                                   log, offsite)
    assert use_case.execute() is True
    detail = "Error interno al ejecutar el backup. Revisa los logs del servidor."
    # El detalle no filtra el mensaje de la excepción.
    assert history.records == [(7, "error", None, detail)]
    assert jobs.finished == [("j1", "failed", detail, 1)]
    assert log.calls == [("app_backup", "error",
                          {"app_user_id": 1, "project_id": 7, "detalle": "job=j1: fallo interno"})]
    assert offsite.calls == 0


def test_worker_sin_poder_cargar_el_proyecto_falla_sin_historial():
    jobs, history, log = QueueJobs(_job()), FakeHistory(), FakeLog()
    RunNextRequestedJob(jobs, ExplodingTargets(), FakeRunner(None), history, log,
                        FakeOffsite()).execute()
    assert jobs.finished == [("j1", "failed", "No se pudo cargar el proyecto.", None)]
    assert history.records == [] and log.calls == []


def test_backup_programado_con_runner_que_lanza_registra_el_error_y_no_lanza():
    history, log, offsite = FakeHistory(), FakeLog(), FakeOffsite()
    RunScheduledBackup(FakeTargets(_target()), ExplodingRunner(), history, log,
                       offsite).execute(7)
    msg = "Error inesperado ejecutando el backup: pg_dump reventó con /ruta/secreta"
    assert history.records == [(7, "error", None, msg)]
    assert log.calls == [("auto_backup", "error", {"project_id": 7, "detalle": msg})]
    assert offsite.calls == 0


def test_backup_programado_sin_poder_cargar_el_proyecto_no_lanza():
    history, log = FakeHistory(), FakeLog()
    RunScheduledBackup(ExplodingTargets(), FakeRunner(None), history, log,
                       FakeOffsite()).execute(7)
    assert history.records == [] and log.calls == []


def test_backup_programado_correcto_registra_audita_y_sube_la_copia():
    history, log, offsite = FakeHistory(), FakeLog(), FakeOffsite()
    runner = FakeRunner(BackupResult(ok=True, detalle="ok", ruta_archivo="/b/v.dump.enc"))
    RunScheduledBackup(FakeTargets(_target()), runner, history, log, offsite).execute(7)
    assert history.records == [(7, "ok", "/b/v.dump.enc", "ok")]
    assert log.calls == [("auto_backup", "ok", {"project_id": 7, "detalle": "programado: ok"})]
    assert offsite.calls == 1


def test_backup_programado_fallido_no_sube_la_copia():
    history, log, offsite = FakeHistory(), FakeLog(), FakeOffsite()
    runner = FakeRunner(BackupResult(ok=False, detalle="sin conexión"))
    RunScheduledBackup(FakeTargets(_target()), runner, history, log, offsite).execute(7)
    assert history.records == [(7, "error", None, "sin conexión")]
    assert log.calls == [("auto_backup", "error",
                          {"project_id": 7, "detalle": "programado: sin conexión"})]
    assert offsite.calls == 0


def test_backup_programado_de_proyecto_inactivo_se_ignora():
    runner, history = FakeRunner(BackupResult(ok=True)), FakeHistory()
    RunScheduledBackup(FakeTargets(_target(activo=False)), runner, history, FakeLog(),
                       FakeOffsite()).execute(7)
    assert runner.calls == [] and history.records == []


class FakeCount:
    def __init__(self, n):
        self.n = n
        self.args = []

    def execute(self, *args):
        self.args.append(args)
        return self.n


def test_purga_de_retencion_devuelve_las_cuatro_claves():
    purge_audit = FakeCount(3)
    result = PurgeRetention(purge_audit, FakeHistory(), FakeCount(2), FakeCount(1),
                            audit_days=90, history_days=30).execute()
    assert result == {"audit": 3, "history": 30, "sessions": 2, "password_resets": 1}
    assert purge_audit.args == [(90,)]
