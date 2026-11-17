"""Stage 6.7: parameter sweeps over every workflow_viewer branch —
empty and seeded DBs, pagination, user/id filtering, sort order — against
the same seeded graph as test_viewer_tools_seeded."""

import pytest


@pytest.fixture()
def auth_client_seeded(app_env, auth_client):
    """Auth client with the full chain + workflow rows seeded (mirrors
    test_viewer_tools_seeded.seeded)."""
    from tests import factories

    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        from database_tables import SensorTable

        for sid in (ids["sensor_top"], ids["sensor_bot"]):
            row = app_env.db.session.get(SensorTable, sid)
            row.sensor_orientation = "Not Rotated"
        app_env.db.session.commit()
    import sqlite3

    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    hg = ids["hybrid_gluing"]
    rows = [
        (
            """INSERT INTO KaptonGluingTable (glue_prepared_at,
            cooling_point, files, comment, valid, dca_upload_flag,
            date_time_id, user_id, temp_humi_dew_id, sensor_id,
            glue_part_A_id, glue_part_B_id, kapton_long_strips_id,
            kapton_short_strips_id, jig_id, station_id)
            VALUES ('2025-01-01 08:00:00', 5, 'k.png', 'c', 1, 1, ?, ?, ?,
            ?, 1, 1, 1, 1, 1, 1)""",
            (ids["dt"], ids["user"], ids["thd"], ids["sensor_top"]),
        ),
        (
            """INSERT INTO IVTable (iv_csv, files, comment, valid,
            dca_upload_flag, dca_logfiles, date_time_id, user_id,
            station_id, sensor_id, temp_humi_dew_id)
            VALUES ('iv.csv', 'iv.png', '', 1, 1, 'a.log', ?, ?, 1, ?, ?)""",
            (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
        ),
        (
            """INSERT INTO NeedleMetrologyTable (date_time_id, user_id,
            temp_humi_dew_id, sensor_gluing_id, jig_id, station_id,
            delta_x, delta_y, rotation, top_csv_file, bottom_csv_file,
            comment, valid, dca_upload_flag)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,1)""",
            (
                ids["dt"],
                ids["user"],
                ids["thd"],
                ids["sensor_gluing"],
                1,
                1,
                0.1,
                0.2,
                0.5,
                "t.csv",
                "b.csv",
                "c",
            ),
        ),
        (
            """INSERT INTO PullTestTable (date_time_id, user_id,
            temp_humi_dew_id, hybrid_gluing_id, station_id, jig_id,
            quadrant, excel_file, comment, files, valid, dca_upload_flag)
            VALUES (?,?,?,?,?,?,?,?,?,?,1,1)""",
            (
                ids["dt"],
                ids["user"],
                ids["thd"],
                hg,
                1,
                1,
                "Q1",
                "pt.xlsx",
                "c",
                "pt.png",
            ),
        ),
        (
            """INSERT INTO ModuleFinalTable (module_name, production_date,
            status, files, comment, valid, dca_upload_flag,
            status_dca_upload_flag, user_id, date_time_id,
            sensor_gluing_id)
            VALUES ('2S_18_5_NIS-11111', '2025-01-05', 'Assembled', NULL,
            '', 1, 1, 1, ?, ?, ?)""",
            (ids["user"], ids["dt"], ids["sensor_gluing"]),
        ),
        (
            """INSERT INTO BurninTestTable (run_start_date_time_id,
            run_start_user_id, station_id, run, run_status,
            iteration_plan, files, comment, valid,
            module1L_dca_upload_flag, module2L_dca_upload_flag,
            module3L_dca_upload_flag, module4L_dca_upload_flag,
            module5L_dca_upload_flag, module1R_dca_upload_flag,
            module2R_dca_upload_flag, module3R_dca_upload_flag,
            module4R_dca_upload_flag, module5R_dca_upload_flag)
            VALUES (?, ?, 1, 77, 'start', '1,2', NULL, 'c', 1,
            0,0,0,0,0,0,0,0,0,0)""",
            (ids["dt"], ids["user"]),
        ),
        (
            """INSERT INTO ModuleAdditionalCommentTable (comment, files,
            valid, user_id, date_time_id, sensor_gluing_id)
            VALUES ('c', NULL, 1, ?, ?, ?)""",
            (ids["user"], ids["dt"], ids["sensor_gluing"]),
        ),
    ]
    for sql, args in rows:
        conn.execute(sql, args)
    conn.commit()
    conn.close()
    yield auth_client


WORKFLOWS = [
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
    "elog",
]


def url(workflow_name, **params):
    """Build a /workflow_viewer query string.

    Args:
        workflow_name: workflow_name query parameter value.
        **params: extra query parameters to append.

    Returns:
        The URL path with urlencoded query string.
    """
    from urllib.parse import urlencode

    qs = urlencode({"workflow_name": workflow_name, **params})
    return f"/workflow_viewer?{qs}"


@pytest.mark.parametrize("workflow_name", WORKFLOWS)
def test_workflow_viewer_empty(auth_client, workflow_name):
    """each workflow branch renders 200 on an empty DB."""
    resp = auth_client.get(url(workflow_name), follow_redirects=False)
    assert resp.status_code == 200


@pytest.mark.parametrize("workflow_name", WORKFLOWS)
def test_workflow_viewer_seeded(auth_client_seeded, workflow_name):
    """each workflow branch renders 200 with the seeded graph."""
    resp = auth_client_seeded.get(url(workflow_name), follow_redirects=False)
    assert resp.status_code == 200


# ------------------ combined parameter combos ------------------


@pytest.mark.parametrize(
    "params",
    [
        {"page": 1, "per_page": 5},
        {"page": 2, "per_page": 1},
        {"sort_by": "date", "order": "asc"},
        {"sort_by": "date", "order": "desc"},
        {"sort_by": "insertion", "order": "desc"},
        {"user": "worker"},
        {"id": "notanumber"},
        {"id": "1"},
        {"page": 1, "per_page": 0},
        {"sort_by": "date", "order": "desc", "page": 2, "per_page": 1},
    ],
)
def test_material_receiver_combos(auth_client_seeded, params):
    """Material Receiver renders 200 for every filter/sort/page combo."""
    resp = auth_client_seeded.get(
        url("Material Receiver", **params), follow_redirects=False
    )
    assert resp.status_code == 200


def test_material_receiver_filter_by_category(auth_client_seeded):
    """Material Receiver renders 200 under the category filter."""
    resp = auth_client_seeded.get(
        url("Material Receiver", category="sensor"), follow_redirects=False
    )
    assert resp.status_code == 200


@pytest.mark.parametrize(
    "params",
    [
        {"page": 2, "per_page": 1},
        {"sort_by": "date", "order": "desc"},
        {"user": "nobody"},
    ],
)
def test_kapton_gluing_combos(auth_client_seeded, params):
    """Kapton Gluing renders 200 for page/sort and ghost-user combos."""
    resp = auth_client_seeded.get(
        url("Kapton Gluing", **params), follow_redirects=False
    )
    assert resp.status_code == 200


@pytest.mark.parametrize(
    "params", [{"sort_by": "date", "order": "desc"}, {"user": "nobody"}, {"id": "1"}]
)
def test_sensor_gluing_combos(auth_client_seeded, params):
    """Sensor Gluing renders 200 for sort, unknown-user and id combos."""
    resp = auth_client_seeded.get(
        url("Sensor Gluing", **params), follow_redirects=False
    )
    assert resp.status_code == 200


@pytest.mark.parametrize(
    "params", [{"sort_by": "date", "order": "desc"}, {"id": "nope"}]
)
def test_hybrid_gluing_combos(auth_client_seeded, params):
    """Hybrid Gluing renders 200 for sort and non-int id combos."""
    resp = auth_client_seeded.get(
        url("Hybrid Gluing", **params), follow_redirects=False
    )
    assert resp.status_code == 200


@pytest.mark.parametrize("params", [{"id": "1"}, {"user": "worker"}])
def test_burnin_test_combos(auth_client_seeded, params):
    """Burnin Test renders 200 for id and user filter combos."""
    resp = auth_client_seeded.get(url("Burnin Test", **params), follow_redirects=False)
    assert resp.status_code == 200


def test_visual_inspection_selected_material(auth_client_seeded):
    """Visual Inspection renders 200 with the selected-material id."""
    resp = auth_client_seeded.get(
        url("Visual Inspection", id="S-TOP"), follow_redirects=False
    )
    assert resp.status_code == 200


def test_workflow_viewer_unknown_branch(auth_client):
    """unknown workflow lands on 200 or a redirect."""
    resp = auth_client.get(url("No Such Workflow"))
    assert resp.status_code in (200, 302)


# ------------------ sort helpers directly ------------------


def test_sort_by_datetime_variants():
    """sort_by_datetime orders by both formats and skips dirty data."""
    import workflow_viewer as wv

    clean = [
        {"working_datetime": "2025-01-02 08:00", "x": 1},
        {"working_datetime": "2025-01-01 08:00", "x": 2},
    ]
    assert wv.sort_by_datetime(clean, "desc")[0]["x"] == 1
    assert wv.sort_by_datetime(clean, "asc")[-1]["x"] == 1
    # seconds-format data uses the first format branch
    clean_s = [
        {"working_datetime": "2025-01-02 08:00:00", "x": 1},
        {"working_datetime": "2025-01-01 08:00:00", "x": 2},
    ]
    assert wv.sort_by_datetime(clean_s, "desc")[0]["x"] == 1
    # any unparseable value makes the whole sort fail -> data unchanged
    dirty = clean + [{"working_datetime": "N/A", "x": 3}]
    assert wv.sort_by_datetime(dirty, "desc") == dirty


def test_sort_by_insertion_datetime():
    """sort_by_insertion_datetime sorts unparseable values first."""
    import workflow_viewer as wv

    data = [
        {"record_insertion_datetime": "2025-01-02 08:00:00"},
        {"record_insertion_datetime": "2025-01-01 08:00:00"},
        {"record_insertion_datetime": "N/A"},
    ]
    out = wv.sort_by_insertion_datetime(data, "asc")
    # unparseable "N/A" sorts first as datetime.min
    assert out[0]["record_insertion_datetime"] == "N/A"
    assert out[-1]["record_insertion_datetime"] == "2025-01-02 08:00:00"


def test_sort_by_field_tiebreaker():
    """sort_by_field falls back to the insertion tiebreaker."""
    import workflow_viewer as wv

    data = [
        {"n": "b", "record_insertion_datetime": "2025-01-03"},
        {"n": "a", "record_insertion_datetime": "2025-01-01"},
        {"n": "b", "record_insertion_datetime": "2025-01-02"},
    ]
    out = wv.sort_by_field(data, "n", "asc")
    assert out[0]["n"] == "a"


# ------------------ query_db helper ------------------


def test_query_db_sql_error(app_env):
    """query_db swallows SQL errors and returns an empty list."""
    import workflow_viewer as wv

    with app_env.app.app_context():
        out = wv.query_db("SELECT * FROM NoSuchTable")
    assert out == []
