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

    user_id = create_app_user("pool-user", "PoolPass-12345", rol="admin")
    row = db.fetch_one("SELECT username FROM app_users WHERE id = ?", (user_id,))
    assert row["username"] == "pool-user"
