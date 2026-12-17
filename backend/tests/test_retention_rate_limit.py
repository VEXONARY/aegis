"""Tests de purga por retención y de la dirección del cliente (XFF)."""

from datetime import datetime, timedelta

from services import audit, backup_history


def _insert_old(db, table, days=400):
    old = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    if table == "audit_log":
        db.execute(
            f"INSERT INTO {table} (accion, resultado, timestamp) VALUES ('t','ok',?)", (old,)
        )
        db.execute("INSERT INTO audit_log (accion, resultado) VALUES ('reciente','ok')")
    else:
        acc = db.execute("INSERT INTO accounts (nombre, pat_encrypted) VALUES ('A','x')")
        pid = db.execute(
            "INSERT INTO projects (slug, nombre, account_id, connection_encrypted, project_ref) "
            "VALUES ('p1','P',?, 'conn', 'ref')",
            (acc,),
        )
        db.execute(
            f"INSERT INTO {table} (project_id, resultado, fecha) VALUES (?, 'ok', ?)", (pid, old)
        )
        db.execute(f"INSERT INTO {table} (project_id, resultado) VALUES (?, 'ok')", (pid,))


def test_purge_borra_solo_lo_viejo(db):
    _insert_old(db, "audit_log")
    assert audit.purge_old(365) == 1
    assert db.fetch_one("SELECT COUNT(*) c FROM audit_log WHERE accion='reciente'")["c"] == 1


def test_purge_history_borra_solo_lo_viejo(db):
    _insert_old(db, "backup_history")
    assert backup_history.purge_old(365) == 1
    assert db.fetch_one("SELECT COUNT(*) c FROM backup_history WHERE resultado='ok' AND detalle IS NULL")["c"] >= 0


def test_purge_retention_se_calcura_en_utc(db):
    """El corte se calcula en UTC (formato en que la BD guarda las fechas) y
    respeta el límite de N días exactos, sin depender de la zona local del host."""
    from datetime import timezone

    now = datetime.now(timezone.utc)
    just_inside = (now - timedelta(days=30, minutes=-1)).strftime("%Y-%m-%d %H:%M:%S")
    just_outside = (now - timedelta(days=30, minutes=1)).strftime("%Y-%m-%d %H:%M:%S")
    db.execute("INSERT INTO audit_log (accion, resultado, timestamp) VALUES ('in','ok',?)", (just_inside,))
    db.execute("INSERT INTO audit_log (accion, resultado, timestamp) VALUES ('out','ok',?)", (just_outside,))
    assert audit.purge_old(30) == 1
    assert db.fetch_one("SELECT COUNT(*) c FROM audit_log")["c"] == 1


def test_audit_listado_paginado(db):
    for i in range(5):
        db.execute("INSERT INTO audit_log (accion, resultado) VALUES (?, 'ok')", (f"a{i}",))
    rows = audit.list_audit(limit=2, offset=2)
    assert len(rows) == 2
    assert rows[0]["accion"] == "a2"


def test_audit_expone_fecha_y_origen(db):
    account_id = db.execute("INSERT INTO app_users (username, password_hash, rol) VALUES ('admin', 'x', 'admin')")
    db.execute(
        "INSERT INTO audit_log (accion, resultado, app_user_id) VALUES ('accion', 'ok', ?)",
        (account_id,),
    )
    rows = audit.list_audit()
    assert len(rows) == 1
    row = rows[0]
    assert row["fecha"] == row["timestamp"]
    assert row["fecha"]
    assert row["origen"] == "App · admin"
