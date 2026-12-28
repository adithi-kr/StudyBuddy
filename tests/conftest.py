"""Tests use a temporary database, never your real one."""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from studybuddy import create_app  # noqa: E402
from studybuddy.db import connect  # noqa: E402


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.db")})


@pytest.fixture
def db(app):
    conn = connect(app.config["DATABASE"])
    yield conn
    conn.close()


@pytest.fixture
def make_user(app):
    def make(name):
        client = app.test_client()
        form = {"username": name, "password": "correct horse"}
        assert client.post("/register", data=form).status_code == 302
        assert client.post("/login", data=form).status_code == 302
        return client
    return make


@pytest.fixture
def user(make_user):
    return make_user("adi")
