"""Sign up, log in and log out."""
import functools
import time

from flask import Blueprint, g, jsonify, redirect, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from .db import HASH_METHOD, get_db
from .validation import BadInput, text

bp = Blueprint("auth", __name__)

MAX_FAILED = 8
WINDOW_SECONDS = 15 * 60


def login_required(view):
    """Send visitors to the home page; give views the user as g.user_id."""
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        user_id = session.get("user_id")
        if not user_id or not get_db().execute(
            "SELECT 1 FROM users WHERE id=?", (user_id,)
        ).fetchone():
            session.clear()
            if request.is_json:
                return jsonify(error="Please log in again."), 401
            return redirect("/")
        g.user_id = user_id
        return view(*args, **kwargs)
    return wrapped


@bp.get("/")
def home():
    return render_template("login.html")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    password = request.form.get("password", "")
    try:
        username = text(request.form.get("username"), "Username", 40)
        if len(password) < 8:
            raise BadInput("Use a password with at least 8 characters.")
    except BadInput as e:
        return render_template("register.html", error=str(e)), 400

    # One statement, so two people can't take the same name at the same moment
    added = get_db().execute(
        "INSERT INTO users(username, password) SELECT ?,? "
        "WHERE NOT EXISTS (SELECT 1 FROM users WHERE username=?)",
        (username, generate_password_hash(password, method=HASH_METHOD), username),
    ).rowcount
    if not added:
        return render_template(
            "register.html", error="That username is taken. Try another one!"), 409
    return redirect("/login_page")


@bp.get("/login_page")
def login_page():
    return render_template("login_form.html")


@bp.post("/login")
def login():
    typed = request.form.get("username", "")
    password = request.form.get("password", "")
    name = typed.strip()
    # A failed-login row never needs to store more than this
    limit_key = name[:100]
    now = int(time.time())
    conn = get_db()

    conn.execute("DELETE FROM failed_logins WHERE at < ?", (now - WINDOW_SECONDS,))
    # Count this try before checking it, so many tries at once can't slip through
    conn.execute("INSERT INTO failed_logins(username, at) VALUES(?,?)", (limit_key, now))
    tries = conn.execute(
        "SELECT COUNT(*) FROM failed_logins WHERE username=?", (limit_key,)
    ).fetchone()[0]
    if tries > MAX_FAILED:
        return render_template(
            "login_form.html",
            error="Too many wrong tries. Please wait 15 minutes and try again."), 429

    # Older versions allowed the same username twice, so check every match
    matches = conn.execute(
        "SELECT * FROM users WHERE username IN (?,?) ORDER BY id", (typed, name)
    ).fetchall()
    user = next((u for u in matches if check_password_hash(u["password"], password)), None)
    if not user:
        return render_template(
            "login_form.html", error="Wrong username or password. Try again!"), 401

    conn.execute("DELETE FROM failed_logins WHERE username=?", (limit_key,))
    session.clear()
    session["user_id"] = user["id"]
    session["username"] = user["username"]
    return redirect("/dashboard")


@bp.get("/logout")
def logout():
    session.clear()
    return redirect("/")
