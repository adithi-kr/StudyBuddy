"""Starts StudyBuddy. PythonAnywhere imports `app` from this file."""
import os

from studybuddy import create_app

app = create_app()

if __name__ == "__main__":
    # Debug mode is off unless you ask for it: FLASK_DEBUG=1 python app.py
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
