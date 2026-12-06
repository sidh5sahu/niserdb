"""Readonly viewer route tests: anonymous/authenticated, empty/seeded."""

import pytest

from tests import factories

VIEWER_ROUTES = [
    "/home",
    "/workflow_editor",
    "/workflow_viewer",
    "/sensor_summary_all",
    "/module_summary_all",
    "/module_enotes",
    "/cp_summary",
    "/module_pipeline",
    "/sensor_pipeline",
    "/skeleton_pipeline",
    "/inventory",
    "/stations",
    "/potato_viewer",
    "/sensor_qc_dashboard",
]

MATERIAL_CATEGORIES = [
    "sensor",
    "feh",
    "seh",
    "glue",
    "kapton strips",
    "bond wire",
    "wire bonder wedge tool",
    "jig",
    "main bridge",
    "stump bridge",
    "module carrier",
    "ground balancer",
    "vtrx",
]


@pytest.mark.parametrize("route", VIEWER_ROUTES)
def test_viewer_anonymous_redirects(client, route):
    resp = client.get(route, follow_redirects=False)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


@pytest.mark.parametrize("route", VIEWER_ROUTES)
def test_viewer_authenticated_empty_db(auth_client, route):
    resp = auth_client.get(route)
    assert resp.status_code == 200


@pytest.mark.parametrize("category", MATERIAL_CATEGORIES)
def test_material_viewer_categories(auth_client, category):
    resp = auth_client.get(f"/material-viewer/{category}")
    assert resp.status_code == 200


def test_material_viewer_unknown_category(auth_client):
    resp = auth_client.get("/material-viewer/nope")
    assert resp.status_code == 200
    assert b"No data found" in resp.data


def test_viewer_seeded(auth_client, app_env):
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        factories.seed_sensor(app_env, p["mrc"].id, "S-SEED-1")
        app_env.db.session.commit()
    for route in ["/sensor_summary_all", "/material-viewer/sensor", "/stations"]:
        resp = auth_client.get(route)
        assert resp.status_code == 200


def test_sensor_summary_by_name(auth_client, app_env):
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        factories.seed_sensor(app_env, p["mrc"].id, "S-BYNAME")
        app_env.db.session.commit()
    resp = auth_client.get("/sensor_summary/S-BYNAME")
    assert resp.status_code == 200
    resp = auth_client.get("/api/sensor_summary/S-BYNAME")
    assert resp.status_code == 200


def test_module_summary(auth_client):
    resp = auth_client.get("/module_summary/2S_18_5_NIS-00001")
    assert resp.status_code == 200
    resp = auth_client.get("/api/module_summary/2S_18_5_NIS-00001")
    assert resp.status_code == 200


def test_show_database_table_get(auth_client):
    resp = auth_client.get("/show_database_table")
    assert resp.status_code == 200


def test_query_db_get(auth_client):
    resp = auth_client.get("/query_db")
    assert resp.status_code == 200


def test_parent_history(auth_client):
    resp = auth_client.get("/parent-history/sensor")
    assert resp.status_code == 200
