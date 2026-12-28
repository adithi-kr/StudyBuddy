"""Database connection and schema changes (migrations)."""
import os
import re
import sqlite3

from flask import current_app, g
from werkzeug.security import generate_password_hash

HASH_METHOD = "pbkdf2:sha256"
HASH_PATTERN = re.compile(r"^(pbkdf2|scrypt):[^$]+\$[^$]+\$[0-9a-f]+$")


def connect(path):
    # isolation_level=None: nothing is hidden, we write BEGIN and COMMIT ourselves
    conn = sqlite3.connect(path, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


def get_db():
    """One connection per request."""
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def subject_key(name: str) -> str:
    """"DBMS", "dbms " and "Dbms" are all the same subject."""
    return " ".join(name.split()).casefold()


def get_subject_id(conn, user_id, name):
    """Find or create a subject. Returns None for an empty name."""
    name = " ".join((name or "").split())
    if not name:
        return None
    conn.execute(
        "INSERT OR IGNORE INTO subjects(user_id, name, name_key) VALUES(?,?,?)",
        (user_id, name, subject_key(name)),
    )
    return conn.execute(
        "SELECT id FROM subjects WHERE user_id=? AND name_key=?",
        (user_id, subject_key(name)),
    ).fetchone()["id"]


# ---------- Migrations ----------
# PRAGMA user_version remembers how many of these a database has had.

def first_schema(conn):
    """The original tables, as every existing database already has them."""
    for sql in (
        "CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT, password TEXT)",
        "CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, user_id INTEGER, task TEXT, done INTEGER)",
        "CREATE TABLE IF NOT EXISTS focus_sessions(id INTEGER PRIMARY KEY, user_id INTEGER, date TEXT,"
        " duration INTEGER, subject TEXT)",
        "CREATE TABLE IF NOT EXISTS calendar(id INTEGER PRIMARY KEY, user_id INTEGER, date TEXT,"
        " subject TEXT, important INTEGER)",
    ):
        conn.execute(sql)

    # Very old versions saved passwords as plain text
    for row in conn.execute("SELECT id, password FROM users").fetchall():
        if row["password"] and not HASH_PATTERN.match(row["password"]):
            conn.execute(
                "UPDATE users SET password=? WHERE id=?",
                (generate_password_hash(row["password"], method=HASH_METHOD), row["id"]),
            )


def subjects_and_plans(conn):
    """Real subjects, linked tables, data rules, indexes and study plan data."""
    for sql in (
        """CREATE TABLE subjects(
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            name_key TEXT NOT NULL,
            UNIQUE(user_id, name_key))""",
        """CREATE TABLE new_tasks(
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            task TEXT NOT NULL,
            done INTEGER NOT NULL DEFAULT 0 CHECK(done IN (0, 1)))""",
        """CREATE TABLE new_sessions(
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
            date TEXT NOT NULL,
            duration INTEGER NOT NULL CHECK(duration > 0),
            client_id TEXT,
            UNIQUE(user_id, client_id))""",
        """CREATE TABLE events(
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            date TEXT NOT NULL,
            important INTEGER NOT NULL DEFAULT 0 CHECK(important IN (0, 1)),
            minutes_needed INTEGER CHECK(minutes_needed > 0),
            planned_from TEXT)""",
        """CREATE TABLE free_time(
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            weekday INTEGER NOT NULL CHECK(weekday BETWEEN 0 AND 6),
            minutes INTEGER NOT NULL CHECK(minutes BETWEEN 0 AND 960),
            PRIMARY KEY(user_id, weekday))""",
        "CREATE TABLE failed_logins(username TEXT NOT NULL, at INTEGER NOT NULL)",
    ):
        conn.execute(sql)

    conn.execute(
        """INSERT INTO new_tasks SELECT id, user_id, COALESCE(NULLIF(TRIM(task), ''), 'Untitled'),
                  COALESCE(done, 0) <> 0
           FROM tasks WHERE user_id IN (SELECT id FROM users)"""
    )
    for row in conn.execute(
        """SELECT * FROM focus_sessions
           WHERE user_id IN (SELECT id FROM users) AND duration > 0 AND date(date) = date
           ORDER BY id"""
    ).fetchall():
        conn.execute(
            "INSERT INTO new_sessions(id, user_id, subject_id, date, duration) VALUES(?,?,?,?,?)",
            (row["id"], row["user_id"], get_subject_id(conn, row["user_id"], row["subject"]),
             row["date"], row["duration"]),
        )
    conn.execute(
        """INSERT INTO events(id, user_id, title, date, important)
           SELECT id, user_id, COALESCE(NULLIF(TRIM(subject), ''), 'Untitled'), date,
                  COALESCE(important, 0) <> 0
           FROM calendar WHERE user_id IN (SELECT id FROM users) AND date(date) = date"""
    )

    for sql in (
        "DROP TABLE tasks",
        "DROP TABLE focus_sessions",
        "DROP TABLE calendar",
        "ALTER TABLE new_tasks RENAME TO tasks",
        "ALTER TABLE new_sessions RENAME TO focus_sessions",
        "CREATE INDEX tasks_by_user ON tasks(user_id, done)",
        # Holds every column the totals need, so SQLite never opens the table itself
        "CREATE INDEX sessions_by_day ON focus_sessions(user_id, date, subject_id, duration)",
        "CREATE INDEX events_by_day ON events(user_id, date)",
        "CREATE INDEX users_by_name ON users(username)",
        "CREATE INDEX failed_logins_by_name ON failed_logins(username, at)",
    ):
        conn.execute(sql)


MIGRATIONS = [first_schema, subjects_and_plans]


def migrate(path):
    """Bring a database up to date. Each step fully happens or not at all."""
    conn = connect(path)
    try:
        for version, step in enumerate(MIGRATIONS, 1):
            if conn.execute("PRAGMA user_version").fetchone()[0] >= version:
                continue
            if version > 1:
                back_up(conn, f"{path}.backup-v{version - 1}")
            conn.execute("BEGIN IMMEDIATE")
            try:
                # Another worker may have done this step while we waited
                if conn.execute("PRAGMA user_version").fetchone()[0] < version:
                    step(conn)
                    conn.execute(f"PRAGMA user_version = {version}")
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            if version == 1:
                conn.execute("VACUUM")  # leave no old plain text in unused space
    finally:
        conn.close()


def back_up(conn, target):
    has_data = conn.execute("SELECT EXISTS(SELECT 1 FROM users)").fetchone()[0]
    if has_data and not os.path.exists(target):
        copy = sqlite3.connect(target)
        with copy:
            conn.backup(copy)
        copy.close()
