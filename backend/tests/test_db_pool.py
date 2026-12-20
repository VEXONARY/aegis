"""Las consultas reutilizan conexiones: abrir una contra Supabase cuesta ~1 s."""

import psycopg


def _count_connects(monkeypatch):
    opened = {"n": 0}
    original = psycopg.Connection.connect.__func__

    def counting(cls, *args, **kwargs):
        opened["n"] += 1
        return original(cls, *args, **kwargs)

    # psycopg.connect es un alias guardado al importar: hay que interceptar ambos.
    monkeypatch.setattr(psycopg.Connection, "connect", classmethod(counting))
    monkeypatch.setattr(psycopg, "connect", lambda *a, **k: counting(psycopg.Connection, *a, **k))
    return opened


def test_consultas_seguidas_reutilizan_la_conexion(db, monkeypatch):
    db.fetch_one("SELECT 1 AS uno")  # Calienta la conexión.
    opened = _count_connects(monkeypatch)

    for _ in range(5):
        assert db.fetch_one("SELECT 1 AS uno")["uno"] == 1

    assert opened["n"] == 0


def test_la_conexion_reutilizada_conserva_search_path_y_filas_como_dict(db):
    db.fetch_one("SELECT 1")
    row = db.fetch_one("SELECT current_setting('search_path') AS path")
    assert row["path"].startswith("identity")


def test_un_error_no_deja_la_conexion_inservible(db):
    try:
        db.fetch_one("SELECT * FROM tabla_que_no_existe")
    except psycopg.Error:
        pass
    assert db.fetch_one("SELECT 2 AS dos")["dos"] == 2


def test_las_escrituras_se_confirman(db):
    from services.app_users import create_app_user

    user_id = create_app_user("pool-user", "PoolPass-12345", rol="admin", email="pool-user@ejemplo.com")
    row = db.fetch_one("SELECT username FROM app_users WHERE id = ?", (user_id,))
    assert row["username"] == "pool-user"


def _count_calls(monkeypatch):
    """Cuenta COMMIT y comprobaciones de conexión (consulta vacía) contra el servidor."""
    calls = {"commit": 0, "check": 0}
    original_commit = psycopg.Connection.commit
    original_execute = psycopg.Connection.execute

    def commit(self):
        # Solo cuenta un COMMIT real: con autocommit, commit() no viaja al servidor.
        if self.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
            calls["commit"] += 1
        return original_commit(self)

    def execute(self, query, *args, **kwargs):
        if query == "":
            calls["check"] += 1
        return original_execute(self, query, *args, **kwargs)

    monkeypatch.setattr(psycopg.Connection, "commit", commit)
    monkeypatch.setattr(psycopg.Connection, "execute", execute)
    return calls


def test_una_consulta_suelta_no_abre_transaccion(db, monkeypatch):
    db.fetch_one("SELECT 1")
    calls = _count_calls(monkeypatch)

    db.fetch_one("SELECT 1")
    db.fetch_all("SELECT 1")

    # Una sentencia sola ya es atómica: sin BEGIN/COMMIT se ahorran dos viajes.
    assert calls["commit"] == 0


def test_no_comprueba_una_conexion_usada_hace_poco(db, monkeypatch):
    db.fetch_one("SELECT 1")
    calls = _count_calls(monkeypatch)

    for _ in range(3):
        db.fetch_one("SELECT 1")

    assert calls["check"] == 0


def test_comprueba_la_conexion_si_lleva_tiempo_inactiva(db, monkeypatch):
    db.fetch_one("SELECT 1")
    monkeypatch.setattr(db, "CHECK_IDLE_SECONDS", 0)
    calls = _count_calls(monkeypatch)

    db.fetch_one("SELECT 1")

    assert calls["check"] == 1


def test_un_bloque_connect_sigue_siendo_atomico(db):
    from services.app_users import create_app_user

    create_app_user("atomico", "AtomicoPass-12345", rol="admin", email="atomico@ejemplo.com")
    try:
        with db.connect() as conn:
            conn.execute("UPDATE app_users SET username = ? WHERE username = ?", ("cambiado", "atomico"))
            raise RuntimeError("fallo a mitad del bloque")
    except RuntimeError:
        pass

    assert db.fetch_one("SELECT 1 AS hay FROM app_users WHERE username = ?", ("atomico",)) is not None


def test_execute_many_es_atomico(db):
    from services.app_users import create_app_user

    create_app_user("lote", "LotePass-12345", rol="admin", email="lote@ejemplo.com")
    try:
        db.execute_many(
            "UPDATE app_users SET username = ? WHERE username = ?",
            [("lote-2", "lote"), (None, "lote-2")],  # La segunda viola NOT NULL.
        )
    except psycopg.Error:
        pass

    assert db.fetch_one("SELECT 1 AS hay FROM app_users WHERE username = ?", ("lote",)) is not None


def test_la_sesion_usa_utc_aunque_el_servidor_tenga_otra_zona(db, monkeypatch):
    """El VPS usa -05 y Supabase UTC: la app siempre trabaja en UTC."""
    from infrastructure.persistence.postgres import database as db_mod

    db_mod.close_pool()
    monkeypatch.setenv("PGTZ", "America/Lima")  # Simula un servidor con otra zona horaria.
    try:
        assert db_mod.fetch_one("SHOW TimeZone")["TimeZone"] == "UTC"
    finally:
        db_mod.close_pool()
