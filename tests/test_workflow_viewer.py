"""Drive every workflow_viewer branch / viewer_tools read model through the
/workflow_viewer route with an empty (or seeded) DB — the read models are
large raw-sqlite SELECTs; rendering exercised end-to-end."""

import pytest

from tests import factories

WORKFLOW_VIEWER_NAMES = [
    "Material Receiver",
    "Visual Inspection",
    "Kapton Gluing",
    "Sensor HV Tail Bonding",
    "Sensor HV Tail Encapsulation",
    "Sensor HV Tail Pull Test",
    "Sensor-Kapton HV Isolation Test",
    "Sensor IV Test",
    "Sensor Gluing",
    "Needle Metrology",
    "Skeleton Preparation",
    "Skeleton Test",
    "Hybrid Gluing",
    "Pull Test",
    "Wire Bonding",
    "Module Encapsulation",
    "Module Encapsulation Glue Height Test",
    "Noise Test GIPHT",
    "Module Additional Comment",
    "Module Final",
    "Burnin Test",
    "",  # no workflow_name arg at all
]


@pytest.mark.parametrize("workflow_name", WORKFLOW_VIEWER_NAMES)
def test_workflow_viewer_each_branch(app_env, auth_client, workflow_name):
    """renders 200 for every workflow_name branch (missing arg included)."""
    with app_env.app.app_context():
        factories.seed_parents(app_env)
        app_env.db.session.commit()
    resp = auth_client.get(
        "/workflow_viewer", query_string={"workflow_name": workflow_name}
    )
    assert resp.status_code == 200


def test_workflow_viewer_paging_params(app_env, auth_client):
    """renders 200 with page/per_page/sort/order params set."""
    resp = auth_client.get(
        "/workflow_viewer",
        query_string={
            "workflow_name": "Material Receiver",
            "page": 1,
            "per_page": 5,
            "sort_by": "date",
            "order": "desc",
        },
    )
    assert resp.status_code == 200


def test_workflow_viewer_username_and_id_filters(app_env, auth_client):
    """renders 200 with user/id/category/insertion filters combined."""
    resp = auth_client.get(
        "/workflow_viewer",
        query_string={
            "workflow_name": "Material Receiver",
            "user": "someone",
            "id": "not-an-int",
            "category": "Sensor",
            "sort_by": "insertion",
        },
    )
    assert resp.status_code == 200


def test_workflow_viewer_invalid_id_filter(app_env, auth_client):
    """renders 200 when the id filter is not an int."""
    resp = auth_client.get(
        "/workflow_viewer",
        query_string={"workflow_name": "Material Receiver", "id": "not-an-int"},
    )
    assert resp.status_code == 200


def test_elog_viewer_route_and_nav(auth_client):
    """GET /elog_viewer renders the elog page and marks Elog nav active."""
    body = auth_client.get("/elog_viewer").get_data(as_text=True)
    assert "ELog Viewer" in body
    assert 'class="nav-link active" href="/elog_viewer' in body
    assert 'class="nav-link active" href="/workflow_viewer"' not in body
