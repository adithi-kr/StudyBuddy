from datetime import timedelta

import pytest

from studybuddy.dates import today


def save(client, **data):
    return client.post("/save_session", json={"duration": 1500, "subject": "DBMS", **data})


def day(app, n):
    with app.app_context():
        return (today() + timedelta(days=n)).isoformat()


# ---------- Accounts ----------

def test_wrong_passwords_are_limited(app, make_user):
    make_user("adi")
    visitor = app.test_client()
    codes = [visitor.post("/login", data={"username": "adi", "password": str(i)}).status_code
             for i in range(9)]
    assert codes == [401] * 8 + [429]
    # even the right password has to wait, or guessing could go on
    assert visitor.post("/login", data={"username": "adi", "password": "correct horse"}).status_code == 429


def test_login_works_again_after_the_wait(app, make_user, db):
    make_user("adi")
    visitor = app.test_client()
    for i in range(9):
        visitor.post("/login", data={"username": "adi", "password": str(i)})
    db.execute("UPDATE failed_logins SET at = at - 901")
    assert visitor.post("/login", data={"username": "adi", "password": "correct horse"}).status_code == 302


@pytest.mark.parametrize("form", [{}, {"username": " ", "password": "long enough"},
                                  {"username": "a", "password": "short"},
                                  {"username": "x" * 41, "password": "long enough"}])
def test_bad_sign_ups_are_refused(app, form):
    assert app.test_client().post("/register", data=form).status_code == 400


def test_username_can_only_be_taken_once(app, make_user):
    make_user("adi")
    form = {"username": "adi", "password": "another one"}
    assert app.test_client().post("/register", data=form).status_code == 409


@pytest.mark.parametrize("page", ["dashboard", "planner", "plan", "calendar", "focus", "performance"])
def test_pages_need_a_login(app, user, page):
    assert app.test_client().get(f"/{page}").status_code == 302
    assert user.get(f"/{page}").status_code == 200


def test_users_cannot_touch_each_others_data(app, make_user, db):
    a, b = make_user("a"), make_user("b")
    a.post("/planner", data={"task": "Mine"})
    a.post("/calendar", data={"title": "Exam", "date": day(app, 5)})
    for path in ("/toggle/1", "/delete/1", "/events/1/delete"):
        b.post(path)
    b.post("/events/1/hours", data={"hours": "3"})
    assert db.execute("SELECT done FROM tasks").fetchone()[0] == 0
    assert db.execute("SELECT minutes_needed FROM events").fetchone()[0] is None


# ---------- Saving sessions ----------

def test_retrying_a_session_saves_it_once(user, db):
    assert save(user, client_id="abc").status_code == 201
    assert save(user, client_id="abc").status_code == 200
    assert db.execute("SELECT COUNT(*) FROM focus_sessions").fetchone()[0] == 1


def test_same_subject_in_different_spelling(user, db):
    for name in ("DBMS", "dbms ", " Dbms"):
        save(user, subject=name)
    assert [r["name"] for r in db.execute("SELECT name FROM subjects")] == ["DBMS"]


@pytest.mark.parametrize("body", [
    [1], None, "text", {}, {"duration": True}, {"duration": 0}, {"duration": 86401},
    {"duration": "60"}, {"duration": 60, "subject": {"a": 1}}, {"duration": 60, "subject": "x" * 61},
    {"duration": 60, "date": "nope"}, {"duration": 60, "date": "2001-01-01"},
])
def test_bad_sessions_get_a_clear_error(user, body):
    res = user.post("/save_session", json=body)
    assert res.status_code == 400 and res.json["error"]


def test_saving_logged_out(app):
    assert save(app.test_client()).status_code == 401


# ---------- Tasks, calendar and plan ----------

def test_blank_and_huge_tasks_are_refused(user, db):
    user.post("/planner", data={"task": "   "})
    user.post("/planner", data={"task": "x" * 301})
    assert user.post("/planner", data={"task": "x" * 100_000}).status_code == 413
    assert db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0


def test_plan_goes_down_as_you_study(app, user):
    user.post("/plan/free-time", data={f"day{i}": "2" for i in range(7)})
    user.post("/calendar", data={"title": "DBMS final", "subject": "DBMS", "date": day(app, 3), "hours": "4"})
    assert "0m of 4h studied" in user.get("/plan").text
    save(user, subject="dbms", duration=3600)
    page = user.get("/plan").text
    assert "1h of 4h studied" in page
    assert "DBMS · 1h" in page       # an hour of today's two is left
    assert "enough free time" not in page


def test_study_time_is_not_counted_for_two_exams(app, user):
    user.post("/plan/free-time", data={f"day{i}": "2" for i in range(7)})
    for title, n in (("Test 1", 3), ("Test 2", 6)):
        user.post("/calendar", data={"title": title, "subject": "OS", "date": day(app, n), "hours": "1"})
    save(user, subject="OS", duration=5400)
    page = user.get("/plan").text
    assert "1h of 1h studied" in page and "30m of 1h studied" in page


def test_warns_when_time_runs_out(app, user):
    user.post("/plan/free-time", data={f"day{i}": "1" for i in range(7)})
    user.post("/calendar", data={"title": "Maths", "date": day(app, 2), "hours": "5"})
    assert "3h short" in user.get("/plan").text


@pytest.mark.parametrize("hours", ["nan", "-1", "17", "lots"])
def test_bad_free_time_is_refused(user, db, hours):
    user.post("/plan/free-time", data={"day0": hours})
    assert db.execute("SELECT COUNT(*) FROM free_time").fetchone()[0] == 0


def test_page_text_is_escaped(app, user):
    user.post("/calendar", data={"title": "</script><script>x", "date": day(app, 1), "hours": "1"})
    save(user, subject="</script><script>x")
    for page in ("calendar", "plan", "performance", "dashboard", "focus"):
        assert "<script>x" not in user.get(f"/{page}").text
