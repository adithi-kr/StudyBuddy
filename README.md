# StudyBuddy

[![Tests](https://github.com/adithi-kr/StudyBuddy/actions/workflows/tests.yml/badge.svg)](https://github.com/adithi-kr/StudyBuddy/actions/workflows/tests.yml)

A study planner that turns exam dates and free hours into a day-by-day plan, then tracks how much you really study.

**Live app: [adi22.pythonanywhere.com](https://adi22.pythonanywhere.com)**

![Study plan with a warning that there isn't enough time](docs/screenshots/plan.png)

## Problem statement

Students know their exam dates, but not whether the hours they have left are enough. A to-do list doesn't show that, so the shortage is often noticed too late to fix.

## Objectives

- Turn exam dates, hours needed and free time into a plan that can really be followed.
- Say early, and exactly, how many hours are missing.
- Record study time reliably, and show progress from real data.

## Key features

- **Study plan:** a daily plan, soonest exam first. If time is short, important exams keep their hours the longest. It updates as you study.
- **Focus timer:** countdown with breaks. It survives a page refresh, and sessions finished offline are saved once, when the connection returns.
- **Performance:** planned against studied hours, a 12-week trend, streaks and hours per subject.
- **Task list and calendar** for everything else.
- **Accounts:** hashed passwords, a limit on wrong logins, and private data for each user.

## Technology stack

| Layer | Used |
| --- | --- |
| Backend | Python, Flask |
| Database | SQLite, plain SQL with window functions |
| Frontend | Jinja templates, CSS, JavaScript, Chart.js |
| Testing | pytest, GitHub Actions |
| Hosting | PythonAnywhere |

## System architecture

```mermaid
flowchart LR
    B[Browser<br/>pages, timer, charts] -->|forms, JSON| R[routes.py<br/>auth.py]
    B -.->|unsent sessions| L[(localStorage)]
    R --> V[validation.py]
    R --> P[plans.py]
    R --> A[analytics.py]
    P --> S[scheduler.py<br/>pure algorithm]
    P --> D[(SQLite)]
    A --> D
    R --> D
```

**Planning algorithm.** Exams are handled in date order. When the hours needed before an exam are more than the free hours, a heap finds the least important exam so far and takes time from it. The rest is laid out soonest exam first. This takes O(n log n + d) for n exams and d days. A test compares it with trying every possible split, on 400 random cases.

**Queries.** The index for daily totals holds every column the query needs. On 500,000 made-up sessions, the query went from about 13 ms to 0.006 ms (`python scripts/benchmark.py`).

## Folder structure

```
app.py                    starts the app
studybuddy/
  routes.py  auth.py      pages; sign up, log in, login limits
  validation.py           checks on user input
  scheduler.py            planning algorithm, no Flask or database code
  plans.py  analytics.py  data for the plan; SQL for streaks and trends
  db.py                   connection, migrations, backup before upgrades
templates/  static/       pages, styles, scripts
tests/                    55 tests
scripts/benchmark.py      query timing
```

## Database design

```mermaid
erDiagram
    users ||--o{ subjects : has
    users ||--o{ tasks : has
    users ||--o{ events : has
    users ||--o{ focus_sessions : has
    users ||--o{ free_time : "one per weekday"
    subjects |o--o{ events : "studied for"
    subjects |o--o{ focus_sessions : "spent on"
    users { int id PK
        text username
        text password "hash" }
    subjects { int id PK
        int user_id FK
        text name
        text name_key "unique per user" }
    events { int id PK
        int user_id FK
        int subject_id FK
        text title
        text date
        int important
        int minutes_needed }
    focus_sessions { int id PK
        int user_id FK
        int subject_id FK
        text date
        int duration "seconds"
        text client_id "unique per user" }
    free_time { int user_id PK
        int weekday PK
        int minutes }
    tasks { int id PK
        int user_id FK
        text task
        int done }
```

- `name_key` makes "DBMS" and "dbms " the same subject.
- `client_id` is created in the browser, so sending a session twice saves it once.
- `failed_logins` (not shown) holds recent wrong tries for the login limit.

## Installation

Requires Python 3.10 or newer.

```bash
git clone https://github.com/adithi-kr/StudyBuddy.git
cd StudyBuddy
python3 -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Local setup

Nothing else is needed: the database is created on first run. These environment variables are optional.

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Keeps people logged in across restarts. Set it on a real server. |
| `TIMEZONE` | Decides when a new day starts (default `Asia/Kolkata`) |
| `DATABASE_PATH` | Database file (default `studybuddy.db`) |

## Run the app

```bash
python app.py
```

Open http://127.0.0.1:5000 and create an account.

## Screenshots

| Dashboard | Performance |
| --- | --- |
| ![Dashboard](docs/screenshots/dashboard.png) | ![Performance charts](docs/screenshots/performance.png) |

| Focus timer |
| --- |
| ![Focus timer](docs/screenshots/focus.png) |

All data shown is made up.

## Testing

```bash
pip install -r requirements-dev.txt
python -m pytest
```

The tests cover the algorithm, SQL reports, database upgrades, input checks and access between users. They also run on GitHub after every push.

## Future enhancements

- Reminders before exams and planned sessions
- Password reset (accounts have no email address yet)
- Export of the plan to other calendars
- Editing events, not only adding and deleting them

## Author and contributing

Built by **Adithi K R**, Computer Science student at New Horizon College of Engineering, Bangalore. GitHub: [@adithi-kr](https://github.com/adithi-kr)

Bug reports and suggestions are welcome as [issues](https://github.com/adithi-kr/StudyBuddy/issues). For a code change, open an issue first, keep the pull request to one topic, and make sure `python -m pytest` passes. To report a security problem, see [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
