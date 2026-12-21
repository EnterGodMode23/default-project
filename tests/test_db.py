from app import db


def test_init_db_creates_schema_and_version(tmp_path):
    path = tmp_path / "t.db"
    db.init_db(path)
    with db.open_db(path) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"clients", "memories", "memories_fts", "events"} <= tables
        db.init_db(path)  # повторный вызов идемпотентен


def test_fts_triggers_stay_in_sync(tmp_path):
    path = tmp_path / "t.db"
    db.init_db(path)
    with db.open_db(path) as conn:
        conn.execute(
            "INSERT INTO memories(id,text,area,type,source,created_at,updated_at) "
            "VALUES (1,'сервер памяти','infra','fact','t','2026-01-01T00:00:00.000000Z','2026-01-01T00:00:00.000000Z')"
        )
        match = lambda q: conn.execute(
            "SELECT rowid FROM memories_fts WHERE memories_fts MATCH ?", (q,)
        ).fetchall()
        assert [r[0] for r in match('"сервер"')] == [1]
        conn.execute("UPDATE memories SET text='новая заметка' WHERE id=1")
        assert match('"сервер"') == [] and [r[0] for r in match('"заметка"')] == [1]
        conn.execute("DELETE FROM memories WHERE id=1")
        assert match('"заметка"') == []
