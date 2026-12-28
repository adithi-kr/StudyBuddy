"""Progress numbers, worked out by the database instead of in Python loops."""
from datetime import timedelta

TOTAL = """
SELECT COALESCE(SUM(duration), 0) AS seconds
FROM focus_sessions WHERE user_id = ? AND date BETWEEN ? AND ?
"""

# A run of days in a row has one thing in common: day number minus row number
# stays the same. Grouping by it gives one row per streak ("gaps and islands").
STREAKS = """
WITH days AS (
    SELECT DISTINCT date FROM focus_sessions WHERE user_id = ?
), numbered AS (
    SELECT date, julianday(date) - ROW_NUMBER() OVER (ORDER BY date) AS run FROM days
)
SELECT MAX(date) AS last_day, COUNT(*) AS length FROM numbered GROUP BY run ORDER BY last_day
"""

# Makes a row for every week, so weeks without study show as 0.
# The average covers each week and up to three before it.
WEEKS = """
WITH RECURSIVE weeks(start) AS (
    SELECT date(:monday, '-77 days')
    UNION ALL
    SELECT date(start, '+7 days') FROM weeks WHERE start < :monday
), totals AS (
    SELECT w.start, COALESCE(SUM(f.duration), 0) / 3600.0 AS hours
    FROM weeks w
    LEFT JOIN focus_sessions f
        ON f.user_id = :user AND f.date BETWEEN w.start AND date(w.start, '+6 days')
    GROUP BY w.start
)
SELECT start, ROUND(hours, 2) AS hours,
       ROUND(AVG(hours) OVER (ORDER BY start ROWS BETWEEN 3 PRECEDING AND CURRENT ROW), 2) AS average
FROM totals ORDER BY start
"""

SUBJECTS = """
SELECT COALESCE(s.name, 'No subject') AS name, ROUND(SUM(f.duration) / 3600.0, 2) AS hours
FROM focus_sessions f LEFT JOIN subjects s ON s.id = f.subject_id
WHERE f.user_id = ? AND f.date BETWEEN ? AND ?
GROUP BY f.subject_id ORDER BY hours DESC, name
"""

DAYS = """
SELECT date, SUM(duration) AS seconds FROM focus_sessions
WHERE user_id = ? AND date BETWEEN ? AND ? GROUP BY date
"""


def seconds_between(conn, user_id, first, last):
    return conn.execute(TOTAL, (user_id, first.isoformat(), last.isoformat())).fetchone()["seconds"]


def streaks(conn, user_id, today):
    """(current, best). A streak still counts if today's study hasn't happened yet."""
    rows = conn.execute(STREAKS, (user_id,)).fetchall()
    if not rows:
        return 0, 0
    alive = rows[-1]["last_day"] >= (today - timedelta(days=1)).isoformat()
    return (rows[-1]["length"] if alive else 0), max(r["length"] for r in rows)


def report(conn, user_id, today, free_by_weekday):
    monday = today - timedelta(days=today.weekday())
    week = [monday + timedelta(days=i) for i in range(7)]
    by_day = {
        r["date"]: r["seconds"]
        for r in conn.execute(DAYS, (user_id, week[0].isoformat(), week[-1].isoformat()))
    }
    weeks = conn.execute(WEEKS, {"user": user_id, "monday": monday.isoformat()}).fetchall()
    month_ago = today - timedelta(days=29)
    subjects = conn.execute(
        SUBJECTS, (user_id, month_ago.isoformat(), today.isoformat())
    ).fetchall()
    current, best = streaks(conn, user_id, today)

    this_week = seconds_between(conn, user_id, monday, today)
    # Compare with the same days of last week, so a Tuesday isn't judged against a full week
    last_week = seconds_between(
        conn, user_id, monday - timedelta(days=7), today - timedelta(days=7)
    )
    planned_so_far = sum(free_by_weekday[: today.weekday() + 1]) if free_by_weekday else 0

    return {
        "streak": current,
        "best_streak": best,
        "week_minutes": round(this_week / 60),
        "change_minutes": round((this_week - last_week) / 60),
        "planned_so_far": planned_so_far,
        "week": {
            "labels": [d.strftime("%a") for d in week],
            # days still to come are empty rather than 0
            "studied": [
                round(by_day.get(d.isoformat(), 0) / 3600, 2) if d <= today else None for d in week
            ],
            "planned": [round(m / 60, 2) for m in free_by_weekday] if free_by_weekday else None,
        },
        "weeks": {
            "starts": [r["start"] for r in weeks],
            "hours": [r["hours"] for r in weeks],
            "average": [r["average"] for r in weeks],
        },
        "subjects": {
            "names": [r["name"] for r in subjects],
            "hours": [r["hours"] for r in subjects],
        },
    }
