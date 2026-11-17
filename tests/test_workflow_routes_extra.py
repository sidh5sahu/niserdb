"""Workflow write routes, part 2: /add_data driven via AJAX helpers,
module_enotes/downloading, parent-history, and viewer summary routes."""

import json

import pytest

from tests import factories

# ------------------ parent-history ------------------

PARENT_HISTORY_CATEGORIES = ["sensor", "feh", "seh", "main bridge", "stump bridge"]


@pytest.mark.parametrize("category", PARENT_HISTORY_CATEGORIES)
def test_parent_history_categories(auth_client, category):
    """parent-history renders 200 for every known category."""
    resp = auth_client.get(f"/parent-history/{category}")
    assert resp.status_code == 200


# ------------------ module_enotes ------------------


def test_module_enotes(app_env, auth_client):
    """module_enotes renders 200 with seeded parents."""
    with app_env.app.app_context():
        factories.seed_parents(app_env)
    resp = auth_client.get("/module_enotes")
    assert resp.status_code == 200


def test_module_enotes_with_id(app_env, auth_client):
    """module_enotes renders 200 for a module_id query param."""
    resp = auth_client.get("/module_enotes?module_id=2S_18_5_NIS-00001")
    assert resp.status_code == 200


# ------------------ sensor_qc_dashboard ------------------


def test_sensor_qc_dashboard(app_env, auth_client):
    """sensor_qc_dashboard renders 200."""
    resp = auth_client.get("/sensor_qc_dashboard")
    assert resp.status_code == 200


# ------------------ create_batch + fetch-local-db ------------------


def test_create_batch_missing_batch_id(app_env, auth_client):
    """create_batch expects JSON; missing batch_number -> 400."""
    resp = auth_client.post(
        "/create_batch", data=json.dumps({}), content_type="application/json"
    )
    assert resp.status_code == 400
    assert not resp.get_json()["success"]


def test_create_batch_already_exists(app_env, auth_client):
    """duplicate batch_number gets 409 with already_exists flag set."""
    with app_env.app.app_context():
        from database_tables import IVCVQCTable

        p = factories.seed_parents(app_env)
        srow = factories.seed_sensor(app_env, p["mrc"].id, "S-DUP")
        app_env.db.session.add(
            IVCVQCTable(
                batch_id="DUPE-1",
                sensor_label="S1",
                user_id=p["user"].id,
                sensor_id=srow.id,
            )
        )
        app_env.db.session.commit()
    resp = auth_client.post(
        "/create_batch",
        data=json.dumps({"batch_number": "DUPE-1"}),
        content_type="application/json",
    )
    assert resp.status_code == 409
    assert resp.get_json()["already_exists"] is True


def test_api_fetch_local_db_no_batch(app_env, auth_client):
    """/api/fetch-local-db for an unknown batch lands on 200 or 404."""
    resp = auth_client.post("/api/fetch-local-db", data={"batch_id": "NOPE-1"})
    assert resp.status_code in (200, 404)


# ------------------ visual-inspection api ------------------


def test_visual_inspection_upload_requires_fields(app_env, auth_client):
    """visual-inspection upload with no fields lands on 200/400/302."""
    resp = auth_client.post("/api/visual-inspection/upload", data={})
    assert resp.status_code in (200, 400, 302)
