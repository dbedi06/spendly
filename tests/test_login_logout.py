import pytest

import database.db as db

EMAIL = "alice@example.com"
PASSWORD = "secret123"


@pytest.fixture
def user(app):
    db.create_user("Alice", EMAIL, PASSWORD)
    return db.get_user_by_email(EMAIL)


def login(client, email=EMAIL, password=PASSWORD, **kwargs):
    return client.post(
        "/login", data={"email": email, "password": password}, **kwargs
    )


def test_get_login_renders_form(client):
    resp = client.get("/login")
    assert resp.status_code == 200
    assert b"Welcome back" in resp.data
    assert b'action="/login"' in resp.data


def test_success_redirects_to_profile(client, user):
    resp = login(client)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


def test_login_email_case_insensitive(client, user):
    resp = login(client, email="  Alice@Example.COM ")
    assert resp.status_code == 302


def test_session_holds_only_id_and_name(client, user):
    login(client)
    with client.session_transaction() as sess:
        assert dict(sess) == {"user_id": user["id"], "user_name": "Alice"}


def test_login_clears_leftover_session(client, user):
    with client.session_transaction() as sess:
        sess["stale"] = "value"
    login(client)
    with client.session_transaction() as sess:
        assert "stale" not in sess


@pytest.mark.parametrize(
    "email,password",
    [(EMAIL, "wrongpass1"), ("nobody@example.com", PASSWORD)],
)
def test_invalid_credentials(client, user, email, password):
    resp = login(client, email=email, password=password)
    assert resp.status_code == 200
    assert b"Invalid email or password." in resp.data
    assert f'value="{email}"'.encode() in resp.data
    assert password.encode() not in resp.data
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_password_not_stripped(client, user):
    resp = login(client, password=f" {PASSWORD} ")
    assert b"Invalid email or password." in resp.data


@pytest.mark.parametrize("email,password", [("", PASSWORD), (EMAIL, "")])
def test_missing_fields(client, user, email, password):
    resp = login(client, email=email, password=password)
    assert resp.status_code == 200
    assert b"Email and password are required." in resp.data


def test_navbar_reflects_login_state(client, user):
    resp = client.get("/")
    assert b"Sign in" in resp.data
    assert b"Sign out" not in resp.data

    login(client)
    resp = client.get("/profile")
    assert b'class="nav-user">Alice<' in resp.data
    assert b'href="/logout"' in resp.data
    assert b"Get started" not in resp.data

    client.get("/logout")
    resp = client.get("/")
    assert b"Sign in" in resp.data
    assert b"Sign out" not in resp.data


def test_logout_redirects_with_flash(client, user):
    login(client)
    resp = client.get("/logout", follow_redirects=True)
    assert resp.request.path == "/"
    assert b"You have been signed out." in resp.data
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_logout_when_not_signed_in(client):
    resp = client.get("/logout")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")


def test_register_then_login(client):
    client.post(
        "/register",
        data={"name": "Bob", "email": "bob@example.com", "password": "hunter222"},
    )
    resp = login(client, email="bob@example.com", password="hunter222")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


@pytest.mark.parametrize("method", ["get", "post"])
@pytest.mark.parametrize("path", ["/login", "/register"])
def test_signed_in_user_redirected_from_auth_pages(client, user, method, path):
    login(client)
    resp = getattr(client, method)(
        path, data={"name": "Eve", "email": "eve@example.com", "password": "secret123"}
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")
    assert db.get_user_by_email("eve@example.com") is None
    with client.session_transaction() as sess:
        assert sess["user_id"] == user["id"]


def test_signed_in_user_redirected_from_landing(client, user):
    login(client)
    resp = client.get("/")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


def test_flash_rendered_once(client):
    client.post(
        "/register",
        data={"name": "Bob", "email": "bob@example.com", "password": "hunter222"},
    )
    resp = client.get("/login")
    assert resp.data.count(b"Account created") == 1
