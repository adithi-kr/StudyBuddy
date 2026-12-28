"""StudyBuddy: planner, focus timer, study plan and progress charts."""
import os
import secrets
from pathlib import Path

from flask import Flask, render_template

from . import auth, db, routes
from .dates import nice_date, nice_minutes

ROOT = Path(__file__).resolve().parent.parent


def create_app(config=None):
    app = Flask(
        __name__,
        template_folder=str(ROOT / "templates"),
        static_folder=str(ROOT / "static"),
    )
    app.config.update(
        # Set SECRET_KEY in the environment for a stable key; otherwise a random
        # one is generated each start (everyone gets logged out on restart).
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        DATABASE=os.environ.get("DATABASE_PATH", "studybuddy.db"),
        TIMEZONE=os.environ.get("TIMEZONE", "Asia/Kolkata"),
        # Browsers won't send the login cookie with POSTs coming from other
        # sites, so another page can't add, change or delete a user's data.
        SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    app.config.update(config or {})

    app.register_blueprint(auth.bp)
    app.register_blueprint(routes.bp)
    app.teardown_appcontext(db.close_db)
    app.add_template_filter(nice_date)
    app.add_template_filter(nice_minutes)
    app.add_template_global(zip)

    @app.errorhandler(404)
    def not_found(_):
        return render_template("error.html", message="We couldn't find that page."), 404

    @app.errorhandler(413)
    def too_large(_):
        return render_template("error.html", message="That was too long to save."), 413

    db.migrate(app.config["DATABASE"])
    return app
