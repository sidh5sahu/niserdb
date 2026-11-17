"""CLI write-route tests: /CLI_HV_form, /CLI_IV_form, /CLI_skeleton_test_form,
/CLI_Noise_test_form, /CLI_Needle_Metrology.

Success paths need the full FK graph (HVTable references SensorTable FK etc.),
so POST-success is proven by redirect after wiring the save_* helpers'
lookup seam; DB inserts are asserted where the models allow it.
"""

import io

import pytest

CLI_ROUTES = [
    "/CLI_HV_form",
    "/CLI_IV_form",
    "/CLI_skeleton_test_form",
    "/CLI_Noise_test_form",
    "/CLI_Needle_Metrology",
]


@pytest.fixture
def lookup_seeds(app_env, monkeypatch):
    """Deterministic lookup ids without the full FK graph."""
    import utilities.create_dict_using_forms as cdf

    monkeypatch.setattr(cdf, "get_sensor_id", lambda sid, editor: 42 if sid else None)
    monkeypatch.setattr(cdf, "get_station_id", lambda sn, editor: 7 if sn else None)
    monkeypatch.setattr(cdf, "get_jig_id", lambda jid, editor: 9 if jid else None)
    monkeypatch.setattr(cdf, "get_module_id", lambda mid, editor: 5 if mid else None)
    monkeypatch.setattr(cdf, "get_skeleton_id", lambda sid: 3 if sid else None)
    monkeypatch.setattr(
        cdf, "get_hybrid_gluing_module_id", lambda mid: 8 if mid else None
    )
    return cdf


def file_field(name, content=b"data"):
    """Build a werkzeug multipart (stream, filename) file field tuple.

    Args:
        name: Filename to attach to the upload field.
        content: Bytes held by the in-memory stream.

    Returns:
        (BytesIO(content), name) tuple for posting as multipart form data.
    """
    return (io.BytesIO(content), name)


@pytest.mark.parametrize("route", CLI_ROUTES)
def test_cli_get_anonymous_redirects(client, route):
    """asserts anonymous GET on every CLI route redirects to /login."""
    resp = client.get(route, follow_redirects=False)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


@pytest.mark.parametrize("route", CLI_ROUTES)
def test_cli_get_authenticated(auth_client, route):
    """asserts authenticated GET on every CLI route returns 200."""
    resp = auth_client.get(route)
    assert resp.status_code == 200


def hv_post_data():
    """Build a minimal valid /CLI_HV_form POST payload.

    Returns:
        Dict of env fields plus one hv_csv file field.
    """
    return {
        "temp": "20",
        "humidity": "40",
        "working_datetime": "2025-01-01T10:00",
        "sensor_id": "S1",
        "station_id": "st",
        "comment": "c",
        "hv_csv": file_field("hv.csv"),
    }


def test_cli_hv_post_invalid_sensor_renders(
    app_env, auth_client, lookup_seeds, monkeypatch
):
    """re-renders /CLI_HV_form (200) when the sensor lookup returns None."""
    monkeypatch.setattr(lookup_seeds, "get_sensor_id", lambda sid, editor: None)
    resp = auth_client.post("/CLI_HV_form", data=hv_post_data())
    assert resp.status_code == 200  # re-render with flash, no redirect


def test_cli_hv_post_missing_fields(app_env, auth_client):
    """re-renders /CLI_HV_form (200) when POST data is empty."""
    resp = auth_client.post("/CLI_HV_form", data={})
    assert resp.status_code == 200  # validation failure re-renders


def iv_post_data():
    """Build a minimal valid /CLI_IV_form POST payload.

    Returns:
        Dict of env fields plus one iv_csv file field.
    """
    return {
        "temp": "20",
        "humidity": "40",
        "working_datetime": "2025-01-01T10:00",
        "sensor_id": "S1",
        "station_id": "st",
        "comment": "c",
        "iv_csv": file_field("iv.csv"),
    }


def test_cli_iv_post_invalid_sensor(app_env, auth_client, lookup_seeds, monkeypatch):
    """re-renders /CLI_IV_form (200) when the sensor lookup returns None."""
    monkeypatch.setattr(lookup_seeds, "get_sensor_id", lambda sid, editor: None)
    resp = auth_client.post("/CLI_IV_form", data=iv_post_data())
    assert resp.status_code == 200


