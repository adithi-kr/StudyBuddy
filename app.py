import os
import re
import secrets
import sqlite3
from datetime import datetime

from flask import Flask, jsonify, redirect, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash


app = Flask(__name__)
# Set SECRET_KEY in the environment for a stable key; otherwise a random
# one is generated each start (everyone gets logged out on restart).
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
# Browsers won't send the login cookie with POSTs coming from other sites,
# so another page can't add, change or delete a user's data.
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

HASH_METHOD = "pbkdf2:sha256"
HASH_PATTERN = re.compile(r"^(pbkdf2|scrypt):[^$]+\$[^$]+\$[0-9a-f]+$")


def get_db():
    conn = sqlite3.connect("studybuddy.db")
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()

    conn.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY,
        username TEXT,
        password TEXT
    )
    """)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS tasks(
        id INTEGER PRIMARY KEY,
        user_id INTEGER,
        task TEXT,
        done INTEGER
    )
    """)

    conn.execute("""
CREATE TABLE IF NOT EXISTS focus_sessions(
    id INTEGER PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    duration INTEGER,
    subject TEXT
)
""")

    conn.execute("""
CREATE TABLE IF NOT EXISTS calendar(
    id INTEGER PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    subject TEXT,
    important INTEGER
)
""")

    conn.commit()
    hash_old_passwords(conn)
    conn.close()


def hash_old_passwords(conn):
    """Replace passwords saved as plain text by older versions with hashes."""
    conn.execute("BEGIN IMMEDIATE")
    old = [
        row for row in conn.execute("SELECT id, password FROM users").fetchall()
        if row["password"] and not HASH_PATTERN.match(row["password"])
    ]
    for row in old:
        conn.execute(
            "UPDATE users SET password=? WHERE id=?",
            (generate_password_hash(row["password"], method=HASH_METHOD), row["id"])
        )
    conn.commit()

    if old:
        # rebuild the file so the old plain text isn't left in unused space
        conn.execute("VACUUM")


@app.route('/')
def home():
    return render_template("login.html")


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']

        if not username or not password:
            return render_template("register.html", error="Please enter a username and password.")

        conn = get_db()
        # only inserts if nobody has this username yet
        added = conn.execute(
            "INSERT INTO users(username,password) SELECT ?,? "
            "WHERE NOT EXISTS (SELECT 1 FROM users WHERE username=?)",
            (username, generate_password_hash(password, method=HASH_METHOD), username)
        ).rowcount
        conn.commit()
        conn.close()

        if not added:
            return render_template("register.html", error="That username is taken. Try another one!")

        return redirect('/login_page')
    return render_template("register.html")


@app.route('/login', methods=['POST'])
def login():
    username = request.form['username']
    password = request.form['password']

    conn = get_db()
    # older versions allowed the same username twice, so check every match
    matches = conn.execute(
        "SELECT * FROM users WHERE username IN (?,?) ORDER BY id",
        (username, username.strip())
    ).fetchall()
    conn.close()

    user = next(
        (u for u in matches if check_password_hash(u['password'], password)), None)

    if user:
        session.clear()
        session['user_id'] = user['id']
        session['username'] = user['username']
        return redirect('/dashboard')
    else:
        return render_template("login_form.html", error="Wrong username or password. Try again!")


@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')


@app.route('/login_page')
def login_page():
    return render_template("login_form.html")


@app.route('/dashboard')
def dashboard():
    user_id = session.get('user_id')
    if not user_id:
        return redirect('/')

    conn = get_db()
    today = datetime.now().strftime("%Y-%m-%d")

    pending = conn.execute(
        "SELECT COUNT(*) FROM tasks WHERE user_id=? AND done=0", (user_id,)
    ).fetchone()[0]
    today_sec = conn.execute(
        "SELECT COALESCE(SUM(duration),0) FROM focus_sessions WHERE user_id=? AND date=?",
        (user_id, today)
    ).fetchone()[0]
    total_sec = conn.execute(
        "SELECT COALESCE(SUM(duration),0) FROM focus_sessions WHERE user_id=?",
        (user_id,)
    ).fetchone()[0]
    upcoming = conn.execute(
        "SELECT * FROM calendar WHERE user_id=? AND date>=? ORDER BY date LIMIT 5",
        (user_id, today)
    ).fetchall()
    conn.close()

    stats = {
        "pending": pending,
        "today_min": round(today_sec / 60),
        "total_hours": round(total_sec / 3600, 1),
    }

    return render_template("dashboard.html", stats=stats, upcoming=upcoming)


