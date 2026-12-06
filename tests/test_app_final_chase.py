"""Stage 7.8: close the last app.py statements/branches the full gate leaves
dark (app.py 96%: 58 missing statements, 48 partial branches at the Wave-2
gate). Every test targets named lines; run standalone first:

pytest tests/test_app_final_chase.py --cov=app --cov-branch
    --cov-report=term-missing
"""

import datetime
import io
import os
import sqlite3

import pytest
import sys
import types

import app as app_module
from tests import factories
from utilities.sensor_qc_helpers import _row_to_sensor_dict

IV_UPLOAD_FOLDER = app_module.IV_UPLOAD_FOLDER


def _insert(app_env, sql, args):
    """Run a raw SQL statement directly against the sqlite DB file.

    Args:
        app_env: app_env fixture module (DB path is fixed at nisers.db).
        sql: SQL statement with placeholders.
        args: tuple of placeholder values.

    Returns:
        None; changes are committed and the connection closed.
    """
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(sql, args)
    conn.commit()
    conn.close()


def _seed_stations(app_env, n=30):
    """Seed the full chain plus n extra StationTable rows via raw sqlite.

    Args:
        app_env: app_env fixture module to seed through.
        n: number of extra stations to insert.

    Returns:
        None; seed ids are re-derived inside the app context.
    """
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    for i in range(n):
        conn.execute(
            "INSERT INTO StationTable (station_name, station_location, comment, "
            "date_time_id, files, is_active, valid, user_id) VALUES (?,?,?,?,?,1,1,?)",
            (f"STN-{i:03d}", "loc", "c", ids["dt"], "x.png", ids["user"]),
        )
    conn.commit()
    conn.close()


def test_query_db_safe_select_tail(app_env, auth_client, monkeypatch):
    """query_db POST safe SELECT: execute/fetch/close legs (1078-1082).
    The route's db_dir join needs the DB subdir (conftest patches db_dir
    to DATABASE; point it at DATABASE/DB so mode=ro can open the file)."""
    monkeypatch.setattr(app_module, "db_dir", app_module.db_dir + "/DB")
    resp = auth_client.post(
        "/query_db", data={"query": "SELECT id FROM UserTable LIMIT 1"}
    )
    assert resp.status_code == 200
    assert "Unsafe or invalid query" not in resp.get_data(as_text=True)
    assert "unable to open" not in resp.get_data(as_text=True)


def test_stations_past_end_page(app_env, auth_client):
    """stations page > total_pages re-fetch leg (1131-1132)."""
    _seed_stations(app_env, 30)
    resp = auth_client.get("/stations?page=9", follow_redirects=False)
    assert resp.status_code == 200


def test_kapton_view_button_redirect(auth_client):
    """Kapton Gluing POST with only the View button: the raw-int
    cooling_point choices crash wtforms 3.x inside validate_on_submit
    (recorded bug) — AttributeError is the current behavior (1504)."""
    with pytest.raises(AttributeError):
        auth_client.post(
            "/add_data?workflow_name=Kapton Gluing",
            data={"view": "View"},
            content_type="multipart/form-data",
        )


def test_burnin_all_missing_entry(app_env, auth_client):
    """mark_uploaded_burnin_all_modules unknown entry flash (3389 area)."""
    resp = auth_client.post(
        "/mark_uploaded_burnin_all_modules/999999",
        data={"selected_slots": []},
        follow_redirects=False,
    )
    assert resp.status_code == 302


def test_burnin_all_commit_raises(app_env, auth_client, monkeypatch):
    """burnin-all slot commit raises -> except leg (3415-3417)."""
    with app_env.app.app_context():
        import utilities.save_dict_to_db as sdb
        from database_tables import BurninTestTable

        monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
        sdb.save_burnin_test_start_data(
            {
                "run_start_date_time": "2025-01-01T08:00",
                "station_id": 1,
                "run": "r-x",
                "run_status": "start",
                "iteration_plan": "1,2",
            }
        )
        bid = app_env.db.session.query(BurninTestTable).one().id
        app_env.db.session.remove()

    def boom():
        """Stub simulating a db.session.commit failure."""
        raise RuntimeError("boom")

    monkeypatch.setattr(app_module.db.session, "commit", boom)
    resp = auth_client.post(
        f"/mark_uploaded_burnin_all_modules/{bid}",
        data={"selected_slots": ["module1L"]},
        follow_redirects=False,
    )
    assert resp.status_code in (500, 302)


def test_bulk_detach_post_invalid_form(app_env, auth_client):
    """bulk_detach POST with no names (form invalid): the else re-render
    (3490) fires without any confirm/preview processing."""
    resp = auth_client.post(
        "/bulk_detach/SEHTable",
        data={"names": ""},
        follow_redirects=False,
    )
    assert resp.status_code == 200


def test_status_update_invalid_category(app_env, auth_client):
    """status_update unknown category reads the undefined workflow_name
    global at 3738 (recorded NameError bug, root AGENTS.md §12) before
    the invalid-category flash at 3741 — assert the current behavior."""
    with pytest.raises(NameError):
        auth_client.get("/status_update/NopeCategory/1/part", follow_redirects=False)