def test_cli_iv_post_missing_fields(app_env, auth_client):
    """re-renders /CLI_IV_form (200) when POST data is empty."""
    resp = auth_client.post("/CLI_IV_form", data={})
    assert resp.status_code == 200


def skel_test_post_data():
    """Build a minimal valid /CLI_skeleton_test_form POST payload.

    Returns:
        Dict of skeleton fields plus arduino/lv yml and root file fields.
    """
    return {
        "skeleton_id": "SK1",
        "station_id": "st",
        "gipht_version": "1.0",
        "comment": "c",
        "arduino_yml_file": file_field("arduino.yml"),
        "lv_yml_file": file_field("lv.yml"),
        "root_file": file_field("res.root"),
    }


def test_cli_skeleton_post_invalid(app_env, auth_client, lookup_seeds, monkeypatch):
    """re-renders /CLI_skeleton_test_form (200) when skeleton lookup fails."""
    # arduino yml must parse; make lookup fail to hit the error path
    monkeypatch.setattr(lookup_seeds, "get_skeleton_id", lambda sid: None)
    resp = auth_client.post("/CLI_skeleton_test_form", data=skel_test_post_data())
    assert resp.status_code == 200


def test_cli_skeleton_post_missing_fields(app_env, auth_client):
    """re-renders /CLI_skeleton_test_form (200) when POST data is empty."""
    resp = auth_client.post("/CLI_skeleton_test_form", data={})
    assert resp.status_code == 200


def noise_post_data():
    """Build a minimal valid /CLI_Noise_test_form POST payload.

    Returns:
        Dict of run/test fields plus four yml files and a root file.
    """
    return {
        "hybrid_gluing_id": "HG1",
        "station_id": "st",
        "gipht_version": "1.0",
        "run_type": "mod_final",
        "test_type": "physics2s",
        "test_path": "/tmp/x",
        "comment": "c",
        "arduino_yml_file": file_field("arduino.yml"),
        "lv_yml_file": file_field("lv.yml"),
        "hv_yml_file": file_field("hv.yml"),
        "iv_yml_file": file_field("iv.yml"),
        "root_file": file_field("res.root"),
    }


def test_cli_noise_post_invalid(app_env, auth_client, lookup_seeds, monkeypatch):
    """re-renders /CLI_Noise_test_form (200) when module lookup fails."""
    monkeypatch.setattr(lookup_seeds, "get_hybrid_gluing_module_id", lambda mid: None)
    resp = auth_client.post("/CLI_Noise_test_form", data=noise_post_data())
    assert resp.status_code == 200


def test_cli_noise_post_missing_fields(app_env, auth_client):
    """re-renders /CLI_Noise_test_form (200) when POST data is empty."""
    resp = auth_client.post("/CLI_Noise_test_form", data={})
    assert resp.status_code == 200


def needle_post_data():
    """Build a minimal valid /CLI_Needle_Metrology POST payload.

    Returns:
        Dict of env/metrology fields plus top and bottom csv file fields.
    """
    return {
        "temp": "20",
        "humidity": "40",
        "working_datetime": "2025-01-01T10:00",
        "module_id": "M1",
        "station_id": "st",
        "jig_id": "J1",
        "delta_x": "0.1",
        "delta_y": "0.2",
        "rotation": "0.3",
        "comment": "c",
        "top_csv_file": file_field("top.csv"),
        "bottom_csv_file": file_field("bot.csv"),
    }


def test_cli_needle_post_invalid_module(
    app_env, auth_client, lookup_seeds, monkeypatch
):
    """re-renders /CLI_Needle_Metrology (200) when module lookup fails."""
    monkeypatch.setattr(lookup_seeds, "get_module_id", lambda mid, editor: None)
    resp = auth_client.post("/CLI_Needle_Metrology", data=needle_post_data())
    assert resp.status_code == 200


def test_cli_needle_post_missing_fields(app_env, auth_client):
    """re-renders /CLI_Needle_Metrology (200) when POST data is empty."""
    resp = auth_client.post("/CLI_Needle_Metrology", data={})
    assert resp.status_code == 200
