import os
import secrets
from flask import jsonify
import sqlite3
from flask import Flask, render_template, request, redirect, session
from datetime import datetime


app = Flask(__name__)
# Set SECRET_KEY in the environment for a stable key; otherwise a random
# one is generated each start (everyone gets logged out on restart).
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)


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
    conn.close()


@app.route('/')
def home():
    return render_template("login.html")


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_db()
        conn.execute(
            "INSERT INTO users(username,password) VALUES(?,?)", (username, password))
        conn.commit()
        conn.close()

        return redirect('/')
    return render_template("register.html")


@app.route('/login', methods=['POST'])
def login():
    username = request.form['username']
    password = request.form['password']

    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE username=? AND password=?", (username, password)).fetchone()
    conn.close()

    if user:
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

    tasks = conn.execute(
        "SELECT * FROM tasks WHERE user_id=?",
        (user_id,)
    ).fetchall()

    conn.close()

    return render_template("planner.html", tasks=tasks)


@app.route('/toggle/<int:task_id>')
def toggle(task_id):

    conn = get_db()

    conn.execute("""
        UPDATE tasks
        SET done = CASE
            WHEN done = 1 THEN 0
            ELSE 1
        END
        WHERE id = ?
    """, (task_id,))

    conn.commit()
    conn.close()

    return redirect('/planner')


@app.route('/delete/<int:task_id>')
def delete(task_id):

    conn = get_db()

    conn.execute(
        "DELETE FROM tasks WHERE id=?",
        (task_id,)
    )

    conn.commit()
    conn.close()

    return redirect('/planner')


@app.route('/performance')
def performance():
    conn = get_db()
    user_id = session.get('user_id')

    if not user_id:
        return redirect('/')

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

        if date and subject:
            conn.execute(
                "INSERT INTO calendar(user_id,date,subject,important) VALUES(?,?,?,?)",
                (user_id, date, subject, important)
            )
            conn.commit()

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
    return render_template("focus.html")


@app.route('/save_session', methods=['POST'])
def save_session():
    data = request.get_json()
    duration = data.get('duration')
    subject = data.get('subject')   # ✅ NEW

    user_id = session.get('user_id')
    if not user_id:
        return jsonify({"status": "error"})

    date = datetime.now().strftime("%Y-%m-%d")

    conn = get_db()
    conn.execute(
        "INSERT INTO focus_sessions(user_id,date,duration,subject) VALUES(?,?,?,?)",
        (user_id, date, duration, subject)
    )
    conn.commit()
    conn.close()

    return jsonify({"status": "success"})


if __name__ == '__main__':
    with app.app_context():
        init_db()
    app.run(debug=True)
