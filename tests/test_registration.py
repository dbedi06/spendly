import re
from pathlib import Path

import pytest
from werkzeug.security import check_password_hash

import app as app_module
import database.db as db

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"

VALID = {"name": "Alice", "email": "alice@example.com", "password": "secret123"}


def user_rows():
    conn = db.get_db()
    try:
        return conn.execute("SELECT * FROM users").fetchall()
    finally:
        conn.close()


def post(client, **overrides):
    return client.post("/register", data={**VALID, **overrides})


def test_uses_temp_db(app, tmp_path):
    assert db.DB_PATH.startswith(str(tmp_path))


def test_get_register_renders_form(client):
    resp = client.get("/register")
    assert resp.status_code == 200
    assert b"Create your account" in resp.data
    assert b'action="/register"' in resp.data


def test_success_redirects_to_login(client):
    resp = post(client)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_success_shows_flash_on_login(client):
    resp = client.post("/register", data=VALID, follow_redirects=True)
    assert resp.status_code == 200
    assert b"Account created" in resp.data
    assert b"auth-success" in resp.data


def test_stores_normalised_email_name_and_hash(client):
    post(client, name="  Alice  ", email="  Alice@Example.COM ")
    rows = user_rows()
    assert len(rows) == 1
    row = rows[0]
    assert row["name"] == "Alice"
    assert row["email"] == "alice@example.com"
    assert row["password_hash"] != VALID["password"]
    assert row["password_hash"].startswith(("scrypt:", "pbkdf2:"))
    assert check_password_hash(row["password_hash"], VALID["password"])


def test_duplicate_email_rejected_case_insensitive(client):
    post(client)
    resp = post(client, email="ALICE@example.com")
    assert resp.status_code == 200
    assert b"An account with that email already exists." in resp.data
    assert len(user_rows()) == 1


def test_integrity_error_handled(client, monkeypatch):
    db.create_user("Alice", VALID["email"], VALID["password"])
    monkeypatch.setattr(app_module, "get_user_by_email", lambda email: None)
    resp = post(client)
    assert resp.status_code == 200
    assert b"An account with that email already exists." in resp.data
    assert len(user_rows()) == 1


@pytest.mark.parametrize(
    "field,value",
    [("name", ""), ("email", ""), ("password", ""), ("name", "   ")],
)
def test_missing_field_rejected(client, field, value):
    resp = post(client, **{field: value})
    assert resp.status_code == 200
    assert b"All fields are required." in resp.data
    assert user_rows() == []


def test_email_without_at_rejected(client):
    resp = post(client, email="alice.example.com")
    assert resp.status_code == 200
    assert b"Please enter a valid email address." in resp.data
    assert user_rows() == []


def test_short_password_rejected(client):
    resp = post(client, password="1234567")
    assert resp.status_code == 200
    assert b"Password must be at least 8 characters." in resp.data
    assert user_rows() == []


def test_eight_char_password_accepted(client):
    resp = post(client, password="12345678")
    assert resp.status_code == 302
    assert len(user_rows()) == 1


def test_password_not_stripped(client):
    resp = post(client, password="  pass12")
    assert resp.status_code == 302
    assert check_password_hash(user_rows()[0]["password_hash"], "  pass12")


def test_validation_order(client):
    resp = post(client, name="", password="short")
    assert b"All fields are required." in resp.data
    assert b"Password must be at least 8 characters." not in resp.data


def test_form_repopulated_without_password(client):
    resp = post(client, password="short77")
    assert b'value="Alice"' in resp.data
    assert b'value="alice@example.com"' in resp.data
    assert b"short77" not in resp.data


def test_templates_have_no_hardcoded_urls():
    pattern = re.compile(r'(href|action|src)="/')
    offenders = [
        p.name for p in TEMPLATES_DIR.glob("*.html") if pattern.search(p.read_text())
    ]
    assert offenders == []
