"""Auth route tests: /, /login, /logout, stale-cookie behavior."""

import pytest
from werkzeug.security import generate_password_hash

from types import SimpleNamespace as NS

from database_tables import UserTable


@pytest.fixture
def inactive_user(app_env):
    """Inactive user committed and expunged; returns username namespace."""
    with app_env.app.app_context():
        u = UserTable(
            username="sleeper",
            password=generate_password_hash("pw"),
            name="S",
            is_active=False,
        )
        app_env.db.session.add(u)
        app_env.db.session.commit()
        name = u.username
        app_env.db.session.expunge(u)
        return NS(username=name)


# ------------------ / ------------------


def test_root_anonymous_redirects_to_login(client):
    """Anonymous `/` responds 200 or redirects without crashing."""
    resp = client.get("/")
    # `/` renders index when anonymous (route `home` at app.py:456)
    assert resp.status_code in (200, 302)


def test_root_authenticated(client, user):
    """Authenticated `/` responds 200 or redirects without crashing."""
    with client.session_transaction() as s:
        s["_user_id"] = str(user.id)
        s["_fresh"] = True
    resp = client.get("/")
    assert resp.status_code in (200, 302)


# ------------------ /login ------------------


def test_login_get(client):
    """GET /login renders the login page with status 200."""
    resp = client.get("/login")
    assert resp.status_code == 200


def test_login_post_success_redirects(client, user):
    """Valid credentials log in and redirect to /home."""
    resp = client.post("/login", data={"username": user.username, "password": "pw"})
    assert resp.status_code == 302
    # default destination is the `secrets` (/home) endpoint
    assert resp.headers["Location"].endswith("/home")


def test_login_post_success_with_next(client, user):
    """Valid login honors the `next` parameter and redirects to /stations."""
    resp = client.post(
        "/login",
        data={"username": user.username, "password": "pw", "next": "/stations"},
    )
    assert resp.status_code == 302
    assert "/stations" in resp.headers["Location"]


def test_login_post_wrong_password(client, user):
    """Wrong password re-renders login with "Invalid username or password"."""
    resp = client.post("/login", data={"username": user.username, "password": "wrong"})
    assert resp.status_code == 200
    assert b"Invalid username or password" in resp.data


def test_login_post_unknown_user(client):
    """Unknown username re-renders with "Invalid username or password"."""
    resp = client.post("/login", data={"username": "nope", "password": "x"})
    assert resp.status_code == 200
    assert b"Invalid username or password" in resp.data


def test_login_post_inactive_user(client, inactive_user):
    """Inactive-account login is refused with "Your account is inactive"."""
    resp = client.post(
        "/login", data={"username": inactive_user.username, "password": "pw"}
    )
    assert resp.status_code == 200
    assert b"Your account is inactive" in resp.data


# ------------------ /logout ------------------


def test_logout_requires_login(client):
    """Anonymous /logout is redirected to login (302)."""
    resp = client.get("/logout", follow_redirects=False)
    assert resp.status_code == 302  # login_manager redirects to login


def test_logout_clears_session(client, user):
    """After /logout the session no longer authenticates for /home."""
    with client.session_transaction() as s:
        s["_user_id"] = str(user.id)
        s["_fresh"] = True
    resp = client.get("/logout", follow_redirects=False)
    assert resp.status_code == 302
    # session no longer authenticates
    resp = client.get("/home", follow_redirects=False)
    assert resp.status_code in (302, 404)


# ------------------ stale cookie -> user_loader 404 ------------------


def test_stale_session_404(client):
    """Session cookie referencing a deleted/nonexistent user: any
    @login_required route 404s because user_loader uses get_or_404."""
    with client.session_transaction() as s:
        s["_user_id"] = "99999"
        s["_fresh"] = True
    resp = client.get("/home")
    assert resp.status_code == 404
