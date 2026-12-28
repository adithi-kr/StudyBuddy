"""Loads what the study plan needs from the database and builds the plan."""
from datetime import date

from . import analytics
from .scheduler import Exam, make_plan


def free_time(conn, user_id):
    """Free minutes for Monday to Sunday, or None if the user hasn't set them."""
    rows = conn.execute(
        "SELECT weekday, minutes FROM free_time WHERE user_id=?", (user_id,)
    ).fetchall()
    if not rows:
        return None
    minutes = {r["weekday"]: r["minutes"] for r in rows}
    return [minutes.get(day, 0) for day in range(7)]


def exam_progress(conn, user_id, today):
    """Upcoming exams with the time studied for each.

    If a subject has two exams, study time counts for the first one until it is
    full, then for the next, so no hour is counted twice.
    """
    rows = conn.execute(
        """SELECT e.id, e.title, e.date, e.important, e.subject_id, e.planned_from,
                  e.minutes_needed, s.name AS subject,
                  (SELECT COALESCE(SUM(f.duration), 0) FROM focus_sessions f
                   WHERE f.user_id = e.user_id AND f.subject_id = e.subject_id
                     AND f.date >= e.planned_from) / 60 AS studied
           FROM events e LEFT JOIN subjects s ON s.id = e.subject_id
           WHERE e.user_id = ? AND e.date >= ?
           ORDER BY e.date, e.id""",
        (user_id, today.isoformat()),
    ).fetchall()

    used = {}
    exams = []
    for row in rows:
        exam = dict(row, done=0, percent=0)
        if exam["minutes_needed"]:
            spare = max(0, exam["studied"] - used.get(exam["subject_id"], 0))
            exam["done"] = min(spare, exam["minutes_needed"])
            exam["percent"] = exam["done"] * 100 // exam["minutes_needed"]
            used[exam["subject_id"]] = used.get(exam["subject_id"], 0) + exam["done"]
        exams.append(exam)
    return exams


def study_plan(conn, user_id, today):
    free = free_time(conn, user_id)
    exams = exam_progress(conn, user_id, today)
    plan = {"days": [], "short": []}
    if free:
        done_today = analytics.seconds_between(conn, user_id, today, today) // 60
        plan = make_plan(
            [
                Exam(e["id"], e["subject"] or e["title"], date.fromisoformat(e["date"]),
                     e["minutes_needed"] - e["done"], bool(e["important"]))
                for e in exams if e["minutes_needed"]
            ],
            today, free, done_today,
        )
    return {**plan, "free": free, "exams": exams}
