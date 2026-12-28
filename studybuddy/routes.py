"""The pages. Each one checks input, calls the logic, and shows a template."""
from datetime import timedelta

from flask import Blueprint, flash, g, jsonify, redirect, render_template, request

from . import analytics, plans
from .auth import login_required
from .dates import today
from .db import get_db, get_subject_id
from .validation import BadInput, hours_as_minutes, iso_date, text

bp = Blueprint("pages", __name__)

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def subject_names():
    return [r["name"] for r in get_db().execute(
        "SELECT name FROM subjects WHERE user_id=? ORDER BY name_key", (g.user_id,))]


@bp.get("/dashboard")
@login_required
def dashboard():
    conn, now = get_db(), today()
    total = conn.execute(
        "SELECT COALESCE(SUM(duration), 0) FROM focus_sessions WHERE user_id=?", (g.user_id,)
    ).fetchone()[0]
    stats = {
        "pending": conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE user_id=? AND done=0", (g.user_id,)
        ).fetchone()[0],
        "today_min": round(analytics.seconds_between(conn, g.user_id, now, now) / 60),
        "total_hours": round(total / 3600, 1),
        "streak": analytics.streaks(conn, g.user_id, now)[0],
    }
    plan = plans.study_plan(conn, g.user_id, now)
    today_blocks = plan["days"][0][1] if plan["days"] and plan["days"][0][0] == now else []
    return render_template(
        "dashboard.html", stats=stats, plan=plan, today_blocks=today_blocks,
        upcoming=plan["exams"][:5])


# ---------- Planner ----------

@bp.route("/planner", methods=["GET", "POST"])
@login_required
def planner():
    if request.method == "POST":
        try:
            task = text(request.form.get("task"), "Your task", 300)
        except BadInput as e:
            flash(str(e))
        else:
            get_db().execute(
                "INSERT INTO tasks(user_id, task) VALUES(?,?)", (g.user_id, task))
        # redirect so refreshing the page doesn't add the task again
        return redirect("/planner")

    tasks = get_db().execute(
        "SELECT * FROM tasks WHERE user_id=? ORDER BY done, id", (g.user_id,)
    ).fetchall()
    return render_template("planner.html", tasks=tasks)


@bp.post("/toggle/<int:task_id>")
@login_required
def toggle(task_id):
    get_db().execute(
        "UPDATE tasks SET done = 1 - done WHERE id=? AND user_id=?", (task_id, g.user_id))
    return redirect("/planner")


@bp.post("/delete/<int:task_id>")
@login_required
def delete(task_id):
    get_db().execute("DELETE FROM tasks WHERE id=? AND user_id=?", (task_id, g.user_id))
    return redirect("/planner")


# ---------- Calendar and study plan ----------

@bp.route("/calendar", methods=["GET", "POST"])
@login_required
def calendar():
    conn = get_db()
    if request.method == "POST":
        form = request.form
        try:
            title = text(form.get("title"), "The event name", 100)
            day = iso_date(form.get("date"))
            subject = text(form.get("subject"), "The subject", 60, required=False)
            minutes = None
            if form.get("hours", "").strip():
                minutes = hours_as_minutes(form["hours"], "Study hours", 0.5, 500)
                subject = subject or title[:60]
        except BadInput as e:
            flash(str(e))
        else:
            conn.execute(
                """INSERT INTO events(user_id, subject_id, title, date, important,
                                      minutes_needed, planned_from) VALUES(?,?,?,?,?,?,?)""",
                (g.user_id, get_subject_id(conn, g.user_id, subject), title, day,
                 form.get("important") == "on", minutes,
                 today().isoformat() if minutes else None))
        return redirect("/calendar")

    events = [dict(r) for r in conn.execute(
        "SELECT id, title, date, important FROM events WHERE user_id=? ORDER BY date, id",
        (g.user_id,))]
    return render_template("calendar.html", events=events, subjects=subject_names())


@bp.post("/events/<int:event_id>/delete")
@login_required
def delete_event(event_id):
    get_db().execute("DELETE FROM events WHERE id=? AND user_id=?", (event_id, g.user_id))
    return redirect("/plan" if request.form.get("back") == "plan" else "/calendar")


@bp.get("/plan")
@login_required
def plan():
    return render_template(
        "plan.html", plan=plans.study_plan(get_db(), g.user_id, today()),
        weekdays=WEEKDAYS, subjects=subject_names(), today=today())


@bp.post("/plan/free-time")
@login_required
def save_free_time():
    try:
        rows = [
            (g.user_id, day, hours_as_minutes(
                request.form.get(f"day{day}") or 0, f"{name}'s free time", 0, 16))
            for day, name in enumerate(WEEKDAYS)
        ]
    except BadInput as e:
        flash(str(e))
    else:
        get_db().executemany(
            """INSERT INTO free_time(user_id, weekday, minutes) VALUES(?,?,?)
               ON CONFLICT(user_id, weekday) DO UPDATE SET minutes = excluded.minutes""", rows)
    return redirect("/plan")


@bp.post("/events/<int:event_id>/hours")
@login_required
def set_event_hours(event_id):
    conn = get_db()
    event = conn.execute(
        "SELECT title FROM events WHERE id=? AND user_id=?", (event_id, g.user_id)
    ).fetchone()
    if event:
        try:
            minutes = hours_as_minutes(request.form.get("hours"), "Study hours", 0.5, 500)
            subject = text(request.form.get("subject"), "The subject", 60, required=False)
        except BadInput as e:
            flash(str(e))
        else:
            conn.execute(
                """UPDATE events SET minutes_needed=?, subject_id=?,
                          planned_from=COALESCE(planned_from, ?) WHERE id=?""",
                (minutes, get_subject_id(conn, g.user_id, subject or event["title"][:60]),
                 today().isoformat(), event_id))
    return redirect("/plan")


# ---------- Focus timer and performance ----------

@bp.get("/focus")
@login_required
def focus():
    return render_template("focus.html", subjects=subject_names(), user_id=g.user_id)


@bp.post("/save_session")
@login_required
def save_session():
    data = request.get_json(silent=True)
    try:
        if not isinstance(data, dict):
            raise BadInput("Send a JSON object.")
        duration = data.get("duration")
        # seconds, up to one full day (type() because True is also an int)
        if type(duration) is not int or not 0 < duration <= 86400:
            raise BadInput("The session length isn't valid.")
        subject = text(data.get("subject"), "The subject", 60, required=False)
        client_id = text(data.get("client_id"), "The session id", 64, required=False) or None
        day = iso_date(data["date"]) if data.get("date") else today().isoformat()
        # A phone in another time zone can already be on tomorrow's date
        day = min(day, today().isoformat())
        if day < (today() - timedelta(days=30)).isoformat():
            raise BadInput("That session is too old to save.")
    except BadInput as e:
        return jsonify(error=str(e)), 400

    conn = get_db()
    # The same client_id twice means a retry of one session, so it is saved once
    saved = conn.execute(
        """INSERT INTO focus_sessions(user_id, subject_id, date, duration, client_id)
           VALUES(?,?,?,?,?) ON CONFLICT(user_id, client_id) DO NOTHING""",
        (g.user_id, get_subject_id(conn, g.user_id, subject), day, duration, client_id),
    ).rowcount
    return jsonify(status="saved" if saved else "already saved"), 201 if saved else 200


@bp.get("/performance")
@login_required
def performance():
    conn = get_db()
    data = analytics.report(conn, g.user_id, today(), plans.free_time(conn, g.user_id))
    return render_template("performance.html", data=data)