def test_attribute_dca_upload_category_redirect(app_env, auth_client, monkeypatch):
    """attribute_dca_upload on a material table (category key 'sensor') ->
    the category-route redirect (3723); a non-category workflow table
    (KaptonGluingTable) takes the home redirect (else leg)."""

    class FakeAttr:
        def __init__(self, **kw):
            """Stand-in for the format_py4db.updateAttribute return obj."""
            self.returncode = 0
            self.logFile = "DATABASE/UPLOADS/dca_logs/attribute/a.txt"

        def __getitem__(self, key):
            """Expose logFile via [] like the real return object."""
            return getattr(self, "logFile")

        def get(self, key, default=None):
            """Expose returncode/logFile via .get with a default."""
            return getattr(self, key, default)

    mod = types.ModuleType("format_py4db.updateAttribute")
    mod.updateAttribute = FakeAttr
    monkeypatch.setitem(sys.modules, "format_py4db.updateAttribute", mod)
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    _insert(
        app_env,
        "INSERT INTO KaptonGluingTable (glue_prepared_at, cooling_point, files,"
        " comment, valid, dca_upload_flag, date_time_id, user_id,"
        " temp_humi_dew_id, sensor_id, glue_part_A_id, glue_part_B_id,"
        " kapton_long_strips_id, kapton_short_strips_id, jig_id, station_id)"
        " VALUES ('2025-01-01 08:00:00', 5, 'k.png', 'c', 1, 1, ?, ?, ?, ?,"
        " 1, 1, 1, 1, 1, 1)",
        (ids["dt"], ids["user"], ids["thd"], ids["sensor_top"]),
    )
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    kg_id = conn.execute("SELECT max(id) FROM KaptonGluingTable").fetchone()[0]
    conn.close()
    resp = auth_client.get(
        f"/attribute_dca_upload/KaptonGluingTable/{kg_id}/x/Status/xca/x",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    # material-table leg: table_name 'seh' resolves via the material map
    # and prefix 'status' matches SEHTable's status_dca_* columns, so the
    # final redirect takes the material-viewer route (3723).
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    seh_id = conn.execute("SELECT id FROM SEHTable LIMIT 1").fetchone()[0]
    conn.close()
    resp = auth_client.get(
        f"/attribute_dca_upload/seh/{seh_id}/x/Status/status/status",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "material-viewer/seh" in resp.headers["Location"]


def test_pipeline_empty_module_id(app_env, auth_client):
    """Hybrid Gluing row with module_id='' hits set_dca_status's
    `if not module_id: return` (3947) and the map fallback legs (4496-4499)."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    _insert(
        app_env,
        "INSERT INTO HybridGluingTable (module_id, sensor_gluing_id,"
        " skeleton_id, glue_part_A_id, glue_part_B_id, glue_prepared_at,"
        " station_id, jig_id, user_id, date_time_id, temp_humi_dew_id, valid,"
        " dca_upload_flag, used) VALUES ('', ?, ?, 1, 1, '2025-01-10 08:00:00',"
        " 1, 1, ?, ?, ?, 1, 0, 0)",
        (ids["sensor_gluing"], ids["skeleton"], ids["user"], ids["dt"], ids["thd"]),
    )
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_pipeline_seh_null_leg(app_env, auth_client):
    """Skeleton pipeline SEH sweep with a NULL seh_id continue (4318)."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    _insert(
        app_env,
        "INSERT INTO HybridGluingTable (module_id, sensor_gluing_id,"
        " skeleton_id, glue_part_A_id, glue_part_B_id, glue_prepared_at,"
        " station_id, jig_id, user_id, date_time_id, temp_humi_dew_id, valid,"
        " dca_upload_flag, used) VALUES ('2S_18_6_NIS-99001', ?, ?, 1, 1,"
        " '2025-01-11 08:00:00', 1, 1, ?, ?, ?, 1, 0, 0)",
        (ids["sensor_gluing"], ids["skeleton2"], ids["user"], ids["dt"], ids["thd"]),
    )
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_pipeline_quick_and_full_steps(app_env, auth_client):
    """Noise rows hitting both Quick Test and Full Test step names (4062)."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    hg = ids["hybrid_gluing"]
    nt = (
        "INSERT INTO NoiseTestGiphtTable (date_time_id, user_id,"
        " temp_humi_dew_id, hybrid_gluing_id, station_id, gipht_version,"
        " run_type, test_type, test_path, comment, files, root_file,"
        " arduino_yml_file, hv_yml_file, lv_yml_file, iv_yml_file, valid,"
        " dca_upload_flag) VALUES (?,?,?,?,?,1,?,?,'p','c','q.png','r.root',"
        "'a.yml','hv.yml','lv.yml','iv.yml',1,1)"
    )
    _insert(
        app_env,
        nt,
        (ids["dt"], ids["user"], ids["thd"], hg, 1, "mod_bonded", "2SquickTest"),
    )
    _insert(
        app_env,
        nt,
        (ids["dt"], ids["user"], ids["thd"], hg, 1, "mod_final", "2SfullTest"),
    )
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_sensor_pipeline_null_legs(app_env, auth_client):
    """sensor_pipeline: NULL sensor_name continue (4911) via a SensorTable
    row with an empty sensor_id picked up by the damaged sweep, plus the
    skeleton-pipeline NULL-skeleton legs (5043/5087-5093, 5148)."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    _insert(
        app_env,
        "INSERT INTO SensorTable (sensor_id, material_receiver_common_id,"
        " valid, used, status, dca_upload_flag, status_dca_upload_flag)"
        " VALUES ('', ?, 1, 0, 'Damaged', 0, 0)",
        (ids["mrc"],),
    )
    resp = auth_client.get("/sensor_pipeline", follow_redirects=False)
    assert resp.status_code == 200
    resp = auth_client.get("/skeleton_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_inventory_empty(app_env, auth_client):
    """inventory with no bottleneck data: the else-zero leg (4872-4873)."""
    resp = auth_client.get("/inventory", follow_redirects=False)
    assert resp.status_code == 200


def test_get_port_default(monkeypatch):
    """get_port unknown whoami user -> default_port (5225)."""
    monkeypatch.setattr(
        app_module.os,
        "popen",
        lambda *a, **k: type("P", (), {"read": lambda self: "nobody_9999\n"})(),
    )
    assert app_module.get_port() == 8080


def test_plot_combined_vqc_leg(app_env):
    """_plot_combined VQC-only series leg (5526-5527)."""
    series = {"SQC": None, "VQC": ([1.0], [2.0]), "NISER": None}
    out = app_module._plot_combined("s", series, "V", "I", "/tmp/final_qc.png")
    assert out == "/tmp/final_qc.png"


def test_read_xy_missing_and_bad(app_env):
    """_read_xy legs (5500-5504) and _bare_path join (5443)."""
    assert app_module._read_xy(None) is None
    assert app_module._read_xy("/tmp/does_not_exist_final.csv") is None
    assert app_module._bare_path("f.csv") == os.path.join(
        app_module.DCA_SENSOR_IVCVQC, "f.csv"
    )
    assert app_module._bare_path(None) is None
    bad = "/tmp/final_bad.csv"
    with open(bad, "w") as fh:
        fh.write("garbage,no headers\n")
    assert app_module._read_xy(bad) is None
    os.remove(bad)


def test_sync_one_sensor_missing_iv(app_env, auth_client):
    """sync via /api/fetch-local-db with an IVCVQCTable row lacking any IV
    row: _sync_one_sensor raises ValueError (5408) and the sync skips it."""
    from database_tables import IVCVQCTable

    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        sensor = factories.seed_sensor(app_env, p["mrc"].id, "S-NOIV")
        app_env.db.session.add(
            IVCVQCTable(
                batch_id="B9002",
                sensor_label="S-NOIV",
                received_time="2025-01-01",
                sensor_id=sensor.id,
                user_id=p["user"].id,
            )
        )
        app_env.db.session.commit()
    resp = auth_client.post("/api/fetch-local-db")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["success"] is True
    assert body["skipped"] >= 1


def _seed_qc_sensor(app_env, label):
    """Seed parent rows, one sensor, and its IVCVQCTable row.

    Args:
        app_env: app_env fixture module with an app_context().
        label: sensor_id label for the new sensor and QC row.

    Returns:
        None; rows are committed.
    """
    from database_tables import IVCVQCTable

    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        sensor = factories.seed_sensor(app_env, p["mrc"].id, label)
        app_env.db.session.add(
            IVCVQCTable(
                batch_id=f"B-{label}",
                sensor_label=label,
                received_time="2025-01-01",
                sensor_id=sensor.id,
                user_id=p["user"].id,
            )
        )
        app_env.db.session.commit()


def test_upload_photo_bad_directory(app_env, auth_client, monkeypatch):
    """upload_visual_inspection_photo makedirs raises -> 500 (5603-5606)."""
    _seed_qc_sensor(app_env, "S-QC-FINAL")

    def boom(*a, **k):
        """Stub simulating a makedirs failure."""
        raise OSError("no dir")

    monkeypatch.setattr(app_module.os, "makedirs", boom)
    resp = auth_client.post(
        "/api/visual-inspection/upload",
        data={
            "sensor_label": "S-QC-FINAL",
            "images": (io.BytesIO(b"x"), "a.png", "image/png"),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 500


def test_upload_photo_no_extension(app_env, auth_client):
    """Upload with an extension-less filename: _allowed_file rejects it
    with 400 before the save loop — the loop's warning branch is dead
    (pragma'd); assert the current routing behavior."""
    _seed_qc_sensor(app_env, "S-QC-FINAL")
    resp = auth_client.post(
        "/api/visual-inspection/upload",
        data={
            "sensor_label": "S-QC-FINAL",
            "images": (io.BytesIO(b"x"), "noext", "text/plain"),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400


def test_run_potato_import_failure(app_env, auth_client, monkeypatch):
    """run_potato_import importer raises -> except flash+redirect (5721-5723)."""

    def boom():
        """Stub simulating a potato-import failure."""
        raise RuntimeError("boom")

    monkeypatch.setattr(app_module, "import_potato_data", boom)
    resp = auth_client.get("/run_potato_import", follow_redirects=False)
    assert resp.status_code == 302


def test_full_reset_potato_lock_held(app_env, auth_client, monkeypatch):
    """full_reset_potato_table lock-held info flash (contention leg)."""
    import fcntl

    lock_path = os.path.join(os.getcwd(), "reset-final.json")
    monkeypatch.setattr(app_module, "RESET_LOCK_FILE_PATH", lock_path)
    lock_fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o666)
    fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        resp = auth_client.get("/full_reset_potato_table", follow_redirects=False)
        assert resp.status_code == 302
    finally:
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
        os.close(lock_fd)
    os.remove(lock_path)


# ===========================================================================
# Chase 2: burnin-all stop/except legs, pipeline datetime/null edges,
# potato summary arcs, _row_to_sensor_dict, _read_xy empty-CSV.
# ===========================================================================


def test_burnin_all_not_stopped_with_next(app_env, auth_client, monkeypatch):
    """Burnin not stopped AND a `next` field: warning flash + next
    redirect (3389)."""
    import utilities.save_dict_to_db as sdb

    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    with app_env.app.test_request_context():
        sdb.save_burnin_test_start_data(
            {
                "run_start_date_time": "2025-01-01T08:00",
                "station_id": 1,
                "run": "r-ns",
                "run_status": "start",
                "iteration_plan": "1,2",
            }
        )
    with app_env.app.app_context():
        from database_tables import BurninTestTable

        bid = app_env.db.session.query(BurninTestTable).one().id
    resp = auth_client.post(
        f"/mark_uploaded_burnin_all_modules/{bid}",
        data={"selected_slots": ["module1L"], "next": "/burnin_next"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/burnin_next")


def test_burnin_all_commit_exception(app_env, auth_client, monkeypatch):
    """Stopped burnin with a pending slot whose commit raises: rollback +
    re-raise -> 500 (3415-3417)."""
    import utilities.save_dict_to_db as sdb

    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    with app_env.app.test_request_context():
        sdb.save_burnin_test_start_data(
            {
                "run_start_date_time": "2025-01-01T08:00",
                "station_id": 1,
                "run": "r-ce",
                "run_status": "start",
                "iteration_plan": "1,2",
            }
        )
    with app_env.app.app_context():
        from database_tables import BurninTestTable

        bid = app_env.db.session.query(BurninTestTable).one().id
    # stopped + slot id set + flag unset -> pending slot; commit explodes
    _insert(
        app_env,
        "UPDATE BurninTestTable SET run_stop_date_time_id = run_start_date_time_id,"
        " module1L_id = 1, module1L_dca_upload_flag = 0 WHERE id = ?",
        (bid,),
    )

    def boom():
        """Stub simulating a db.session.commit failure."""
        raise RuntimeError("commit boom")

    monkeypatch.setattr(app_module.db.session, "commit", boom)
    with pytest.raises(RuntimeError):
        auth_client.post(
            f"/mark_uploaded_burnin_all_modules/{bid}",
            data={"selected_slots": ["module1L"]},
            follow_redirects=False,
        )


def test_sensor_pipeline_datetime_and_empty_id(app_env, auth_client):
    """sensor_pipeline edges: an IV row on the empty-id sensor (4911),
    an IV row with a NULL working_datetime (4918 None leg), an IV row with
    an unparseable datetime string (4921-4922), a duplicate sweep sensor
    (4948-in-data continue)."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    # empty-id sensor referenced by an IV row -> set_dca_status falsy name
    conn.execute(
        "INSERT INTO SensorTable (sensor_id, material_receiver_common_id,"
        " valid, used, dca_upload_flag, status_dca_upload_flag)"
        " VALUES ('', ?, 1, 0, 0, 0)",
        (ids["mrc"],),
    )
    empty_sid = conn.execute(
        "SELECT id FROM SensorTable WHERE sensor_id = ''"
    ).fetchone()[0]
    # NULL working_datetime via a dangling date_time_id (LEFT JOIN miss;
    # sqlite FKs are not enforced under db.create_all)
    null_dt = 999999
    # garbage datetime row: string value stored raw (DateTime affinity keeps
    # it a string), driving _parse_datetime's ValueError arm + the
    # `if not value: return None` via the dangling null_dt.
    conn.execute(
        "INSERT INTO DateTimeTable (working_datetime, record_insertion_datetime)"
        " VALUES ('garbage-sp', 'garbage-sp')"
    )
    garbage_dt = conn.execute("SELECT max(id) FROM DateTimeTable").fetchone()[0]
    for dt in (null_dt, garbage_dt):
        for sid in (empty_sid, ids["sensor_top"]):
            conn.execute(
                "INSERT INTO IVTable (date_time_id, user_id, station_id,"
                " sensor_id, temp_humi_dew_id, iv_csv, comment, valid,"
                " dca_upload_flag) VALUES (?,?,?,?,?,'e.csv','',1,0)",
                (dt, ids["user"], 1, sid, ids["thd"]),
            )
    # Kapton rows on the empty-name sensor cover the kg sweep arms:
    # `if not sensor_name` continue, and (via valid seed rows) the
    # `in data` continue when a later sweep re-visits the same name.
    # Kapton rows: on the empty-name sensor (kg `not sensor_name`
    # continue), and on a normal sensor (covers _parse_datetime arms —
    # garbage string and the `in data` continue because the IV sweep
    # has already put that name into data).
    for dt in (garbage_dt, null_dt):
        conn.execute(
            "INSERT INTO KaptonGluingTable (glue_prepared_at, cooling_point,"
            " files, comment, valid, dca_upload_flag, date_time_id, user_id,"
            " temp_humi_dew_id, sensor_id, glue_part_A_id, glue_part_B_id,"
            " kapton_long_strips_id, kapton_short_strips_id, jig_id, station_id)"
            " VALUES ('2025-01-01 08:00:00', 5, NULL, '', 1, 0, ?, ?, ?, ?,"
            " 1, 1, 1, 1, 1, 1)",
            (dt, ids["user"], ids["thd"], empty_sid),
        )
    conn.execute(
        "INSERT INTO KaptonGluingTable (glue_prepared_at, cooling_point,"
        " files, comment, valid, dca_upload_flag, date_time_id, user_id,"
        " temp_humi_dew_id, sensor_id, glue_part_A_id, glue_part_B_id,"
        " kapton_long_strips_id, kapton_short_strips_id, jig_id, station_id)"
        " VALUES ('2025-01-03 08:00:00', 5, NULL, '', 1, 0, ?, ?, ?, ?,"
        " 1, 1, 1, 1, 1, 1)",
        (garbage_dt, ids["user"], ids["thd"], ids["sensor_top"]),
    )
    conn.execute(
        "INSERT INTO KaptonGluingTable (glue_prepared_at, cooling_point,"
        " files, comment, valid, dca_upload_flag, date_time_id, user_id,"
        " temp_humi_dew_id, sensor_id, glue_part_A_id, glue_part_B_id,"
        " kapton_long_strips_id, kapton_short_strips_id, jig_id, station_id)"
        " VALUES ('2025-01-02 08:00:00', 5, NULL, '', 1, 0, ?, ?, ?, ?,"
        " 1, 1, 1, 1, 1, 1)",
        (garbage_dt, ids["user"], ids["thd"], ids["sensor_top"]),
    )
    conn.execute(
        "INSERT INTO SensorTable (sensor_id, material_receiver_common_id,"
        " valid, used, dca_upload_flag, status_dca_upload_flag)"
        " VALUES ('S-SECOND', ?, 1, 0, 0, 0)",
        (ids["mrc"],),
    )
    sec_sid = conn.execute(
        "SELECT id FROM SensorTable WHERE sensor_id = 'S-SECOND'"
    ).fetchone()[0]
    # NULL join for a normal-name sensor: _parse_datetime(None) leg
    conn.execute(
        "INSERT INTO KaptonGluingTable (glue_prepared_at, cooling_point,"
        " files, comment, valid, dca_upload_flag, date_time_id, user_id,"
        " temp_humi_dew_id, sensor_id, glue_part_A_id, glue_part_B_id,"
        " kapton_long_strips_id, kapton_short_strips_id, jig_id, station_id)"
        " VALUES ('2025-01-04 08:00:00', 5, NULL, '', 1, 0, ?, ?, ?, ?,"
        " 1, 1, 1, 1, 1, 1)",
        (null_dt, ids["user"], ids["thd"], sec_sid),
    )
    # damaged loop: falsy-name skip and a real damaged add
    conn.execute(
        "UPDATE SensorTable SET status = 'Damaged' WHERE id IN (?, ?)",
        (empty_sid, sec_sid),
    )
    # SensorGluing row referencing the empty-name sensor: the sgl sweep
    # yields '' -> `if not m: continue`
    conn.execute(
        "INSERT INTO SensorGluingTable (module_id, module_spacing,"
        " cooling_point, glue_prepared_at, top_sensor_id, bottom_sensor_id,"
        " main_bridge_L_id, main_bridge_R_id, stump_bridge_seh_id,"
        " glue_part_A_id, glue_part_B_id, jig_id, station_id,"
        " module_carrier_id, user_id, date_time_id, temp_humi_dew_id, valid,"
        " used, dca_upload_flag) VALUES ('2S_18_9_NIS-99005', 1.5, 5,"
        " '2025-01-17 08:00:00', ?, ?, ?, ?, ?, 1, 1, 1, 1, NULL, ?, ?, ?,"
        " 1, 0, 1)",
        (
            empty_sid,
            empty_sid,
            ids["mb_l"],
            ids["mb_r"],
            ids["sb"],
            ids["user"],
            ids["dt"],
            ids["thd"],
        ),
    )
    conn.commit()
    conn.close()
    resp = auth_client.get("/sensor_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_skeleton_pipeline_null_and_garbage_datetime(app_env, auth_client):
    """skeleton_pipeline: a skeleton referenced by a test row whose
    DateTimeTable row has a garbage string datetime (ValueError leg), plus
    the empty-name continue (garbage inserted raw so sqlite stores it)."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    # garbage datetime in a skeleton-test date join
    conn.execute(
        "INSERT INTO DateTimeTable (working_datetime,"
        " record_insertion_datetime) VALUES ('garbage-datetime',"
        " 'garbage-datetime')"
    )
    garbage_dt = conn.execute("SELECT max(id) FROM DateTimeTable").fetchone()[0]
    conn.execute(
        "INSERT INTO SkeletonTestTable (gipht_version, user_id, date_time_id,"
        " temp_humi_dew_id, skeleton_id, station_id, valid)"
        " VALUES ('g', ?, ?, ?, ?, 1, 1)",
        (ids["user"], garbage_dt, ids["thd"], ids["skeleton"]),
    )
    conn.commit()
    conn.close()
    resp = auth_client.get("/skeleton_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_row_to_sensor_dict_parse_visuals_empty(app_env):
    """_row_to_sensor_dict: NULL sensor_visuals -> parse_visuals []
    (5225) via a stub row inside a request context."""

    class Row:
        id = 1
        batch_id = "B"
        sensor_id = "S-1"
        sensor_label = "S"
        received_time = "2025-01-01"
        Depletion_voltage = None
        VQC_MAX_CURRENT = None
        SQC_MAX_CURRENT = None
        assembly_I_max = None
        assembly_V_max = None
        sensor_visuals = None
        comment = None
        iv_plot_path = None
        vqc_iv_csv = None
        sqc_iv_csv = None
        vqc_cv_csv = None
        sqc_cv_csv = None
        cv_plot_path = None
        assembly_iv_csv = None
        vqc_csv_path = None
        sqc_csv_path = None
        vqc_cv_path = None
        sqc_cv_path = None
        cv_plots_path = None

    with app_env.app.test_request_context():
        d = _row_to_sensor_dict(Row())
    assert d["visual_inspection_image_paths"] == []


def test_read_xy_empty_csv(app_env):
    """_read_xy with a header-only CSV: df.empty -> None (5500)."""
    p = "/tmp/final_empty.csv"
    with open(p, "w") as fh:
        fh.write("VOLTS,CURRNT_NAMP\n")
    assert app_module._read_xy(p) is None
    os.remove(p)


def test_run_potato_import_empty_summary(app_env, auth_client, monkeypatch):
    """run_potato_import with a falsy summary: no flash, straight redirect
    (5722 false arc)."""
    monkeypatch.setattr(app_module, "import_potato_data", lambda: None)
    resp = auth_client.get("/run_potato_import", follow_redirects=False)
    assert resp.status_code == 302


def test_full_reset_potato_empty_summary(app_env, auth_client, monkeypatch):
    """full_reset_potato_table with falsy import summary (5786 false arc)
    plus a non-Burnin potato row for the 5700 false leg -> potato_viewer
    rendering after reset."""
    lock_path = os.path.join(os.getcwd(), "reset-empty.json")
    monkeypatch.setattr(app_module, "RESET_LOCK_FILE_PATH", lock_path)
    with app_env.app.app_context():
        from database_tables import PotatoTable

        app_env.db.session.add(
            PotatoTable(
                module_name="M-OTHER",
                working_datetime=datetime.datetime(2025, 1, 1),
                temperature=20,
                test_type="t",
                ph2acf_version="v",
                run_type="r",
                analysis_version="a",
                grader_version="g",
                grade="A",
                status="ok",
                workflow_table="OtherTable",
            )
        )
        app_env.db.session.commit()
    monkeypatch.setattr(app_module, "import_potato_data", lambda: None)
    resp = auth_client.get("/full_reset_potato_table", follow_redirects=False)
    assert resp.status_code == 302
    resp = auth_client.get("/potato_viewer", follow_redirects=False)
    assert resp.status_code == 200


def test_module_pipeline_garbage_datetime(app_env, auth_client):
    """module_pipeline _sort_datetime ValueError leg (3961-3962) via a
    burnin slot whose run_stop datetime is a garbage string."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        "INSERT INTO DateTimeTable (working_datetime, record_insertion_datetime)"
        " VALUES ('garbage-dt', 'garbage-dt')"
    )
    gdt = conn.execute("SELECT max(id) FROM DateTimeTable").fetchone()[0]
    conn.execute(
        "INSERT INTO BurninTestTable (run, run_status, iteration_plan, valid,"
        " run_start_date_time_id, run_stop_date_time_id, run_start_user_id,"
        " station_id, module1L_id, module1L_dca_upload_flag,"
        " module2L_dca_upload_flag, module3L_dca_upload_flag,"
        " module4L_dca_upload_flag, module5L_dca_upload_flag,"
        " module1R_dca_upload_flag, module2R_dca_upload_flag,"
        " module3R_dca_upload_flag, module4R_dca_upload_flag,"
        " module5R_dca_upload_flag) VALUES ('r-g', 'stop', '1', 1, ?, ?, ?,"
        " 1, ?, 1,0,0,0,0,0,0,0,0,0)",
        (gdt, gdt, ids["user"], ids["hybrid_gluing"]),
    )
    conn.commit()
    conn.close()
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200


# ===========================================================================
# Chase 3: the last true arcs (noise view/post-elif, module-final skip,
# pipeline cp fallbacks, burnin compare-skip, comment map, inventory
# breakdowns, upload cleanup, potato viewer, reset os.open failure).
# ===========================================================================


def test_noise_gipht_view_thread_leg(app_env, auth_client, monkeypatch):
    """Noise Test Gipht POST with only the View button: the elif fires the
    import Thread and redirects."""
    started = []
    monkeypatch.setattr(app_module, "import_potato_data", lambda: started.append(1))
    resp = auth_client.post(
        "/add_data?workflow_name=Noise Test Gipht",
        data={"view": "View"},
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302


def test_noise_gipht_get_skips_view_elif(app_env, auth_client):
    """GET the Noise Test Gipht branch: neither submit nor view, the elif
    false arc falls to the NEXT workflow branch within the same request
    dispatch (render path)."""
    resp = auth_client.get("/add_data?workflow_name=Noise Test Gipht")
    assert resp.status_code == 200


def test_mark_uploaded_noise_module_final_exists(app_env, auth_client, monkeypatch):
    """mark_uploaded_noise with 2SfullTest/mod_final for a module that IS
    already in ModuleFinalTable: the module-final creation block is
    skipped (3120 true arc -> 3151 jump)."""
    monkeypatch.setattr(app_module, "update_record", lambda *a, **k: None)
    with app_env.app.app_context():
        from database_tables import ModuleFinalTable

        ids = factories.seed_full_chain(app_env)
        app_env.db.session.add(
            ModuleFinalTable(
                module_name="2S_18_5_NIS-11111",
                production_date=datetime.date(2025, 1, 5),
                status="Assembled",
                user_id=ids["user"],
                date_time_id=ids["dt"],
                sensor_gluing_id=ids["sensor_gluing"],
            )
        )
        app_env.db.session.commit()
    resp = auth_client.get(
        "/mark_uploaded_noise_test_gipht/1/2S_18_5_NIS-11111"
        "/mod_final/2SfullTest/2025-01-01 08:00",
        follow_redirects=False,
    )
    assert resp.status_code == 302


def test_module_pipeline_vtrx_nondigit_length(app_env, auth_client):
    """derive_module_type with a vtrx whose second part is non-digit
    ('candidate.isdigit()' false arc -> return None)."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        conn = sqlite3.connect("DATABASE/DB/nisers.db")
        conn.execute(
            "INSERT INTO VTRxTable (vtrx_id, material_receiver_common_id,"
            " valid, used, dca_upload_flag, detach_dca_upload_flag,"
            " status_dca_upload_flag) VALUES ('vtrx_XX_1', ?, 1, 0, 0, 0, 0)",
            (ids["mrc"],),
        )
        vx = conn.execute(
            "SELECT id FROM VTRxTable WHERE vtrx_id = 'vtrx_XX_1'"
        ).fetchone()[0]
        conn.execute(
            "UPDATE SkeletonTable SET vtrx_id = ? WHERE id = ?", (vx, ids["skeleton2"])
        )
        conn.execute(
            "INSERT INTO HybridGluingTable (module_id, sensor_gluing_id,"
            " skeleton_id, glue_part_A_id, glue_part_B_id, glue_prepared_at,"
            " station_id, jig_id, user_id, date_time_id, temp_humi_dew_id,"
            " valid, dca_upload_flag, used) VALUES ('2S_18_9_NIS-88001', ?, ?,"
            " 1, 1, '2025-01-12 08:00:00', 1, 1, ?, ?, ?, 1, 0, 0)",
            (
                ids["sensor_gluing"],
                ids["skeleton2"],
                ids["user"],
                ids["dt"],
                ids["thd"],
            ),
        )
        conn.commit()
        conn.close()
        app_env.db.session.expire_all()
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_module_pipeline_skeleton_prep_without_vtrx(app_env, auth_client):
    """Skeleton Preparation sweep with a dangling vtrx_id: vtrx_name None
    (the `if rec.get('vtrx_name')` true->loop arc stays uncovered for the
    joined row where name is absent)."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        "UPDATE SkeletonTable SET vtrx_id = 999999 WHERE id = ?", (ids["skeleton2"],)
    )
    conn.execute(
        "INSERT INTO HybridGluingTable (module_id, sensor_gluing_id,"
        " skeleton_id, glue_part_A_id, glue_part_B_id, glue_prepared_at,"
        " station_id, jig_id, user_id, date_time_id, temp_humi_dew_id,"
        " valid, dca_upload_flag, used) VALUES ('2S_18_9_NIS-88002', ?, ?,"
        " 1, 1, '2025-01-13 08:00:00', 1, 1, ?, ?, ?, 1, 0, 0)",
        (ids["sensor_gluing"], ids["skeleton2"], ids["user"], ids["dt"], ids["thd"]),
    )
    conn.commit()
    conn.close()
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_module_pipeline_burnin_compare_skip(app_env, auth_client):
    """Two burnin runs for one module: the later row whose stop datetime is
    EARLIER than the stored entry takes the compare-false arc (existing
    kept)."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    hg = ids["hybrid_gluing"]
    btr = (
        "INSERT INTO BurninTestTable (run, run_status, iteration_plan, valid,"
        " run_start_date_time_id, run_stop_date_time_id, run_start_user_id,"
        " station_id, module1L_id, module1L_dca_upload_flag,"
        " module2L_dca_upload_flag, module3L_dca_upload_flag,"
        " module4L_dca_upload_flag, module5L_dca_upload_flag,"
        " module1R_dca_upload_flag, module2R_dca_upload_flag,"
        " module3R_dca_upload_flag, module4R_dca_upload_flag,"
        " module5R_dca_upload_flag) VALUES (?, 'stop', '1', 1, ?, ?, ?,"
        " 1, ?, 0,0,0,0,0,0,0,0,0,0)"
    )
    # late-dated run first (earlier in DESC result sets both surface)
    conn.execute(btr, ("r-new", ids["dt"], ids["dt"], ids["user"], hg))
    conn.execute(btr, ("r-old", 999997, 999997, ids["user"], hg))
    conn.commit()
    conn.close()
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_module_pipeline_second_comment_same_module(app_env, auth_client):
    """Two comment entries for one module exercise the
    `current is None` false arc in latest_comment_map."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    mac = (
        "INSERT INTO ModuleAdditionalCommentTable (comment, files, valid,"
        " user_id, date_time_id, sensor_gluing_id) VALUES (?,"
        " NULL, 1, ?, ?, ?)"
    )
    conn.execute(mac, ("first note", ids["user"], ids["dt"], ids["sensor_gluing"]))
    conn.execute(mac, ("second note", ids["user"], ids["dt"], ids["sensor_gluing"]))
    conn.commit()
    conn.close()
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_module_pipeline_sg_only_weird_name(app_env, auth_client):
    """A Sensor-Gluing-only module whose name has no '_18_' pattern:
    derive_module_type returns None and the CP-fallback regex misses
    (`if _match:` false arc)."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        "INSERT INTO SensorGluingTable (module_id, module_spacing,"
        " cooling_point, glue_prepared_at, top_sensor_id, bottom_sensor_id,"
        " main_bridge_L_id, main_bridge_R_id, stump_bridge_seh_id,"
        " glue_part_A_id, glue_part_B_id, jig_id, station_id,"
        " module_carrier_id, user_id, date_time_id, temp_humi_dew_id, valid,"
        " used, dca_upload_flag) VALUES ('WEIRD-SG-ONLY', 1.5, 5,"
        " '2025-01-18 08:00:00', ?, ?, ?, ?, ?, 1, 1, 1, 1, NULL, ?, ?, ?,"
        " 1, 0, 1)",
        (
            ids["sensor_top"],
            ids["sensor_bot"],
            ids["mb_l"],
            ids["mb_r"],
            ids["sb"],
            ids["user"],
            ids["dt"],
            ids["thd"],
        ),
    )
    conn.commit()
    conn.close()
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_cp_summary_falsy_name_and_duplicate_module(app_env, auth_client):
    """cp_summary vtrx_name falsy arc (dangling vtrx join) plus a duplicate
    module id inside one cp_type (`not in` false arc)."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        "UPDATE SkeletonTable SET vtrx_id = 999998 WHERE id = ?", (ids["skeleton2"],)
    )
    conn.execute(
        "INSERT INTO HybridGluingTable (module_id, sensor_gluing_id,"
        " skeleton_id, glue_part_A_id, glue_part_B_id, glue_prepared_at,"
        " station_id, jig_id, user_id, date_time_id, temp_humi_dew_id,"
        " valid, dca_upload_flag, used) VALUES ('2S_18_7_NIS-77001', ?, ?,"
        " 1, 1, '2025-01-14 08:00:00', 1, 1, ?, ?, ?, 1, 1, 0)",
        (ids["sensor_gluing"], ids["skeleton2"], ids["user"], ids["dt"], ids["thd"]),
    )
    conn.commit()
    conn.execute(
        "INSERT INTO HybridGluingTable (module_id, sensor_gluing_id,"
        " skeleton_id, glue_part_A_id, glue_part_B_id, glue_prepared_at,"
        " station_id, jig_id, user_id, date_time_id, temp_humi_dew_id,"
        " valid, dca_upload_flag, used) VALUES ('2S_18_7_NIS-77001', ?, ?,"
        " 1, 1, '2025-01-15 08:00:00', 1, 1, ?, ?, ?, 1, 1, 0)",
        (
            ids["sensor_gluing"],
            ids["skeleton2"],
            ids["user"],
            ids["dt"],
            ids["thd"],
        ),
    )
    conn.commit()
    conn.close()
    resp = auth_client.get("/cp_summary", follow_redirects=False)
    assert resp.status_code == 200


def test_inventory_with_feh_and_gb_variants(app_env, auth_client):
    """Inventory FEH Left+Right and GB 5P+6P rows drive every breakdown
    elif label arc."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        "UPDATE GroundBalancerTable SET ground_balancer_id = '5P-1'"
        " WHERE id = (SELECT id FROM GroundBalancerTable LIMIT 1)"
    )
    conn.execute(
        "INSERT INTO GroundBalancerTable (ground_balancer_id,"
        " material_receiver_common_id, valid, used, detach_dca_upload_flag)"
        " VALUES ('6P-1', ?, 1, 0, 0)",
        (ids["mrc"],),
    )
    conn.commit()
    conn.close()
    resp = auth_client.get("/inventory", follow_redirects=False)
    assert resp.status_code == 200


def test_module_pipeline_wbeh_flag_row(app_env, auth_client):
    """test_passed is NOT NULL in the schema (the None arm is pragma'd);
    a full pipeline render exercises the real WBEH arm."""
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_upload_cleanup_missing_file_arc(app_env, auth_client, monkeypatch):
    """Save-loop exception after files were (pretend-)written: cleanup sees
    a path that no longer exists -> os.path.exists false arc."""
    _seed_qc_sensor(app_env, "S-QC-FINAL")
    import io as _io

    # make f.save write to a path that a monkeypatched exists() denies
    real_exists = os.path.exists
    monkeypatch.setattr(
        app_module.os.path,
        "exists",
        lambda p: False if str(p).endswith(".png") else real_exists(p),
    )
    monkeypatch.setattr(
        app_module.db.session,
        "commit",
        lambda: (_ for _ in ()).throw(RuntimeError("commit boom")),
    )
    resp = auth_client.post(
        "/api/visual-inspection/upload",
        data={
            "sensor_label": "S-QC-FINAL",
            "images": (_io.BytesIO(b"x"), "a.png", "image/png"),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 500


def test_potato_viewer_non_burnin_row(app_env, auth_client):
    """potato_viewer with a non-BurninTestTable row (if false arc) plus a
    burnin row grouped."""
    with app_env.app.app_context():
        from database_tables import PotatoTable

        for wf in ("OtherTable", "BurninTestTable"):
            app_env.db.session.add(
                PotatoTable(
                    module_name=f"M-{wf[:4]}",
                    working_datetime=datetime.datetime(2025, 1, 1),
                    temperature=20,
                    test_type="t",
                    ph2acf_version="v",
                    run_type="r",
                    analysis_version="a",
                    grader_version="g",
                    grade="A",
                    status="ok",
                    workflow_table=wf,
                )
            )
        app_env.db.session.commit()
    resp = auth_client.get("/potato_viewer", follow_redirects=False)
    assert resp.status_code == 200


def test_full_reset_potato_open_fails(app_env, auth_client, monkeypatch):
    """full_reset_potato_table when os.open raises: lock_fd stays None and
    the finally close is skipped (if lock_fd is not None false arc)."""
    lock_path = os.path.join(os.getcwd(), "reset-openfail.json")
    monkeypatch.setattr(app_module, "RESET_LOCK_FILE_PATH", lock_path)

    def boom(*a, **k):
        """Stub simulating a lock-file open failure."""
        raise OSError("cannot open")

    monkeypatch.setattr(app_module.os, "open", boom)
    resp = auth_client.get("/full_reset_potato_table", follow_redirects=False)
    assert resp.status_code == 302


def test_module_pipeline_seh_and_sgl_null_names(app_env, auth_client):
    """module_pipeline: a skeleton whose seh_id dangles (SEH sweep NULL
    seh_id continue) and a SensorGluing row referencing an empty-name
    sensor (sgl `if not m` continue)."""
    with app_env.app.app_context():
        from database_tables import (
            GroundBalancerTable,
            JigTable,
            SEHTable,
            SensorGluingTable,
            SensorTable,
            SkeletonTable,
            VTRxTable,
            HybridGluingTable,
        )

        ids = factories.seed_full_chain(app_env)
        empty_sensor = SensorTable(sensor_id="", material_receiver_common_id=ids["mrc"])
        empty_seh = SEHTable(seh_id="", material_receiver_common_id=ids["mrc"])
        gb = GroundBalancerTable(
            ground_balancer_id="GB-NULL", material_receiver_common_id=ids["mrc"]
        )
        vtrx = VTRxTable(vtrx_id="VTRX-NULL", material_receiver_common_id=ids["mrc"])
        env = app_env
        env.db.session.add_all([empty_sensor, empty_seh, gb, vtrx])
        env.db.session.flush()
        jig = env.db.session.query(JigTable).first()
        null_seh_skel = SkeletonTable(
            skeleton_id="SKEL-NULL-SEH",
            feh_L_id=ids["feh_l"],
            feh_R_id=ids["feh_r"],
            seh_id=ids["seh"],
            vtrx_id=vtrx.id,
            ground_balancer_id=gb.id,
            carrier_id=jig.id,
            bending_tool_seh_id=ids["jig"]["sehbt_jig_1"],
            bending_tool_gb_id=ids["jig"]["gbbt_jig_1"],
            user_id=ids["user"],
            date_time_id=ids["dt"],
            temp_humi_dew_id=ids["thd"],
        )
        empty_name_skel = SkeletonTable(
            skeleton_id="",
            feh_L_id=ids["feh_l"],
            feh_R_id=ids["feh_r"],
            seh_id=empty_seh.id,
            vtrx_id=vtrx.id,
            ground_balancer_id=gb.id,
            carrier_id=jig.id,
            bending_tool_seh_id=ids["jig"]["sehbt_jig_1"],
            bending_tool_gb_id=ids["jig"]["gbbt_jig_1"],
            user_id=ids["user"],
            date_time_id=ids["dt"],
            temp_humi_dew_id=ids["thd"],
        )
        env.db.session.add_all([null_seh_skel, empty_name_skel])
        env.db.session.flush()
        hg = HybridGluingTable(
            module_id="2S_18_9_NIS-99003",
            sensor_gluing_id=ids["sensor_gluing"],
            skeleton_id=null_seh_skel.id,
            glue_part_A_id=1,
            glue_part_B_id=1,
            glue_prepared_at=datetime.datetime(2025, 1, 15, 8, 0),
            station_id=ids["station"]["center_assembly_1"],
            jig_id=ids["jig"]["hgf_jig_1"],
            user_id=ids["user"],
            date_time_id=ids["dt"],
            temp_humi_dew_id=ids["thd"],
        )
        sg = SensorGluingTable(
            module_id="2S_18_9_NIS-99004",
            module_spacing=1,
            cooling_point=5,
            glue_prepared_at=datetime.datetime(2025, 1, 16, 8, 0),
            top_sensor_id=empty_sensor.id,
            bottom_sensor_id=empty_sensor.id,
            main_bridge_L_id=ids["mb_l"],
            main_bridge_R_id=ids["mb_r"],
            stump_bridge_seh_id=empty_seh.id,
            glue_part_A_id=1,
            glue_part_B_id=1,
            jig_id=ids["jig"]["sgf_jig_1"],
            station_id=ids["station"]["center_assembly_1"],
            user_id=ids["user"],
            date_time_id=ids["dt"],
            temp_humi_dew_id=ids["thd"],
        )
        env.db.session.add_all([hg, sg])
        env.db.session.commit()
        # dangling seh reference on the SEH-sweep skeleton
        from sqlalchemy import text

        env.db.session.execute(
            text("UPDATE SkeletonTable SET seh_id = 999995 WHERE id = :i"),
            {"i": null_seh_skel.id},
        )
        env.db.session.commit()
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_skeleton_pipeline_null_and_empty_names(app_env, auth_client):
    """skeleton_pipeline: named skeletons whose working_datetime join
    dangles or holds a garbage string (parse None/ValueError legs), and a
    test row on an empty-name skeleton (st continue)."""
    with app_env.app.app_context():
        from database_tables import (
            JigTable,
            SEHTable,
            SkeletonTable,
            SkeletonTestTable,
            VTRxTable,
            GroundBalancerTable,
        )

        ids = factories.seed_full_chain(app_env)
        env = app_env
        empty_seh = SEHTable(seh_id="", material_receiver_common_id=ids["mrc"])
        gb = GroundBalancerTable(
            ground_balancer_id="GB-NAMES", material_receiver_common_id=ids["mrc"]
        )
        vtrx = VTRxTable(vtrx_id="VTRX-NAMES", material_receiver_common_id=ids["mrc"])
        env.db.session.add_all([empty_seh, gb, vtrx])
        env.db.session.flush()
        jig = env.db.session.query(JigTable).first()
        skeleton_rows = []
        for name in ("", "SKEL-GARBAGE", "SKEL-DANGLING"):
            skeleton_rows.append(
                SkeletonTable(
                    skeleton_id=name,
                    feh_L_id=ids["feh_l"],
                    feh_R_id=ids["feh_r"],
                    seh_id=empty_seh.id,
                    vtrx_id=vtrx.id,
                    ground_balancer_id=gb.id,
                    carrier_id=jig.id,
                    bending_tool_seh_id=ids["jig"]["sehbt_jig_1"],
                    bending_tool_gb_id=ids["jig"]["gbbt_jig_1"],
                    user_id=ids["user"],
                    date_time_id=ids["dt"],
                    temp_humi_dew_id=ids["thd"],
                )
            )
        env.db.session.add_all(skeleton_rows)
        env.db.session.flush()
        from sqlalchemy import text

        # garbage / dangling datetimes for the named skeletons
        env.db.session.execute(
            text(
                "INSERT INTO DateTimeTable (working_datetime,"
                " record_insertion_datetime)"
                " VALUES ('garbage-sp2', 'garbage-sp2')"
            )
        )
        garbage_dt = (
            env.db.session.execute(text("SELECT max(id) AS id FROM DateTimeTable"))
            .mappings()
            .first()["id"]
        )
        env.db.session.execute(
            text("UPDATE SkeletonTable SET date_time_id = :d WHERE id = :i"),
            {"d": garbage_dt, "i": skeleton_rows[1].id},
        )
        env.db.session.execute(
            text("UPDATE SkeletonTable SET date_time_id = 999993 WHERE id = :i"),
            {"i": skeleton_rows[2].id},
        )
        # a test row referencing the empty-name skeleton
        env.db.session.add(
            SkeletonTestTable(
                gipht_version="g",
                user_id=ids["user"],
                date_time_id=ids["dt"],
                temp_humi_dew_id=ids["thd"],
                skeleton_id=skeleton_rows[0].id,
                station_id=ids["station"]["center_assembly_1"],
            )
        )
        env.db.session.commit()
    resp = auth_client.get("/skeleton_pipeline", follow_redirects=False)
    assert resp.status_code == 200
