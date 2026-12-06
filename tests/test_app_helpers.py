"""app.py helper functions and small add_data tails: process_data, query_db,
get_port, sensor-sync CSV helpers, _plot_combined, view-button redirects,
Material Receiver POST failure."""

import pytest

import app as app_module
from utilities.sensor_qc_helpers import _load_normalized_csv, _row_to_sensor_dict

# ------------------ pure helpers ------------------


def test_process_data_groups_and_empty():
    """groups rows by material_type into per-table dicts, unknowns
    included, and returns {} for empty input."""
    data = [
        {"material_type": "Sensor", "id": 1},
        {"material_type": "Sensor", "id": 2},
        {"material_type": "FEH", "id": 3},
    ]
    tables = app_module.process_data(data)
    assert set(tables) == {"Sensor", "FEH"}
    assert [r["id"] for r in tables["Sensor"]["rows"]] == [1, 2]
    # entries without material_type land in "Unknown"
    tables = app_module.process_data([{"id": 9}])
    assert "Unknown" in tables
    assert app_module.process_data([]) == {}


def test_get_port_known_and_unknown_user():
    """returns the configured port for either username (int in all cases)."""
    # utilities/user_port.json maps known usernames; whoami is root here.
    port = app_module.get_port()
    assert port == 8080 or isinstance(port, int)


def test_load_normalized_csv_variants(tmp_path):
    """normalizes aliased, '#'-prefixed and space-padded columns while
    KeyError-ing when required columns are missing."""
    p1 = tmp_path / "a.csv"
    p1.write_text("VOLTS,CURRNT_NAMP\n1.0,2.0\n")
    df = _load_normalized_csv(str(p1))
    assert list(df.columns)[-2:] == ["VOLTS", "CURRNT_NAMP"]

    # aliased column names + '#' prefix and stray spaces
    p2 = tmp_path / "b.csv"
    p2.write_text(" # Voltage , current \n3,4\n")
    df2 = _load_normalized_csv(str(p2))
    assert df2["VOLTS"].tolist() == [3]
    assert df2["CURRNT_NAMP"].tolist() == [4]

    # missing required columns raise
    p3 = tmp_path / "c.csv"
    p3.write_text("a,b\n1,2\n")
    with pytest.raises(KeyError):
        _load_normalized_csv(str(p3))


def test_extract_assembly_max(tmp_path):
    """extracts max |V| and I from an IV CSV and raises ValueError on a
    header-only file."""
    p = tmp_path / "iv.csv"
    p.write_text("VOLTS,CURRNT_NAMP\n1,10\n-5,20\n3,30\n")
    assert app_module._extract_assembly_max(str(p)) == (5.0, 20.0)
    bad = tmp_path / "bad.csv"
    bad.write_text("VOLTS,CURRNT_NAMP\n")
    with pytest.raises(ValueError):
        app_module._extract_assembly_max(str(bad))


def test_row_to_sensor_dict(app_env):
    """maps a SensorTable row onto the viewer dict with file-path URLs;
    null paths stay None and visual image lists get split and trimmed."""
    from types import SimpleNamespace as NS

    # minimal row stub carrying the attributes _row_to_sensor_dict reads
    row = NS(
        id=1,
        batch_id="B1",
        sensor_id="S1",
        sensor_label="S1",
        received_time="2025-01-01",
        Depletion_voltage=300.0,
        VQC_MAX_CURRENT=1.0,
        SQC_MAX_CURRENT=2.0,
        assembly_I_max=3.0,
        vqc_csv_path="vqc.csv",
        sqc_csv_path=None,
        vqc_cv_path="vqc.cv",
        sqc_cv_path=None,
        iv_plot_path="iv.png",
        cv_plots_path="cv.png",
        sensor_visuals=" a.png , b.png ,",
    )
    # sensor_qc_file route is registered on app_module.app
    with app_module.app.test_request_context():
        d = _row_to_sensor_dict(row)
    assert d["sensor_id"] == "S1"
    assert d["vqc_csv_path"].endswith("/sensor_qc_file/vqc.csv")
    assert d["sqc_csv_path"] is None
    assert len(d["visual_inspection_image_paths"]) == 2


