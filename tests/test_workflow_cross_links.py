"""Breadcrumb cross-links between workflow editors and viewers."""

import re
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup

import app as app_module
from tests import factories

WORKFLOWS = [
    workflow_name
    for workflow_name in app_module.workflow_model_map
    if workflow_name != "Elog"
] + [
    "Visual Inspection",
]
BROKEN_EDITORS = {"Noise Test GIPHT"}
EDITOR_WORKFLOWS = [name for name in WORKFLOWS if name not in BROKEN_EDITORS]


def _cross_link(body, label):
    """Return the href of the breadcrumb link with the given label."""
    match = re.search(
        rf'<a\s+[^>]*href="([^"]+)"[^>]*>{re.escape(label)}</a>',
        body,
    )
    assert match, f"{label} link not found"
    return match.group(1)


def _assert_target(href, path, workflow_name):
    """Assert href points at path carrying exactly the expected workflow."""
    parts = urlsplit(href)
    assert parts.path == path
    assert parse_qs(parts.query) == {"workflow_name": [workflow_name]}


def _seed(app_env):
    """Seed the FK parents needed by editor and viewer templates."""
    with app_env.app.app_context():
        factories.seed_parents(app_env)
        app_env.db.session.commit()


def test_viewer_cross_links_point_to_editor(app_env, auth_client):
    """Every viewer workflow links to its editor, except broken editors."""
    _seed(app_env)
    for workflow_name in WORKFLOWS:
        resp = auth_client.get(
            "/workflow_viewer", query_string={"workflow_name": workflow_name}
        )
        assert resp.status_code == 200, workflow_name
        body = resp.get_data(as_text=True)
        if workflow_name in BROKEN_EDITORS:
            assert "Corr. WF Editor" not in body, workflow_name
            continue
        href = _cross_link(body, "Corr. WF Editor")
        _assert_target(href, "/add_data", workflow_name)


def _assert_save_only(response):
    html = BeautifulSoup(response.data, "html.parser")
    buttons = html.select("form input[type=submit][name=submit][value=Save]")
    assert len(buttons) == 1
    assert {"btn-primary", "px-3", "py-2"} <= set(buttons[0]["class"])
    assert html.select_one('form [name="view"]') is None


def test_editor_cross_links_point_to_viewer(app_env, auth_client):
    """Editors link to their viewers; step forms only offer Save."""
    _seed(app_env)
    for workflow_name in EDITOR_WORKFLOWS:
        resp = auth_client.get(
            "/add_data", query_string={"workflow_name": workflow_name}
        )
        assert resp.status_code == 200, workflow_name
        body = resp.get_data(as_text=True)
        assert "sort-wrapper" not in body, workflow_name
        href = _cross_link(body, "Corr. WF Viewer")
        _assert_target(href, "/workflow_viewer", workflow_name)
        if workflow_name not in {"Material Receiver", "Visual Inspection"}:
            _assert_save_only(resp)

    resp = auth_client.get("/add_data?workflow_name=Noise+Test+Gipht")
    assert resp.status_code == 200
    _assert_save_only(resp)


def test_viewer_sort_control_renders_in_breadcrumb(app_env, auth_client):
    """A sort-enabled viewer keeps its sort control in the breadcrumb row."""
    _seed(app_env)
    body = auth_client.get(
        "/workflow_viewer", query_string={"workflow_name": "Sensor IV Test"}
    ).get_data(as_text=True)
    assert '<div class="sort-wrapper">' in body


def test_non_workflow_pages_have_no_cross_link(auth_client):
    """Indexes, empty workflow selections, and ELog get no cross-link."""
    paths = [
        "/workflow_editor",
        "/workflow_viewer",
        "/workflow_viewer?workflow_name=",
        "/elog_viewer",
    ]
    for path in paths:
        body = auth_client.get(path).get_data(as_text=True)
        assert "Corr. WF" not in body, path


def test_material_category_links_to_material_receiver_editor(auth_client):
    """The Material Receiver category viewer links to its editor."""
    body = auth_client.get("/material-viewer/sensor").get_data(as_text=True)
    assert '<div class="sort-wrapper">' not in body
    href = _cross_link(body, "Corr. WF Editor")
    _assert_target(href, "/add_data", "Material Receiver")


def test_visual_inspection_subform_links_to_viewer(auth_client):
    """The Visual Inspection editor sub-form links to its viewer."""
    resp = auth_client.get(
        "/visual_inspection_data",
        query_string={
            "workflow_name": "Visual Inspection",
            "material_type": "sensor_visual",
        },
    )
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert '<div class="sort-wrapper">' not in body
    href = _cross_link(body, "Corr. WF Viewer")
    _assert_target(href, "/workflow_viewer", "Visual Inspection")
