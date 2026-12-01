"""Required-field asterisk markers are included by both base layouts."""

import re


def test_required_marker_styles_and_script_on_authenticated_page(auth_client):
    body = auth_client.get("/station_form").get_data(as_text=True)
    assert "label.required::after" in body
    assert "control.labels" in body
    assert re.search(
        r'<div class="mb-3 required">\s*<label class="form-label" for="station_name">',
        body,
    )


def test_required_marker_styles_on_login_page(client):
    body = client.get("/login").get_data(as_text=True)
    assert "label.required::after" in body


def test_material_receiver_marks_material_type_required(auth_client):
    body = auth_client.get("/add_data?workflow_name=Material Receiver").get_data(
        as_text=True
    )
    assert 'for="material-select" class="form-label required"' in body
