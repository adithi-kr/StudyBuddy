# 📚 StudyBuddy

A cosy study companion web app built with Flask and SQLite. Plan your tasks, run focus sessions, track how long you study, and keep exams on a calendar, with a little black cat walking along the bottom of the screen to keep you company.

**🌐 Live app: [adi22.pythonanywhere.com](https://adi22.pythonanywhere.com)**

## Features

- **Study Planner**: a notebook-style to-do list with a progress bar.
- **Focus Timer**: a Pomodoro-style countdown with a progress ring and 5-minute breaks. Finished sessions are saved by subject.
- **Performance**: bar charts of hours studied per subject for each day.
- **Calendar**: a monthly view for exams and deadlines. Important days are highlighted.
- **Dashboard**: tasks left, minutes focused today, total hours, and upcoming events.
- **Cat buddy** 🐈‍⬛: follows your cursor, naps when you're idle, and cheers you on when you click it. You can hide it from the footer.

## Run locally

```bash
pip install flask
python app.py
```

Then open http://127.0.0.1:5000. The SQLite database (`studybuddy.db`) is created automatically on first run.

To stay logged in across restarts, set a secret key first:

```bash
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
```

## Tech stack

Python · Flask · SQLite · HTML/CSS · JavaScript · Chart.js
