"""Shared fixtures: isolated app, database, client, and auth sessions."""

import os
import sys
from pathlib import Path
import pytest
from sqlalchemy import create_engine
from werkzeug.security import generate_password_hash

# Canonical Harness for NISER Tracker Local Database
# Rule: One import of 'app' per process. No pytest-xdist.
# Filesystem: paths are process-CWD relative; monkeypatch.chdir handles isolation.

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
os.chdir(REPO_ROOT)

import app as app_module
from database_tables import UserTable


@pytest.fixture()
def app_env(tmp_path, monkeypatch):
    """Isolated tmp CWD with a fresh SQLite DB and swapped Flask engine."""
    # Isolated CWD
    monkeypatch.chdir(tmp_path)
    (tmp_path / "DATABASE/DB").mkdir(parents=True)
    (tmp_path / "DATABASE/UPLOADS").mkdir(parents=True)
    (tmp_path / "services").symlink_to(REPO_ROOT / "services", target_is_directory=True)

    db_path = tmp_path / "DATABASE/DB/nisers.db"
    uri = f"sqlite:///{db_path}"

    # Configure app for testing
    app_module.app.config.update(
        TESTING=True, WTF_CSRF_ENABLED=False, SQLALCHEMY_DATABASE_URI=uri
    )
    # Required for raw sqlite query_db calls
    app_module.db_dir = str(tmp_path / "DATABASE")

    # The potato parse cache lives in a shared /tmp file by default; keep it
    # per-test next to the isolated CWD and start each test with a cold
    # process-lifetime map.
    import utilities.save_dict_to_db as save_dict_to_db

    monkeypatch.setattr(
        save_dict_to_db, "POTATO_PARSE_CACHE_PATH", tmp_path / "potato-parse-cache.json"
    )
    monkeypatch.setattr(save_dict_to_db, "_POTATO_PARSE_CACHE", None)

    # Flask's send_from_directory resolves relative upload folders against
    # app.root_path (repo root, pinned at import). Re-point root_path at the
    # tmp CWD so file-serving routes read the isolated DATABASE/UPLOADS,
    # and re-anchor the jinja FileSystemLoader at the repo templates dir.
    monkeypatch.setattr(app_module.app, "root_path", str(tmp_path), raising=False)
    app_module.app.jinja_loader.searchpath = [str(REPO_ROOT / "templates")]

    with app_module.app.app_context():
        # Clean up existing session/engine state
        app_module.db.session.remove()
        app_module.db.engines[None].dispose()

        # Replace engine for isolation
        app_module.db.engines[None] = create_engine(uri)
        app_module.db.create_all()

        yield app_module

        app_module.db.session.remove()
        app_module.db.engines[None].dispose()


@pytest.fixture()
def client(app_env):
    """Flask test client bound to the isolated app_env."""
    return app_env.app.test_client()


@pytest.fixture()
def user(app_env):
    """One active user "testuser", returned detached from the session."""
    with app_env.app.app_context():
        u = UserTable(
            username="testuser",
            password=generate_password_hash("pw"),
            name="Test User",
            is_active=True,
        )
        app_env.db.session.add(u)
        app_env.db.session.commit()
        username = u.username
        app_env.db.session.expunge(u)
        # Return a lightweight identity object; the ORM row stays unbound
        # once the app context exits, so we detach it proactively.
        u.username = username
        return u


@pytest.fixture()
def login(client, user):
    """Logged-in session for the seeded user, id stored as get_or_404 expects."""
    with client.session_transaction() as s:
        # user_loader = db.get_or_404(UserTable, pk) where pk is UserTable.id;
        # storing str(id) resolves the row (storing username yields the
        # documented stale-cookie 404, covered separately via ghost_login).
        s["_user_id"] = str(user.id)
        s["_fresh"] = True
    return user


@pytest.fixture()
def ghost_login(client):
    """Session referencing a nonexistent user: protected -> 404 via get_or_404."""
    with client.session_transaction() as s:
        s["_user_id"] = "ghost"
        s["_fresh"] = True


@pytest.fixture()
def auth_client(client, login):
    """Test client already authenticated via the login fixture."""
    return client
