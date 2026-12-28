# 📚 StudyBuddy

A cosy study companion web app built with Flask and SQLite. Plan your tasks, run focus sessions, track how long you study, and keep exams on a calendar, with a little black cat walking along the bottom of the screen to keep you company.

**🌐 Live app: [adi22.pythonanywhere.com](https://adi22.pythonanywhere.com)**

## Features

- **Study plan**: give an exam a date and the hours it needs, and get a day-by-day plan that fits your free time. If there isn't enough time, it says how many hours you're short.
- **Focus Timer**: a Pomodoro-style countdown with breaks. It survives a refresh, and sessions finished offline are saved when you're back online.
- **Performance**: planned against studied hours, a 12-week trend, streaks and hours per subject.
- **Study Planner**: a notebook-style to-do list with a progress bar.
- **Calendar**: a monthly view for exams and deadlines.
- **Cat buddy** 🐈‍⬛: follows your cursor, naps when you're idle, and cheers you on. You can hide it from the footer.

## Run locally

```bash
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000. The database (`studybuddy.db`) is created on first run. An older database is upgraded automatically, after a backup copy is made next to it.

| Setting (environment variable) | Purpose |
|---|---|
| `SECRET_KEY` | Keeps people logged in across restarts. Create one with `python -c "import secrets; print(secrets.token_hex(32))"` |
| `TIMEZONE` | Decides when a new day starts (default `Asia/Kolkata`) |
| `DATABASE_PATH` | Where the database lives (default `studybuddy.db`) |

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

They also run on GitHub after every push.

## How it's built

```
app.py                    starts the app
studybuddy/routes.py      pages
studybuddy/auth.py        sign up, log in, login limits
studybuddy/validation.py  checks on user input
studybuddy/scheduler.py   study plan algorithm (no Flask or database code)
studybuddy/plans.py       loads data for the plan
studybuddy/analytics.py   SQL for streaks, trends and totals
studybuddy/db.py          connection and database upgrades
```

**Study plan algorithm.** Exams are handled in date order. When the hours needed before an exam are more than the free hours, a heap finds the least important exam so far and takes time from it. The hours that remain are laid out soonest exam first. This takes O(n log n + d) for n exams and d days. A test compares it with a slow version that tries every possible split, on 400 random cases.

**Queries.** Streaks use a window function (gaps and islands). The query for daily totals reads only an index. With 500,000 made-up sessions, it went from about 13 ms to 0.006 ms (`python scripts/benchmark.py`).

**No double saves.** The browser gives each session its own id, and the database accepts an id only once, so retrying after a lost connection is safe.

## Tech stack

Python · Flask · SQLite · HTML/CSS · JavaScript · Chart.js · pytest
