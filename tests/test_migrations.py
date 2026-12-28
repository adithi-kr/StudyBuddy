import os

import pytest

from studybuddy import create_app
from studybuddy.db import MIGRATIONS, connect, migrate


@pytest.fixture
def old_db(tmp_path):
    """A database as the first version of the app left it."""
    path = str(tmp_path / "old.db")
    conn = connect(path)
    for sql in (
        "CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT, password TEXT)",
        "CREATE TABLE tasks(id INTEGER PRIMARY KEY, user_id INTEGER, task TEXT, done INTEGER)",
        "CREATE TABLE focus_sessions(id INTEGER PRIMARY KEY, user_id INTEGER, date TEXT, duration INTEGER, subject TEXT)",
        "CREATE TABLE calendar(id INTEGER PRIMARY KEY, user_id INTEGER, date TEXT, subject TEXT, important INTEGER)",
        "INSERT INTO users VALUES(1,'adi','plain-secret'),(2,'adi','other-secret')",
        "INSERT INTO tasks VALUES(5,1,'Revise',1),(6,1,NULL,NULL)",
        "INSERT INTO focus_sessions VALUES(1,1,'2026-12-01',1500,'DBMS'),(2,1,'2026-12-01',600,'dbms '),"
        "(3,1,'2026-12-02',900,''),(4,1,NULL,900,'X')",
        "INSERT INTO calendar VALUES(1,1,'2027-01-10','DBMS exam',1),(2,1,'','Broken',0)",
    ):
        conn.execute(sql)
    conn.close()
    return path


def test_old_data_survives(old_db):
    app = create_app({"DATABASE": old_db})
    conn = connect(old_db)
    assert [tuple(r) for r in conn.execute("SELECT id, task, done FROM tasks")] == [
        (5, "Revise", 1), (6, "Untitled", 0)]
    assert conn.execute("SELECT SUM(duration) FROM focus_sessions").fetchone()[0] == 3000
    assert [r["name"] for r in conn.execute("SELECT name FROM subjects")] == ["DBMS"]
    assert [tuple(r) for r in conn.execute("SELECT title, important FROM events")] == [("DBMS exam", 1)]
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []

    # both people who share an old username can still log in
    for password in ("plain-secret", "other-secret"):
        res = app.test_client().post("/login", data={"username": "adi", "password": password})
        assert res.status_code == 302


def test_backup_has_the_old_data_but_no_plain_passwords(old_db):
    migrate(old_db)
    backup = old_db + ".backup-v1"
    assert connect(backup).execute("SELECT COUNT(*) FROM calendar").fetchone()[0] == 2
    for path in (old_db, backup):
        assert b"plain-secret" not in open(path, "rb").read()


def test_running_twice_changes_nothing(old_db):
    migrate(old_db)
    before = open(old_db, "rb").read()
    migrate(old_db)
    assert open(old_db, "rb").read() == before


def test_failed_step_leaves_the_database_as_it_was(old_db, monkeypatch):
    def broken(conn):
        MIGRATIONS[1](conn)
        raise RuntimeError("power cut")
    monkeypatch.setattr("studybuddy.db.MIGRATIONS", [MIGRATIONS[0], broken])
    with pytest.raises(RuntimeError):
        migrate(old_db)
    conn = connect(old_db)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM calendar").fetchone()[0] == 2


def test_new_database_needs_no_backup(tmp_path):
    migrate(str(tmp_path / "new.db"))
    assert os.listdir(tmp_path) == ["new.db"]
