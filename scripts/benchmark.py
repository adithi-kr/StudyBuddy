"""How much does the index help? Run: python scripts/benchmark.py

Fills a temporary database with 500,000 made-up sessions from 1,000 users and
times the query behind "focused today" on the original table (no index) and the current one.
"""
import random
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from studybuddy.analytics import TOTAL  # noqa: E402
from studybuddy.db import connect, migrate  # noqa: E402

ROWS, USERS = 500_000, 1_000


def time_query(conn, label, query):
    started = time.perf_counter()
    for user in range(1, 101):
        conn.execute(query, (user, "2026-06-15", "2026-06-15")).fetchone()
    ms = (time.perf_counter() - started) * 10
    how = conn.execute("EXPLAIN QUERY PLAN " + query, (1, "", "")).fetchone()["detail"]
    print(f"{label:<10}{ms:9.4f} ms   {how}")


with tempfile.TemporaryDirectory() as folder:
    path = f"{folder}/bench.db"
    migrate(path)
    conn = connect(path)
    rng = random.Random(1)
    conn.execute("BEGIN")
    conn.executemany("INSERT INTO users VALUES(?, ?, '')", ((i, str(i)) for i in range(1, USERS + 1)))
    conn.executemany(
        "INSERT INTO focus_sessions(user_id, date, duration) VALUES(?,?,1500)",
        ((rng.randint(1, USERS), f"2026-{rng.randint(1, 12):02}-{rng.randint(1, 28):02}")
         for _ in range(ROWS)))
    conn.execute("COMMIT")
    conn.execute("CREATE TABLE original AS SELECT id, user_id, date, duration FROM focus_sessions")
    time_query(conn, "Original", TOTAL.replace("focus_sessions", "original"))
    time_query(conn, "Current", TOTAL)
    conn.close()