@app.route('/planner', methods=['GET', 'POST'])
def planner():
    user_id = session.get('user_id')
    if not user_id:
        return redirect('/')

    conn = get_db()

    if request.method == 'POST':
        task = request.form['task']
        conn.execute(
            "INSERT INTO tasks(user_id,task,done) VALUES(?,?,0)",
            (user_id, task)
        )
        conn.commit()
        conn.close()
        # redirect so refreshing the page doesn't add the task again
        return redirect('/planner')

    tasks = conn.execute(
        "SELECT * FROM tasks WHERE user_id=?",
        (user_id,)
    ).fetchall()

    conn.close()

    return render_template("planner.html", tasks=tasks)


@app.route('/toggle/<int:task_id>', methods=['POST'])
def toggle(task_id):
    user_id = session.get('user_id')
    if not user_id:
        return redirect('/')

    conn = get_db()

    conn.execute("""
        UPDATE tasks
        SET done = CASE
            WHEN done = 1 THEN 0
            ELSE 1
        END
        WHERE id = ? AND user_id = ?
    """, (task_id, user_id))

    conn.commit()
    conn.close()

    return redirect('/planner')


@app.route('/delete/<int:task_id>', methods=['POST'])
def delete(task_id):
    user_id = session.get('user_id')
    if not user_id:
        return redirect('/')

    conn = get_db()

    conn.execute(
        "DELETE FROM tasks WHERE id=? AND user_id=?",
        (task_id, user_id)
    )

    conn.commit()
    conn.close()

    return redirect('/planner')


@app.route('/performance')
def performance():
    user_id = session.get('user_id')
    if not user_id:
        return redirect('/')

    conn = get_db()

    study_data = conn.execute("""
        SELECT date, subject, SUM(duration) as total_time
        FROM focus_sessions
        WHERE user_id=?
        GROUP BY date, subject
        ORDER BY date
    """, (user_id,)).fetchall()

    charts = {}

    for row in study_data:

        date = row['date']
        subject = row['subject']
        hours = round(row['total_time'] / 3600, 2)

        if date not in charts:
            charts[date] = []

        charts[date].append({
            "subject": subject,
            "hours": hours
        })

    conn.close()

    return render_template(
        "performance.html",
        charts=charts
    )


@app.route('/calendar', methods=['GET', 'POST'])
def calendar():
    user_id = session.get('user_id')
    if not user_id:
        return redirect('/')

    conn = get_db()

    if request.method == 'POST':
        date = request.form.get('date')
        subject = request.form.get('subject')
        important = 1 if request.form.get('important') == 'on' else 0

        try:
            datetime.strptime(date or "", "%Y-%m-%d")
        except ValueError:
            date = None

        if date and subject:
            conn.execute(
                "INSERT INTO calendar(user_id,date,subject,important) VALUES(?,?,?,?)",
                (user_id, date, subject, important)
            )
            conn.commit()
        conn.close()
        return redirect('/calendar')

    rows = conn.execute(
        "SELECT * FROM calendar WHERE user_id=?",
        (user_id,)
    ).fetchall()

    # ✅ MUST BE INSIDE FUNCTION
    events = [dict(row) for row in rows]

    conn.close()

    return render_template("calendar.html", events=events)


@app.route('/focus')
def focus():
    if not session.get('user_id'):
        return redirect('/')
    return render_template("focus.html")


@app.route('/save_session', methods=['POST'])
def save_session():
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({"status": "error"}), 401

    data = request.get_json()
    duration = data.get('duration')
    subject = data.get('subject')

    # seconds, up to one full day
    if type(duration) is not int or not 0 < duration <= 86400:
        return jsonify({"status": "error"}), 400

    date = datetime.now().strftime("%Y-%m-%d")

    conn = get_db()
    conn.execute(
        "INSERT INTO focus_sessions(user_id,date,duration,subject) VALUES(?,?,?,?)",
        (user_id, date, duration, subject)
    )
    conn.commit()
    conn.close()

    return jsonify({"status": "success"})


# Runs on import too, so it also happens on hosts like PythonAnywhere
init_db()


if __name__ == '__main__':
    # Debug mode is off unless you ask for it: FLASK_DEBUG=1 python app.py
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
