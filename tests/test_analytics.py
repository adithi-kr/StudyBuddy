from datetime import date, timedelta

import pytest

from studybuddy import analytics

TODAY = date(2027, 1, 6)  # a Wednesday


@pytest.fixture
def add(user, db):
    def add(day, minutes=60, subject=None):
        db.execute("INSERT OR IGNORE INTO subjects VALUES(?,1,?,?)", (subject, str(subject), str(subject))) if subject else None
        db.execute(
            "INSERT INTO focus_sessions(user_id, subject_id, date, duration) VALUES(1,?,?,?)",
            (subject, day.isoformat(), minutes * 60))
    return add


def days_ago(n):
    return TODAY - timedelta(days=n)


def test_streak_counts_days_not_sessions(add, db):
    for n in (0, 0, 1, 2, 5, 6, 7, 8, 20):
        add(days_ago(n))
    assert analytics.streaks(db, 1, TODAY) == (3, 4)


def test_streak_is_alive_until_the_day_ends(add, db):
    add(days_ago(1))
    assert analytics.streaks(db, 1, TODAY) == (1, 1)
    assert analytics.streaks(db, 1, TODAY + timedelta(days=1)) == (0, 1)


def test_no_sessions(user, db):
    report = analytics.report(db, 1, TODAY, None)
    assert (report["streak"], report["best_streak"], report["week_minutes"]) == (0, 0, 0)
    assert report["week"]["planned"] is None


def test_report(add, db):
    add(days_ago(0), 30, subject=1)
    add(days_ago(2), 90, subject=2)   # Monday
    add(days_ago(9), 60, subject=2)   # last Monday
    add(days_ago(4), 600)             # last Saturday: later in the week than today
    report = analytics.report(db, 1, TODAY, [60] * 7)
    assert report["week_minutes"] == 120
    assert report["change_minutes"] == 60
    assert report["planned_so_far"] == 180
    assert report["week"]["studied"] == [1.5, 0, 0.5, None, None, None, None]
    assert len(report["weeks"]["hours"]) == 12
    assert report["weeks"]["hours"][-3:] == [0, 11, 2]
    assert report["weeks"]["average"][-1] == 3.25
    assert report["subjects"]["names"][0] == "No subject"


def test_totals_use_the_index(db):
    plan = " ".join(r["detail"] for r in db.execute(
        "EXPLAIN QUERY PLAN " + analytics.TOTAL, (1, "2027-01-01", "2027-01-31")))
    assert "COVERING INDEX sessions_by_day" in plan