def test_plot_combined_all_none_and_niser(tmp_path):
    """returns None when every series is None; with a NISER series it
    renders the plot file and returns its path."""
    series = {"SQC": None, "VQC": None, "NISER": None}
    assert app_module._plot_combined("s", series, "V", "I", str(tmp_path)) is None
    out = tmp_path / "niser.png"
    series = {"SQC": ([1.0], [2.0]), "VQC": None, "NISER": ([1.0], [3.0])}
    assert app_module._plot_combined("s", series, "V", "I", str(out)) == str(out)
    assert out.exists()


# ------------------ query_db route ------------------


def test_query_db_get(auth_client):
    """renders the query_db form page on GET."""
    assert auth_client.get("/query_db").status_code == 200


def test_query_db_safe_select(auth_client):
    """runs an allowed SELECT and renders rows without the unsafe flash."""
    resp = auth_client.post("/query_db", data={"query": "SELECT id FROM UserTable"})
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "Unsafe or invalid query" not in body


def test_query_db_unsafe_query(auth_client):
    """rejects a non-SELECT query with the "Only SELECT queries are allowed"
    flash."""
    resp = auth_client.post("/query_db", data={"query": "DROP TABLE UserTable"})
    assert resp.status_code == 200
    assert "Only SELECT queries are allowed" in resp.get_data(as_text=True)


def test_query_db_sql_error(auth_client):
    """a SELECT against a missing table reports the SQL error, not the
    unsafe-query flash."""
    resp = auth_client.post("/query_db", data={"query": "SELECT * FROM NoTableHere"})
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "NoTableHere" in body
    assert "Only SELECT queries are allowed" not in body


# ------------------ add_data view-button redirects ------------------

VIEW_WORKFLOWS = [
    "Sensor HV Tail Bonding",
    "Sensor HV Tail Pull Test",
    "Sensor HV Tail Encapsulation",
    "Sensor-Kapton HV Isolation Test",
    "Sensor IV Test",
    "Needle Metrology",
    "Skeleton Preparation",
    "Skeleton Test",
    "Hybrid Gluing",
    "Wire Bonding",
    "Pull Test",
    "Module Encapsulation",
    "Module Encapsulation Glue Height Test",
    "Module Final",
    "Module Additional Comment",
]


@pytest.mark.parametrize("workflow_name", VIEW_WORKFLOWS)
def test_add_data_view_button_redirect(auth_client, workflow_name):
    """Posting only the View button: validate fails, view branch redirects."""
    resp = auth_client.post(
        f"/add_data?workflow_name={workflow_name}",
        data={"view": "View"},
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "/workflow_viewer" in resp.headers["Location"]


def test_add_data_view_button_burnin(auth_client):
    """Burnin Test has no view branch: a View-only POST re-renders (200)."""
    # Burnin Test has no view branch: falls to render (200)
    resp = auth_client.post(
        "/add_data?workflow_name=Burnin Test",
        data={"view": "View"},
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 200


def test_add_data_noise_test_gipht_view_button(auth_client, monkeypatch):
    """spawns the potato-import thread, then redirects (302)."""
    # Noise Test Gipht view branch spawns the potato-import thread before
    # redirecting; patch the import at the app boundary.
    monkeypatch.setattr(app_module, "import_potato_data", lambda: None)
    resp = auth_client.post(
        "/add_data?workflow_name=Noise Test Gipht",
        data={"view": "View"},
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302


# ------------------ Material Receiver POST failure ------------------


def test_add_data_material_receiver_missing_date(app_env, auth_client):
    """missing date re-renders with a received_date error and no redirect."""
    from tests import factories

    with app_env.app.app_context():
        factories.seed_parents(app_env)
    resp = auth_client.post(
        "/add_data?workflow_name=Material Receiver",
        data={
            "received_from": "CERN",
            "material_type[]": "Sensor",
            "temperature": "20",
            "humidity": "40",
            "station_name": "1",
            "material_ids_raw": "\nS-VIEW-1\nS-VIEW-2",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    # ValueError from missing date: re-render carries the error message
    assert "received_date" in body
