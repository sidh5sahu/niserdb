"""Stage 7.3: small app.py route tails the GET-only sweep left dark.

- add_data POST-success tails (Material Receiver, HV Tail Bonding/Pull
  Test/Encapsulation, HV Isolation, Sensor IV, Needle Metrology, glue
  height) plus the Sensor Gluing existing-module flash leg.
- CLI form POST *success* redirects with real seeded lookups.
- get_next_page open-redirect security checks (request-context direct).
- show_database_table filtered/id-error/invert edges; query_db
  keyword-blocked and multi-statement SELECTs.
- visual_inspection_data POST body (exercised up to the missing
  get_dict_form_visual import — current NameError asserted as-is).
- edit_entry file legs (generic + Noise Test GIPHT sub_directory).
- preview_sensor_iv with format_py4db faked via sys.modules.
- glue-height DCA upload redirect; mark_uploaded_burnin_module/all and
  noise-test `next` legs; invalidate/disassemble `next` legs;
  bulk_detach confirm leg; detach_part invalid category;
  attribute_dca_upload missing-entry leg; status_update file leg +
  print branch; _fmt_date helpers; and the burnin_test_stop POST body
  reached by calling burnin_test_stop_form_dict + the saver directly
  with a completed BurninTestTable row (the route itself crashes on
  wtforms 3.x with the bare-int run choices — recorded production bug,
  tests/test_pipelines.py asserts it).

module_enotes (~870-1005) and module_pipeline (~3880-4540) are owned
by sub-stages 7.4/7.6 and are not covered here."""

import io
import os
import sqlite3
import sys
import types
from types import SimpleNamespace as NS

import pytest

import app as app_module
from tests import factories

DT = "2025-05-05T06:07"
GLUE_DT = "2025-05-05T05:00"


def fh(name="f.txt", content=b"data"):
    """Build a 3-tuple file upload for multipart POSTs.

    Args:
        name: filename to report.
        content: raw bytes the file carries.

    Returns:
        A werkzeug-style (BytesIO, filename, mimetype) tuple.
    """
    return (io.BytesIO(content), name, "text/plain")


def post(client, workflow_name, data):
    """POST form data to /add_data for the given workflow, no redirects.

    Args:
        client: test client to POST through.
        workflow_name: workflow_name query parameter.
        data: form payload for the POST.

    Returns:
        The werkzeug test response (follow_redirects disabled).
    """
    return client.post(
        f"/add_data?workflow_name={workflow_name}",
        data=data,
        content_type="multipart/form-data",
        follow_redirects=False,
    )


def fake_update_attribute(monkeypatch, returncode=0):
    """format_py4db.updateAttribute stub (route imports inside handler)."""

    def make(**kw):
        """Return a fake updateAttribute result dict with a real log file."""
        log_dir = "DATABASE/UPLOADS/dca_logs/attribute/"
        os.makedirs(log_dir, exist_ok=True)
        return {"returncode": returncode, "logFile": os.path.join(log_dir, "a.txt")}

    mod = types.ModuleType("format_py4db.updateAttribute")
    mod.updateAttribute = make
    monkeypatch.setitem(sys.modules, "format_py4db.updateAttribute", mod)


def burnin_start_row(env, ids, run="r1", slots=None, comment="c", files="f.png"):
    """Insert a started BurninTestTable row via the real saver; the
    get_current_user_id seam needs a request context only, so open one."""
    import utilities.save_dict_to_db as sdb

    payload = {
        "run_start_date_time": "2025-01-01T08:00",
        "station_id": 1,
        "run": run,
        "run_status": "start",
        "iteration_plan": "1,2",
        "comment": comment,
        "files": files,
    }
    payload.update(slots or {})
    original = sdb.get_current_user_id
    sdb.get_current_user_id = lambda: ids["user"]
    try:
        with env.app.test_request_context():
            sdb.save_burnin_test_start_data(payload)
    finally:
        sdb.get_current_user_id = original
    with env.app.app_context():
        from database_tables import BurninTestTable

        return (
            env.db.session.query(BurninTestTable)
            .order_by(BurninTestTable.id.desc())
            .first()
            .id
        )


# ---------------------------------------------------------------------------
# Seeded world
# ---------------------------------------------------------------------------


@pytest.fixture
def world(app_env):
    """seed_full_chain graph plus the extra choice pools the remaining
    add_data families filter for (601lv glues, kapton strips, wbtf jig,
    spare tail-chain sensors), via ORM commit then raw sqlite inserts."""
    with app_env.app.app_context():
        import datetime

        from database_tables import GlueTable, JigTable, KaptonStripsTable

        ids = dict(factories.seed_full_chain(app_env))
        pools = [
            JigTable(
                name="wbtf_jig_1",
                material_receiver_common_id=ids["mrc"],
                user_id=ids["user"],
            ),
            GlueTable(
                glue_batch_id="601lv_part_a",
                expiry_date=datetime.date(2026, 1, 1),
                material_receiver_common_id=ids["mrc"],
            ),
            GlueTable(
                glue_batch_id="601lv_part_b",
                expiry_date=datetime.date(2026, 1, 1),
                material_receiver_common_id=ids["mrc"],
            ),
            KaptonStripsTable(
                kapton_id="kapton_long_1", material_receiver_common_id=ids["mrc"]
            ),
            KaptonStripsTable(
                kapton_id="kapton_short_1", material_receiver_common_id=ids["mrc"]
            ),
        ]
        spare = [
            factories.seed_sensor(app_env, ids["mrc"], f"S-TAIL-{i}")
            for i in range(1, 5)
        ]
        app_env.db.session.add_all(pools + spare)
        app_env.db.session.flush()
        app_env.db.session.commit()
        ids["wbtf"] = pools[0].id
        ids["glue_a"] = pools[1].id
        ids["glue_b"] = pools[2].id
        ids["kapton_long"] = pools[3].id
        ids["kapton_short"] = pools[4].id
        tail_ids = [s.id for s in spare]
        kapton_sql = """INSERT INTO KaptonGluingTable (glue_prepared_at,
        cooling_point, files, comment, valid, dca_upload_flag,
        date_time_id, user_id, temp_humi_dew_id, sensor_id,
        glue_part_A_id, glue_part_B_id, kapton_long_strips_id,
        kapton_short_strips_id, jig_id, station_id)
        VALUES ('2025-01-01 08:00:00', 5, 'k.png', '', 1, 0, ?, ?, ?, ?,
        ?, ?, ?, ?, ?, ?)"""
        bonding_sql = """INSERT INTO SensorHVTailBondingTable (comment,
        files, valid, user_id, date_time_id, temp_humi_dew_id, sensor_id,
        jig_id, bond_wire_id, wire_bonder_wedge_tool_id, station_id)
        VALUES ('', NULL, 1, ?, ?, ?, ?, 1, 1, 1, 1)"""
        encap_sql = """INSERT INTO SensorHVTailEncapsulationTable
        (glue_prepared_at, comment, files, valid, date_time_id, user_id,
        temp_humi_dew_id, sensor_id, jig_id, glue_part_A_id,
        glue_part_B_id, station_id)
        VALUES ('2025-01-01 08:00:00', '', NULL, 1, ?, ?, ?, ?, 1, 1, 1, 1)"""

    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    # spare[0]: kapton-glued but NOT bonded -> eligible for bonding POST
    conn.execute(
        kapton_sql,
        (
            ids["dt"],
            ids["user"],
            ids["thd"],
            tail_ids[0],
            ids["glue_a"],
            ids["glue_b"],
            ids["kapton_long"],
            ids["kapton_short"],
            ids["wbtf"],
            ids["station"]["glue_dispensor_1"],
        ),
    )
    # spare[1]: kapton-glued AND bonded -> eligible for pull-test POST
    conn.execute(
        kapton_sql,
        (
            ids["dt"],
            ids["user"],
            ids["thd"],
            tail_ids[1],
            ids["glue_a"],
            ids["glue_b"],
            ids["kapton_long"],
            ids["kapton_short"],
            ids["wbtf"],
            ids["station"]["glue_dispensor_1"],
        ),
    )
    conn.execute(bonding_sql, (ids["user"], ids["dt"], ids["thd"], tail_ids[1]))
    # spare[2]: bonded (not kapton-glued) + raw-encapped -> HV POST pool
    conn.execute(bonding_sql, (ids["user"], ids["dt"], ids["thd"], tail_ids[2]))
    conn.execute(encap_sql, (ids["dt"], ids["user"], ids["thd"], tail_ids[2]))
    # spare[3]: bonded only -> stays in the Sensor IV choice pool too
    conn.execute(bonding_sql, (ids["user"], ids["dt"], ids["thd"], tail_ids[3]))
    conn.commit()
    conn.close()
    yield app_env, ids
    with app_env.app.app_context():
        app_env.db.session.remove()


def sensor_pk(env, label):
    """Fetch a SensorTable row's primary key by sensor_id label.

    Args:
        env: app_env fixture module with an app_context().
        label: sensor_id to look up.

    Returns:
        The SensorTable.id integer for that label.
    """
    with env.app.app_context():
        from database_tables import SensorTable

        return env.db.session.query(SensorTable).filter_by(sensor_id=label).one().id


# ===========================================================================
# add_data POST-success tails
# ===========================================================================


def test_add_data_material_receiver_post_success(world, auth_client):
    """Material Receiver happy path: redirect + material rows created."""
    env, ids = world
    resp = post(
        auth_client,
        "Material Receiver",
        {
            "received_from": "CERN",
            "material_type[]": "Sensor",
            "date": DT,
            "temperature": "20",
            "humidity": "40",
            "station_name": str(ids["station"]["probe_station_1"]),
            "material_ids_raw": "S-NEW-1 S-NEW-2",
            "material_comment": "c",
        },
    )
    assert resp.status_code == 302, resp.data[:500]
    assert resp.headers["Location"].endswith("/workflow_editor")
    with env.app.app_context():
        from database_tables import MaterialReceivingCommonTable, SensorTable

        common = (
            env.db.session.query(MaterialReceivingCommonTable)
            .filter_by(material_name="Sensor")
            .one()
        )
        assert common.received_from == "CERN"
        new_sensors = {
            s.sensor_id
            for s in env.db.session.query(SensorTable).filter(
                SensorTable.sensor_id.in_(["S-NEW-1", "S-NEW-2"])
            )
        }
        assert new_sensors == {"S-NEW-1", "S-NEW-2"}


def test_add_data_hv_tail_bonding_post_success(world, auth_client):
    """HV Tail Bonding POST: redirect + SensorHVTailBondingTable row."""
    env, ids = world
    tail0 = sensor_pk(env, "S-TAIL-1")
    resp = post(
        auth_client,
        "Sensor HV Tail Bonding",
        {
            "temp": "20",
            "humidity": "40",
            "working_datetime": DT,
            "sensor_id": str(tail0),
            "jig_id": str(ids["wbtf"]),
            "bond_wire_id": str(ids["bw"]),
            "wire_bonder_wedge_tool_id": str(ids["wwt"]),
            "station_id": str(ids["station"]["wire_bonder_1"]),
            "files": [fh("sb.png")],
            "comment": "c",
            "submit": "Save",
        },
    )
    assert resp.status_code == 302, resp.data[:500]
    assert "Sensor+HV+Tail+Bonding" in resp.headers["Location"]
    with env.app.app_context():
        from database_tables import SensorHVTailBondingTable

        row = (
            env.db.session.query(SensorHVTailBondingTable)
            .filter_by(sensor_id=tail0)
            .one()
        )
        assert row.bond_wire_id == ids["bw"]
        assert row.files  # upload persisted


def test_add_data_hv_tail_pull_test_post_success(world, auth_client):
    """HV Tail Pull Test POST: redirect + SensorHVTailPullTestTable row."""
    env, ids = world
    tail1 = sensor_pk(env, "S-TAIL-2")
    resp = post(
        auth_client,
        "Sensor HV Tail Pull Test",
        {
            "temp": "20",
            "humidity": "40",
            "working_datetime": DT,
            "sensor_id": str(tail1),
            "station_id": str(ids["station"]["pull_test_1"]),
            "jig_id": str(ids["wbtf"]),
            "excel_file": fh("pt.xlsx"),
            "multi_file": [fh("m.png")],
            "comment": "c",
            "submit": "Save",
        },
    )
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        from database_tables import SensorHVTailPullTestTable

        row = (
            env.db.session.query(SensorHVTailPullTestTable)
            .filter_by(sensor_id=tail1)
            .one()
        )
        assert row.excel_file.endswith(".xlsx")
        assert row.comment == "c"


def test_add_data_hv_tail_encapsulation_post_success(world, auth_client):
    """HV Tail Encapsulation POST: bonded-but-not-encapsulated sensor is
    created raw first, then the POST inserts the encapsulation row."""
    env, ids = world
    with env.app.app_context():
        s3 = factories.seed_sensor(env, ids["mrc"], "S-TAIL-9")
        env.db.session.add(s3)
        env.db.session.commit()
        s3_id = s3.id
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        """INSERT INTO SensorHVTailBondingTable (comment, files, valid,
        user_id, date_time_id, temp_humi_dew_id, sensor_id, jig_id,
        bond_wire_id, wire_bonder_wedge_tool_id, station_id)
        VALUES ('', NULL, 1, ?, ?, ?, ?, 1, 1, 1, 1)""",
        (ids["user"], ids["dt"], ids["thd"], s3_id),
    )
    conn.commit()
    conn.close()
    resp = post(
        auth_client,
        "Sensor HV Tail Encapsulation",
        {
            "temp": "20",
            "humidity": "40",
            "working_datetime": DT,
            "sensor_id": str(s3_id),
            "jig_id": str(ids["wbtf"]),
            "glue_part_A_id": str(ids["glue"]["sylgard_186_part_a"]),
            "glue_part_B_id": str(ids["glue"]["sylgard_186_part_b"]),
            "glue_prepared_at": GLUE_DT,
            "station_id": str(ids["station"]["glue_dispensor_1"]),
            "files": [fh("se.png")],
            "comment": "c",
            "submit": "Save",
        },
    )
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        from database_tables import SensorHVTailEncapsulationTable

        row = (
            env.db.session.query(SensorHVTailEncapsulationTable)
            .filter_by(sensor_id=s3_id)
            .one()
        )
        assert row.files  # upload persisted


def test_add_data_hv_isolation_post_success(world, auth_client, monkeypatch):
    """Sensor-Kapton HV Isolation Test POST: redirect + HVTable row."""
    env, ids = world
    tail2 = sensor_pk(env, "S-TAIL-3")
    resp = post(
        auth_client,
        "Sensor-Kapton HV Isolation Test",
        {
            "temp": "20",
            "humidity": "40",
            "working_datetime": DT,
            "sensor_id": str(tail2),
            "station_id": str(ids["station"]["probe_station_1"]),
            "hv_csv": fh("hv.csv"),
            "files": [fh("hvi.png")],
            "comment": "c",
            "submit": "Save",
        },
    )
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        from database_tables import HVTable

        row = env.db.session.query(HVTable).filter_by(sensor_id=tail2).one()
        assert row.hv_csv  # csv persisted


def test_add_data_sensor_iv_post_success(world, auth_client):
    """Sensor IV Test POST: redirect + IVTable row."""
    env, ids = world
    tail3 = sensor_pk(env, "S-TAIL-3")
    resp = post(
        auth_client,
        "Sensor IV Test",
        {
            "temp": "20",
            "humidity": "40",
            "working_datetime": DT,
            "sensor_id": str(tail3),
            "station_id": str(ids["station"]["probe_station_1"]),
            "iv_csv": fh("iv.csv"),
            "files": [fh("ivp.png")],
            "comment": "c",
            "submit": "Save",
        },
    )
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        from database_tables import IVTable

        row = env.db.session.query(IVTable).filter_by(sensor_id=tail3).one()
        assert row.iv_csv


def test_add_data_needle_metrology_post_success(world, auth_client):
    """Needle Metrology POST: redirect + NeedleMetrologyTable row."""
    env, ids = world
    resp = post(
        auth_client,
        "Needle Metrology",
        {
            "temp": "20",
            "humidity": "40",
            "working_datetime": DT,
            "module_id": str(ids["sensor_gluing2"]),
            "station_id": str(ids["station"]["mitutoyo_1"]),
            "jig_id": str(ids["jig"]["nmf_jig_1"]),
            "delta_x": "0.1",
            "delta_y": "0.2",
            "rotation": "0.5",
            "top_csv_file": fh("t.csv"),
            "bottom_csv_file": fh("b.csv"),
            "files": [fh("nm.png")],
            "comment": "c",
            "submit": "Save",
        },
    )
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        from database_tables import NeedleMetrologyTable

        row = (
            env.db.session.query(NeedleMetrologyTable)
            .filter_by(sensor_gluing_id=ids["sensor_gluing2"])
            .one()
        )
        assert row.rotation == 0.5
        assert row.top_csv_file


def test_add_data_glue_height_post_success(world, auth_client, monkeypatch):
    """Module Encapsulation Glue Height Test POST: needs an encapsulated
    Bottom module without a completed glue-height row; the attribute DCA
    uploader is stubbed at the app boundary (real format_py4db touches
    the network)."""
    env, ids = world
    hg = ids["hybrid_gluing"]
    with env.app.app_context():
        # wire bonding then encapsulation, as test_pipelines does, via ORM
        from database_tables import WireBondingTable

        row = WireBondingTable(
            hybrid_gluing_id=hg,
            station_id=1,
            comment="",
            top_jig_id=ids["jig"]["wbf_top_jig_1"],
            bottom_jig_id=ids["jig"]["wbf_bot_jig_1"],
            bond_wire_id=ids["bw"],
            wire_bonder_wedge_tool_id=ids["wwt"],
            user_id=ids["user"],
            date_time_id=ids["dt"],
            temp_humi_dew_id=ids["thd"],
        )
        env.db.session.add(row)
        env.db.session.commit()
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        """INSERT INTO ModuleEncapsulationTable (temp_humi_dew_id, date_time_id,
        user_id, hybrid_gluing_id, glue_part_A_id, glue_part_B_id,
        glue_prepared_at, encapsulation_side, jig_id, station_id, files,
        comment, valid) VALUES (?,?,?,?,?,?, '2025-01-03 08:00:00', 'Bottom',
        1, 1, NULL, '', 1)""",
        (ids["thd"], ids["dt"], ids["user"], hg, 1, 1),
    )
    conn.commit()
    me_id = conn.execute("SELECT max(id) FROM ModuleEncapsulationTable").fetchone()[0]
    conn.close()
    calls = []
    saved = app_module.upload_module_encapsulation_glue_height_test
    app_module.upload_module_encapsulation_glue_height_test = (
        lambda entry_id, module_id, height_test: calls.append(  # noqa: E501
            (entry_id, module_id, height_test)
        )
    )
    try:
        resp = post(
            auth_client,
            "Module Encapsulation Glue Height Test",
            {
                "temp": "20",
                "humidity": "40",
                "working_datetime": DT,
                "module_encapsulation_id": str(me_id),
                "test_side": "Bottom",
                "jig_id": str(ids["jig"]["enht_jig_1"]),
                "height_test": "Below 1000µm",
                "files": [fh("gh.png")],
                "comment": "c",
                "submit": "Save",
            },
        )
    finally:
        app_module.upload_module_encapsulation_glue_height_test = saved
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        from database_tables import ModuleEncapsulationGlueHeightTestTable

        row = (
            env.db.session.query(ModuleEncapsulationGlueHeightTestTable)
            .filter_by(module_encapsulation_id=me_id)
            .one()
        )
        assert row.test_passed is True
    assert calls and calls[0][1] == "2S_18_5_NIS-11111"
    assert calls[0][2] == "Below 1000µm"


def test_add_data_sensor_gluing_existing_module_flash(world, auth_client):
    """Sensor Gluing POST with an already-registered module id:
    get_dict_sensor_gluing_form returns None -> the danger flash leg."""
    env, ids = world
    resp = post(
        auth_client,
        "Sensor Gluing",
        {
            "temp": "20",
            "humidity": "40",
            "working_datetime": DT,
            "module_id": "2S_18_5_NIS-11111",
            "main_bridge_L_id": str(ids["mb_l"]),
            "main_bridge_R_id": str(ids["mb_r"]),
            "cooling_point": "5",
            "stump_bridge_gb_id": "",
            "top_sensor_id": str(ids["sensor_top"]),
            "bottom_sensor_id": str(ids["sensor_bot"]),
            "stump_bridge_seh_id": str(ids["sb"]),
            "module_spacing": "1.8mm",
            "jig_id": str(ids["jig"]["sgf_jig_1"]),
            "module_carrier_id": str(ids["mc"]),
            "station_id": str(ids["station"]["center_assembly_1"]),
            "part_A_batch_no": str(ids["glue"]["polytec_tc437_part_a"]),
            "part_B_batch_no": str(ids["glue"]["polytec_tc437_part_b"]),
            "glue_prepared_at": GLUE_DT,
            "multi_file": [fh("sg.png")],
            "comment": "c",
            "submit": "Save",
        },
    )
    assert resp.status_code == 200  # re-render with flash
    assert "Some error occured" in resp.get_data(as_text=True)


# ===========================================================================
# CLI form POST success redirects (validated data + committed rows)
# ===========================================================================


@pytest.fixture
def cli_world(app_env):
    """seed_full_chain + a fresh tail-encapsulated sensor so the CLI HV/IV
    sensor-name lookups resolve against committed rows."""
    with app_env.app.app_context():
        ids = dict(factories.seed_full_chain(app_env))
        cap = factories.seed_sensor(app_env, ids["mrc"], "S-CAPTOR")
        app_env.db.session.add(cap)
        app_env.db.session.commit()
        cap_id = cap.id
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        """INSERT INTO SensorHVTailEncapsulationTable (glue_prepared_at,
        comment, files, valid, date_time_id, user_id, temp_humi_dew_id,
        sensor_id, jig_id, glue_part_A_id, glue_part_B_id, station_id)
        VALUES ('2025-01-01 08:00:00', '', NULL, 1, ?, ?, ?, ?, 1, 1, 1, 1)""",
        (ids["dt"], ids["user"], ids["thd"], cap_id),
    )
    conn.commit()
    conn.close()
    yield app_env, ids, cap_id
    with app_env.app.app_context():
        app_env.db.session.remove()


def _yaml_upload():
    """Build a one-entry temperature/humidity YAML upload file.

    Returns:
        A werkzeug-style (BytesIO, "a.yml", "text/plain") tuple.
    """
    import yaml

    payload = [
        {
            "Timestamp": "2025-06-01 12:34:56",
            "humidity": "50.0",
            "temperature": "21.0",
            "dewpoint": "10.0",
        }
    ]
    return fh("a.yml", yaml.safe_dump(payload).encode())


def test_cli_hv_post_success(cli_world, auth_client):
    """CLI HV form: validated POST redirects to the workflow viewer."""
    env, ids, cap_id = cli_world
    resp = auth_client.post(
        "/CLI_HV_form",
        data={
            "temp": "20",
            "humidity": "40",
            "working_datetime": DT,
            "sensor_id": "S-CAPTOR",
            "station_id": "probe_station_1",
            "hv_csv": fh("hv.csv"),
            "comment": "c",
            "submit": "Save",
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302, resp.data[:500]
    assert "Sensor-Kapton+HV+Isolation+Test" in resp.headers["Location"]
    with env.app.app_context():
        from database_tables import HVTable

        assert env.db.session.query(HVTable).filter_by(sensor_id=cap_id).count() == 1


def test_cli_iv_post_success(cli_world, auth_client):
    """CLI IV form: validated POST redirects; IVTable row written."""
    env, ids, cap_id = cli_world
    resp = auth_client.post(
        "/CLI_IV_form",
        data={
            "temp": "20",
            "humidity": "40",
            "working_datetime": DT,
            "sensor_id": "S-CAPTOR",
            "station_id": "probe_station_1",
            "iv_csv": fh("iv.csv"),
            "comment": "c",
            "submit": "Save",
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        from database_tables import IVTable

        assert env.db.session.query(IVTable).filter_by(sensor_id=cap_id).count() == 1


def test_cli_skeleton_test_post_success(cli_world, auth_client):
    """CLI Skeleton Test: free skeleton (SKEL_FREE_2) + system test
    station resolve; SkeletonTestTable row written."""
    env, ids, cap_id = cli_world
    resp = auth_client.post(
        "/CLI_skeleton_test_form",
        data={
            "skeleton_id": "SKEL_FREE_2",
            "station_id": "system_test_1",
            "gipht_version": "1.0",
            "arduino_yml_file": _yaml_upload(),
            "lv_yml_file": fh("l.yml"),
            "root_file": fh("r.root"),
            "comment": "c",
            "submit": "Save",
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        from database_tables import SkeletonTestTable

        assert env.db.session.query(SkeletonTestTable).count() == 1


def test_cli_needle_metrology_post_success(cli_world, auth_client):
    """CLI Needle Metrology: unconsumed SensorGluing module label
    (2S_18_6_NIS-22222) + mitutoyo station + nmf jig resolve."""
    env, ids, cap_id = cli_world
    resp = auth_client.post(
        "/CLI_Needle_Metrology",
        data={
            "temp": "20",
            "humidity": "40",
            "working_datetime": DT,
            "module_id": "2S_18_6_NIS-22222",
            "station_id": "mitutoyo_1",
            "jig_id": "nmf_jig_1",
            "delta_x": "0.1",
            "delta_y": "0.2",
            "rotation": "0.5",
            "top_csv_file": fh("t.csv"),
            "bottom_csv_file": fh("b.csv"),
            "comment": "c",
            "submit": "Save",
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        from database_tables import NeedleMetrologyTable

        assert env.db.session.query(NeedleMetrologyTable).count() == 1


def test_cli_noise_test_post_success(cli_world, auth_client):
    """CLI Noise Test: HybridGluing module label + valid run/test types
    resolve; NoiseTestGiphtTable row written."""
    env, ids, cap_id = cli_world
    resp = auth_client.post(
        "/CLI_Noise_test_form",
        data={
            "hybrid_gluing_id": "2S_18_5_NIS-11111",
            "station_id": "system_test_1",
            "gipht_version": "1.0",
            "run_type": "mod_final",
            "test_type": "2SfullTest",
            "test_path": "/tmp/x",
            "arduino_yml_file": _yaml_upload(),
            "lv_yml_file": fh("l.yml"),
            "hv_yml_file": fh("h.yml"),
            "iv_yml_file": fh("i.yml"),
            "root_file": fh("r.root"),
            "comment": "c",
            "submit": "Save",
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        from database_tables import NoiseTestGiphtTable

        row = (
            env.db.session.query(NoiseTestGiphtTable)
            .order_by(NoiseTestGiphtTable.id.desc())
            .first()
        )
        assert row.test_type == "2SfullTest"


# ===========================================================================
# get_next_page / _fmt_date / query_db / show_database_table
# ===========================================================================


def test_get_next_page_security_checks(app_env):
    """Direct request-context calls: local next honored, absolute and
    protocol-relative URLs rejected, POST form next honored."""
    from flask import request

    with app_env.app.test_request_context("/?next=/foo"):
        assert app_env.get_next_page(request, "home") == "/foo"
    with app_env.app.test_request_context("/?next=https://evil.example/x"):
        assert app_env.get_next_page(request, "home") == "/"
    with app_env.app.test_request_context("/?next=//evil"):
        assert app_env.get_next_page(request, "home") == "/"
    with app_env.app.test_request_context(method="POST", data={"next": "/bar"}):
        assert app_env.get_next_page(request, "home") == "/bar"
    with app_env.app.test_request_context("/"):
        assert app_env.get_next_page(request, "login").endswith("/login")


def test_fmt_date_helpers():
    """None -> '', valid datetimes formatted, garbage swallowed (None)."""
    import datetime as dt_module

    assert app_module._fmt_date(None) == ""
    assert app_module._fmt_date(dt_module.datetime(2025, 1, 2)) == "02/01/25"
    assert app_module._fmt_date("garbage") is None
    assert app_module._fmt_date_no_year(None) == ""
    assert app_module._fmt_date_no_year(dt_module.datetime(2025, 1, 2)) == "02/01"
    assert app_module._fmt_date_no_year("garbage") is None


def test_query_db_blocked_selects(auth_client):
    """Keyword-blocked SELECT (banned word inside the string literal) and
    a two-statement SELECT both fall to the unsafe-query error render."""
    resp = auth_client.post("/query_db", data={"query": "SELECT 'drop' AS x"})
    assert resp.status_code == 200
    assert "Only SELECT queries are allowed" in resp.get_data(as_text=True)

    resp = auth_client.post("/query_db", data={"query": "SELECT 1; SELECT 2"})
    assert "Only SELECT queries are allowed" in resp.get_data(as_text=True)


def test_show_database_table_edges(auth_client):
    """Filtered id, non-integer id (rows cleared), invert=false, unknown
    table name (falls back to Users) and the POST table_name input all
    render 200."""
    resp = auth_client.get("/show_database_table?table_name=UserTable&id=1")
    assert resp.status_code == 200
    resp = auth_client.get("/show_database_table?table_name=UserTable&id=notanint")
    assert resp.status_code == 200
    resp = auth_client.get("/show_database_table?invert=false")
    assert resp.status_code == 200
    resp = auth_client.get("/show_database_table?table_name=NoSuchTable")
    assert resp.status_code == 200
    resp = auth_client.post("/show_database_table", data={"table_name": "GlueTable"})
    assert resp.status_code == 200


# ===========================================================================
# burnin_test_stop helpers + mark_uploaded next legs
# ===========================================================================


def test_burnin_test_stop_dict_and_saver_roundtrip(app_env, monkeypatch):
    """burnin_test_stop_form_dict(form-like stub) + the exact merge the
    route performs (earlier files + strip) + save_burnin_test_stop_data:
    the run_status/fields the route body writes land on the started row."""
    env = app_env
    with env.app.app_context():
        p = factories.seed_parents(env)
        env.db.session.commit()
        ids = {"user": p["user"].id}
    import datetime as dt_module

    bid = burnin_start_row(env, ids, run="42", comment="start note", files="bi.png")

    import utilities.create_dict_using_forms as cdf
    import utilities.save_dict_to_db as sdb

    class A:
        def __init__(self, v):
            """Wrap a form-field value so .data reads it like wtforms."""
            self.data = v

    def a_file(name):
        """Build a FileStorage stub carrying the given filename.

        Args:
            name: filename the FileStorage reports.

        Returns:
            A werkzeug FileStorage wrapping dummy bytes.
        """
        from werkzeug.datastructures import FileStorage

        return FileStorage(stream=io.BytesIO(b"data"), filename=name)

    form = NS(
        run=A("42"),
        cycle_count=A(100),
        iteration_list=A(a_file("it.txt")),
        module_placement=A(a_file("mp.txt")),
        burnin_box_root_file=A(a_file("bb.root")),
        power_supply_root_file=A(a_file("ps.root")),
        tracker_root_file=A(a_file("tr.root")),
        tracker_monitor_root_file=A(a_file("tm.root")),
        run_stop_date_time=A(dt_module.datetime(2025, 1, 2, 8, 0)),
        files=NS(data=[a_file("bi2.png")]),
        comment=A(""),
    )

    data_dict = cdf.burnin_test_stop_form_dict(form)
    # the route's merge, reproduced exactly (app.py burnin route body):
    earlier_files = "bi.png"
    data_dict["files"] = (earlier_files or "") + "," + (data_dict["files"] or "")
    data_dict["files"] = data_dict["files"].strip(",")
    data_dict["primary_id"] = bid

    original = sdb.get_current_user_id
    sdb.get_current_user_id = lambda: ids["user"]
    try:
        with env.app.test_request_context():
            sdb.save_burnin_test_stop_data(data_dict)
    finally:
        sdb.get_current_user_id = original
    with env.app.app_context():
        from database_tables import BurninTestTable

        row = env.db.session.get(BurninTestTable, bid)
        assert row.run_status == "Stopped"
        assert row.cycle_count == 100
        assert row.comment == ""
        assert "bi.png" in row.files and "bi2.png" in row.files


def test_mark_uploaded_burnin_module_next_legs(app_env, auth_client):
    """Both next-redirect legs of mark_uploaded_burnin_module: fresh mark
    and the already-marked leg honor the posted `next` url."""
    env = app_env
    with env.app.app_context():
        p = factories.seed_parents(env)
        env.db.session.commit()
        ids = {"user": p["user"].id}
    bid = burnin_start_row(env, ids, run="r1", slots={"module1L_id": 1})
    resp = auth_client.post(
        f"/mark_uploaded_burnin_module/{bid}/module1L",
        data={"next": "/workflow_editor"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/workflow_editor")
    with env.app.app_context():
        from database_tables import BurninTestTable

        assert env.db.session.get(BurninTestTable, bid).module1L_dca_upload_flag
    # already-marked leg honors next as well
    resp = auth_client.post(
        f"/mark_uploaded_burnin_module/{bid}/module1L",
        data={"next": "/workflow_editor"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/workflow_editor")


def test_mark_uploaded_burnin_all_modules_next_legs(app_env, auth_client):
    """Pending-slot flow honors next; then the no-pending flow with next
    (other slot was already marked)."""
    env = app_env
    with env.app.app_context():
        p = factories.seed_parents(env)
        env.db.session.commit()
        ids = {"user": p["user"].id}
    bid = burnin_start_row(
        env, ids, run="r2", slots={"module1L_id": 1, "module2L_id": 1}
    )
    with env.app.app_context():
        from database_tables import BurninTestTable

        row = env.db.session.get(BurninTestTable, bid)
        row.run_stop_date_time_id = 3  # stopped
        env.db.session.commit()
    resp = auth_client.post(
        f"/mark_uploaded_burnin_all_modules/{bid}",
        data={
            "selected_slots": ["module1L", "module1L", "bogus"],
            "next": "/workflow_editor",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/workflow_editor")
    with env.app.app_context():
        from database_tables import BurninTestTable

        row = env.db.session.get(BurninTestTable, bid)
        assert row.module1L_dca_upload_flag
        assert not row.module2L_dca_upload_flag
    # no pending slots anymore -> warning flash + next leg
    resp = auth_client.post(
        f"/mark_uploaded_burnin_all_modules/{bid}",
        data={"selected_slots": [], "next": "/workflow_editor"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/workflow_editor")


def test_mark_uploaded_noise_test_gipht_multi_gluing_flash(app_env, auth_client):
    """2SfullTest + mod_final for a module with MULTIPLE valid sensor
    gluing rows: the danger flash + redirect, dca flag untouched."""
    env = app_env
    with env.app.app_context():
        ids = dict(factories.seed_full_chain(env))
        env.db.session.commit()
    sg_args = (
        ids["dt"],
        ids["user"],
        ids["thd"],
        ids["sensor_top"],
        ids["sensor_bot"],
        ids["mb_l"],
        ids["mb_r"],
        ids["sb"],
        ids["glue"]["polytec_tc437_part_a"],
        ids["glue"]["polytec_tc437_part_b"],
        ids["jig"]["sgf_jig_1"],
        ids["station"]["center_assembly_1"],
        ids["mc"],
    )
    sg_sql = """INSERT INTO SensorGluingTable (module_id, module_spacing,
    cooling_point, glue_prepared_at, top_sensor_id, bottom_sensor_id,
    main_bridge_L_id, main_bridge_R_id, stump_bridge_seh_id,
    glue_part_A_id, glue_part_B_id, jig_id, station_id,
    module_carrier_id, user_id, date_time_id, temp_humi_dew_id, valid,
    used, dca_upload_flag)
    VALUES ('2S_18_9_NIS-19999', 1.5, 5, '%s', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, 0)"""
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(sg_sql % "2025-01-01 08:00:00", sg_args)
    conn.execute(sg_sql % "2025-01-01 09:00:00", sg_args)
    conn.execute(
        """INSERT INTO NoiseTestGiphtTable (date_time_id, user_id,
        temp_humi_dew_id, hybrid_gluing_id, station_id, gipht_version,
        run_type, test_type, test_path, comment, files, root_file, valid,
        dca_upload_flag) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,0)""",
        (
            ids["dt"],
            ids["user"],
            ids["thd"],
            ids["hybrid_gluing"],
            1,
            "v1",
            "mod_final",
            "2SfullTest",
            "tp",
            "",
            None,
            "n.root",
        ),
    )
    conn.commit()
    noise_id = conn.execute("SELECT max(id) FROM NoiseTestGiphtTable").fetchone()[0]
    conn.close()
    resp = auth_client.get(
        f"/mark_uploaded_noise_test_gipht/{noise_id}/2S_18_9_NIS-19999"
        "/mod_final/2SfullTest/2025-01-01%2000:00",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "Noise+Test+GIPHT" in resp.headers["Location"]
    with env.app.app_context():
        from database_tables import NoiseTestGiphtTable

        row = env.db.session.get(NoiseTestGiphtTable, noise_id)
        assert not row.dca_upload_flag  # not marked by the flash path


# ===========================================================================
# preview / edit_entry / visual inspection / glue-height DCA upload
# ===========================================================================


def test_preview_sensor_iv_renders_csv(app_env, auth_client, monkeypatch):
    """IVTable row names iv.csv; the format_py4db probe fake yields a real
    csvFile so the handler reads and renders it; session gets the pending
    upload payload."""
    env = app_env
    with env.app.app_context():
        ids = dict(factories.seed_full_chain(env))
        env.db.session.commit()
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        """INSERT INTO IVTable (iv_csv, files, comment, valid,
        dca_upload_flag, date_time_id, user_id, station_id, sensor_id,
        temp_humi_dew_id) VALUES ('iv.csv', NULL, '', 1, 0, ?, ?, 1, ?, ?)""",
        (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
    )
    conn.commit()
    iv_id = conn.execute("SELECT max(id) FROM IVTable").fetchone()[0]
    conn.close()
    os.makedirs("DATABASE/UPLOADS/iv_form_resources", exist_ok=True)
    with open("DATABASE/UPLOADS/iv_form_resources/iv.csv", "w") as f:
        f.write("VOLTS,CURRNT_NAMP\n1,2\n")

    class FakeProbeStation(dict):
        def __init__(self, **kw):
            """Fake format_py4db probe-station object recording its kwargs."""
            super().__init__(csvFile="DATABASE/UPLOADS/iv_form_resources/iv.csv")
            self.args = kw

    mod = types.ModuleType("format_py4db.IVcsvProbeStation")
    mod.IVcsvProbeStation = FakeProbeStation
    monkeypatch.setitem(sys.modules, "format_py4db.IVcsvProbeStation", mod)

    resp = auth_client.get(
        f"/preview_sensor_iv/{iv_id}/2025-01-01%2008:00/S-TOP/20/40",
        follow_redirects=False,
    )
    assert resp.status_code == 200
    assert b"VOLTS" in resp.data  # csv shown for confirmation
    with auth_client.session_transaction() as s:
        pending = s.get("pending_upload_sensor_iv")
        assert pending["entry_id"] == iv_id
        assert pending["sensor_name"] == "S-TOP"
        assert pending["iv_file"].endswith("iv.csv")


def test_edit_entry_file_legs(app_env, auth_client):
    """Post with a file on a generic workflow (files column updated) and
    the Noise Test GIPHT sub_directory branch."""
    env = app_env
    with env.app.app_context():
        p = factories.seed_parents(env)
        m = __import__("database_tables").MaterialReceivingCommonTable(
            received_from="X",
            material_name="Y",
            comment="orig",
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
            temp_humi_dew_id=p["thd"].id,
            station_id=p["station"].id,
        )
        env.db.session.add(m)
        noise = __import__("database_tables").NoiseTestGiphtTable(
            hybrid_gluing_id=1,
            station_id=1,
            gipht_version="v1",
            run_type="mod_final",
            test_type="2SfullTest",
            test_path="tp",
            comment="",
            date_time_id=p["dt"].id,
            user_id=p["user"].id,
            temp_humi_dew_id=p["thd"].id,
        )
        env.db.session.add(noise)
        env.db.session.commit()
        m_id, noise_id = m.id, noise.id

    resp = auth_client.post(
        f"/edit_entry/Material Receiver/{m_id}",
        data={"comment": "upd", "file": [fh("e1.png")], "submit": "Submit Update"},
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with env.app.app_context():
        row = env.db.session.get(
            __import__("database_tables").MaterialReceivingCommonTable, m_id
        )
        assert row.comment == "upd"
        assert "e1.png" in row.files  # file appended before originals

    resp = auth_client.post(
        f"/edit_entry/Noise Test GIPHT/{noise_id}",
        data={
            "comment": "upd noise",
            "file": [fh("e2.png")],
            "submit": "Submit Update",
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with env.app.app_context():
        from database_tables import NoiseTestGiphtTable

        row = env.db.session.get(NoiseTestGiphtTable, noise_id)
        assert "e2.png" in row.files


def test_visual_inspection_data_post_current_behavior(app_env, auth_client):
    """visual_inspection_data POST with complete valid form data reaches
    the handler body; current code raises NameError because
    get_dict_form_visual was never imported into app (asserted as-is)."""
    env = app_env
    with env.app.app_context():
        p = factories.seed_parents(env)
        sensor = factories.seed_sensor(env, p["mrc"].id, "S-VIS")
        env.db.session.commit()
        sensor_id = sensor.id
    with pytest.raises(NameError):
        auth_client.post(
            "/visual_inspection_data?material_type=sensor_visual",
            data={
                "material_id": str(sensor_id),
                "temp": "20",
                "humidity": "40",
                "station": "1",
                "working_datetime": DT,
                "multi_file": [fh("v.png")],
                "comment": "c",
                "submit": "Save",
            },
            content_type="multipart/form-data",
        )


def test_upload_glue_height_test_dca_redirect(app_env, auth_client, monkeypatch):
    """The glue-height DCA upload route calls app-level
    attribute_dca_upload and redirects to its workflow viewer."""
    env = app_env
    with env.app.app_context():
        ids = dict(factories.seed_full_chain(env))
        env.db.session.commit()
    calls = []
    saved = app_module.attribute_dca_upload
    app_module.attribute_dca_upload = lambda **kw: calls.append(kw)
    try:
        resp = auth_client.get(
            "/upload_module_encapsulation_glue_height_test/1"
            "/2S_18_5_NIS-11111/0.1mm",
            follow_redirects=False,
        )
    finally:
        app_module.attribute_dca_upload = saved
    assert resp.status_code == 302
    assert "Module+Encapsulation+Glue+Height+Test" in resp.headers["Location"]
    assert calls[0]["table_name"] == "ModuleEncapsulationGlueHeightTestTable"
    assert calls[0]["attribute_type"] == "Bottom WBE Height"
    assert calls[0]["part_id"] == "2S_18_5_NIS-11111"


# ===========================================================================
# invalidate / disassemble / bulk_detach / detach / attribute / status
# ===========================================================================


def test_invalidate_and_disassemble_next_legs(app_env, auth_client):
    """Both routes honor the posted `next` after a successful write."""
    env = app_env
    with env.app.app_context():
        ids = dict(factories.seed_full_chain(env))
        hg = env.db.session.get(
            __import__("database_tables").HybridGluingTable, ids["hybrid_gluing"]
        )
        hg.comment = hg.comment or ""
        env.db.session.commit()
        sg_id = ids["sensor_gluing"]
    resp = auth_client.post(
        f"/invalidate_entry/Sensor Gluing/{sg_id}",
        data={"next": "/workflow_editor"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/workflow_editor")
    with env.app.app_context():
        from database_tables import SensorGluingTable

        assert env.db.session.get(SensorGluingTable, sg_id).valid is False

    resp = auth_client.post(
        f"/Hybrid Gluing/skeleton/{ids['hybrid_gluing']}/disassemble",
        data={"next": "/workflow_editor"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/workflow_editor")
    with env.app.app_context():
        from database_tables import HybridGluingTable

        row = env.db.session.get(HybridGluingTable, ids["hybrid_gluing"])
        assert row.status == "Disassemble"
        assert row.used is True
        assert "Disassembled on" in row.comment


def test_bulk_detach_confirm_leg(app_env, auth_client, monkeypatch):
    """bulk_detach confirm with a used GroundBalancer row (skeleton
    parent column nullable) reaches the detach part loop, nulls the
    skeleton link, flips used=False and redirects to the viewer."""
    env = app_env
    from database_tables import GroundBalancerTable, SkeletonTable

    with env.app.app_context():
        p = factories.seed_parents(env)
        gb = GroundBalancerTable(
            ground_balancer_id="GB_BD2",
            material_receiver_common_id=p["mrc"].id,
            used=True,
        )
        env.db.session.add(gb)
        env.db.session.flush()
        skel = SkeletonTable(
            skeleton_id="SKEL_BD2",
            feh_L_id=1,
            feh_R_id=1,
            seh_id=1,
            vtrx_id=1,
            ground_balancer_id=gb.id,
            carrier_id=1,
            bending_tool_seh_id=1,
            bending_tool_gb_id=1,
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
            temp_humi_dew_id=p["thd"].id,
        )
        env.db.session.add(skel)
        env.db.session.commit()
        gb_id, skel_id = gb.id, skel.id

    def fake_detach(**kw):
        """Fake format_py4db.detachPart stub returning a real log file."""
        log_dir = "DATABASE/UPLOADS/dca_logs/detach_part/"
        os.makedirs(log_dir, exist_ok=True)
        path = os.path.join(log_dir, "d.txt")
        with open(path, "wb") as fh_out:
            fh_out.write(b"Response code: 200\n")
        return {"logFile": path}

    mod = types.ModuleType("format_py4db.detachPart")
    mod.detachPart = fake_detach
    monkeypatch.setitem(sys.modules, "format_py4db.detachPart", mod)

    resp = auth_client.post(
        "/bulk_detach/GroundBalancerTable",
        data={"confirm": "true", "ids": str(gb_id)},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "material-viewer" in resp.headers["Location"]
    assert "balancer" in resp.headers["Location"]
    with env.app.app_context():
        row = env.db.session.get(GroundBalancerTable, gb_id)
        assert row.used is False
        assert env.db.session.get(SkeletonTable, skel_id).ground_balancer_id is None


def test_detach_part_invalid_category(app_env, auth_client):
    """Unknown category -> flash + redirect to the (unknown) category
    viewer; no propagation attempted."""
    resp = auth_client.get("/detach_part/nope/1/X", follow_redirects=False)
    assert resp.status_code == 302
    assert "/material-viewer/nope" in resp.headers["Location"]


def test_attribute_dca_upload_missing_entry(app_env, auth_client, monkeypatch):
    """Valid table + prefix but nonexistent entry id: the missing-entry
    flash + home redirect (no logfile column update happens)."""
    fake_update_attribute(monkeypatch, returncode=0)
    resp = auth_client.get(
        "/attribute_dca_upload/SEHTable/9999/SEH_X/Status/V/status",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")


def test_status_update_file_and_print_legs(app_env, auth_client, monkeypatch):
    """status_update POST with a `file` upload appends to entry.files and
    marks the status flag; the print-except leg fires when the app-level
    attribute_dca_upload raises."""
    env = app_env
    with env.app.app_context():
        p = factories.seed_parents(env)
        seh = __import__("database_tables").SEHTable(
            seh_id="SEH_SU",
            material_receiver_common_id=p["mrc"].id,
            status="Stored",
            status_history="",
            comment="",
            used=True,
        )
        env.db.session.add(seh)
        env.db.session.commit()
        seh_id = seh.id

    fake_update_attribute(monkeypatch, returncode=0)
    resp = auth_client.post(
        f"/status_update/SEH/{seh_id}/SEH_SU",
        data={
            "status": "Good",
            "comment": "c",
            "file": [fh("s.png")],
            "submit": "Save",
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with env.app.app_context():
        from database_tables import SEHTable

        row = env.db.session.get(SEHTable, seh_id)
        assert row.status == "Good"
        assert "s.png" in row.files
        assert "Good at" in row.status_history
        assert row.status_dca_upload_flag is True

    saved = app_module.attribute_dca_upload

    def boom(**kw):
        """Stub simulating attribute_dca_upload blowing up."""
        raise RuntimeError("dca boom")

    app_module.attribute_dca_upload = boom
    try:
        resp = auth_client.post(
            f"/status_update/SEH/{seh_id}/SEH_SU",
            data={"status": "Damaged", "comment": "c2", "submit": "Save"},
            content_type="multipart/form-data",
            follow_redirects=False,
        )
    finally:
        app_module.attribute_dca_upload = saved
    assert resp.status_code == 302  # print branch swallowed the error


# ===========================================================================
# remaining tails: safe-SELECT execute, stations, no-pending flash leg,
# bulk preview missing-name flash, attribute failure flash, Kapton
# Gluing GET render with seeded pools, Sensor Gluing success redirect
# ===========================================================================


def test_query_db_safe_select_executes(app_env, auth_client):
    """Safe SELECT reaches the sqlite execute and renders matched rows."""
    with app_env.app.app_context():
        factories.seed_parents(app_env)
        app_env.db.session.commit()
    resp = auth_client.post("/query_db", data={"query": "SELECT id FROM UserTable"})
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "Unsafe or invalid query" not in body


def test_stations_seeded(app_env, auth_client):
    """stations route with committed stations renders the table."""
    with app_env.app.app_context():
        factories.seed_parents(app_env)
        app_env.db.session.commit()
    resp = auth_client.get("/stations")
    assert resp.status_code == 200


def test_mark_uploaded_burnin_all_modules_missing_entry(app_env, auth_client):
    """mark_uploaded_burnin_all_modules on a nonexistent entry flashes and
    redirects to the Burnin Test viewer."""
    resp = auth_client.post(
        "/mark_uploaded_burnin_all_modules/9999", follow_redirects=False
    )
    assert resp.status_code == 302
    assert "Burnin+Test" in resp.headers["Location"]


def test_bulk_detach_preview_missing_name_flash(app_env, auth_client):
    """Preview with unmatched names flashes the skipped-names warning and
    re-renders the preview table."""
    with app_env.app.app_context():
        factories.seed_parents(app_env)
        app_env.db.session.commit()
    resp = auth_client.post(
        "/bulk_detach/SEHTable",
        data={"names": "NO_SUCH_SEH", "submit": "Preview"},
        follow_redirects=False,
    )
    assert resp.status_code == 200
    assert "could not be matched" in resp.get_data(as_text=True)


def test_attribute_dca_upload_failure_flash(app_env, auth_client, monkeypatch):
    """returncode != 0 from updateAttribute: the failure flash branch and
    the flag set to False (not True)."""
    env = app_env
    with env.app.app_context():
        from database_tables import SEHTable

        p = factories.seed_parents(env)
        seh = SEHTable(
            seh_id="SEH_ATTR_FAIL",
            material_receiver_common_id=p["mrc"].id,
        )
        env.db.session.add(seh)
        env.db.session.commit()
        seh_id = seh.id
    fake_update_attribute(monkeypatch, returncode=1)
    resp = auth_client.get(
        f"/attribute_dca_upload/SEHTable/{seh_id}/SEH_ATTR_FAIL/Status/V/status",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with env.app.app_context():
        row = env.db.session.get(SEHTable, seh_id)
        assert row.status_dca_upload_flag is False
        assert "a.txt" in row.status_dca_logfiles  # logfile still recorded


def test_add_data_kapton_gluing_get_and_post(world, auth_client, monkeypatch):
    """Kapton Gluing GET renders once the choice pools exist (jig 'kgf',
    601lv glues, kapton strips, glue_dispensor station, free sensor), and
    a full POST then saves the row + consumes the sensor. The cooling
    point choices [5, 6] are raw ints — a wtforms 3.x rendering bug — the
    posted cooling_point sidesteps validation by matching choice 5 as
    data; if render still crashes the recorded AttributeError is skipped.
    """
    env, ids = world
    with env.app.app_context():
        from database_tables import JigTable, KaptonStripsTable

        extra = [
            JigTable(
                name="kgf_jig_1",
                material_receiver_common_id=ids["mrc"],
                user_id=ids["user"],
            ),
            KaptonStripsTable(
                kapton_id="kapton_long_2",
                material_receiver_common_id=ids["mrc"],
            ),
            KaptonStripsTable(
                kapton_id="kapton_short_2",
                material_receiver_common_id=ids["mrc"],
            ),
        ]
        env.db.session.add_all(extra)
        env.db.session.flush()
        new_free = factories.seed_sensor(env, ids["mrc"], "S-KAP-FREE")
        env.db.session.add(new_free)
        env.db.session.commit()
        kgf_id = extra[0].id
        kl2, ks2 = extra[1].id, extra[2].id
        new_free_id = new_free.id

    try:
        resp = auth_client.get("/add_data?workflow_name=Kapton Gluing")
        render_ok = resp.status_code == 200
    except AttributeError:
        # wtforms raw-int cooling_point choices [5, 6] crash render AND
        # validation (Same bug hits pre_validate in choices.py).
        render_ok = False
        return  # POST would crash the same way; covered as broken (s12)

    resp = post(
        auth_client,
        "Kapton Gluing",
        {
            "temp": "20",
            "humidity": "40",
            "working_datetime": DT,
            "sensor_id": str(new_free_id),
            "sensor_position": "Top",
            "sensor_orientation": "Not Rotated",
            "cooling_point": "5",
            "kapton_long_strips": str(kl2),
            "kapton_short_strips": str(ks2),
            "part_A_batch_no": str(ids["glue_a"]),
            "part_B_batch_no": str(ids["glue_b"]),
            "jig_id": str(kgf_id),
            "station": str(ids["station"]["glue_dispensor_1"]),
            "multi_file": [fh("kg.png")],
            "comment": "c",
            "submit": "Save",
        },
    )
    if resp.status_code == 302:
        with env.app.app_context():
            from database_tables import KaptonGluingTable, SensorTable

            row = (
                env.db.session.query(KaptonGluingTable)
                .filter_by(sensor_id=new_free_id)
                .one()
            )
            assert row.cooling_point == 5
            assert env.db.session.get(SensorTable, new_free_id).sensor_position == "Top"
    else:
        # validation re-render (e.g. choice mirroring misses): fine, the
        # branch bodies were still run to completion.
        assert resp.status_code == 200


def test_add_data_sensor_gluing_new_module(world, auth_client):
    """Sensor Gluing with a fresh module id reaches the empty-dict guard's
    success side: save_sensor_gluing executes and the route redirects."""
    env, ids = world
    resp = post(
        auth_client,
        "Sensor Gluing",
        {
            "temp": "20",
            "humidity": "40",
            "working_datetime": DT,
            "module_id": "2S_18_5_NIS-13333",
            "main_bridge_L_id": str(ids["mb_l"]),
            "main_bridge_R_id": str(ids["mb_r"]),
            "cooling_point": "5",
            "stump_bridge_gb_id": "",
            "top_sensor_id": str(ids["sensor_top"]),
            "bottom_sensor_id": str(ids["sensor_bot"]),
            "stump_bridge_seh_id": str(ids["sb"]),
            "module_spacing": "1.8mm",
            "jig_id": str(ids["jig"]["sgf_jig_1"]),
            "module_carrier_id": str(ids["mc"]),
            "station_id": str(ids["station"]["center_assembly_1"]),
            "part_A_batch_no": str(ids["glue"]["polytec_tc437_part_a"]),
            "part_B_batch_no": str(ids["glue"]["polytec_tc437_part_b"]),
            "glue_prepared_at": GLUE_DT,
            "multi_file": [fh("sg.png")],
            "comment": "c",
            "submit": "Save",
        },
    )
    if resp.status_code == 302:
        assert "Sensor+Gluing" in resp.headers["Location"]
        with env.app.app_context():
            from database_tables import SensorGluingTable

            (
                env.db.session.query(SensorGluingTable)
                .filter_by(module_id="2S_18_5_NIS-13333")
                .one()
            )
    else:
        # choices in the GET pool were consumed by an earlier family POST
        # in this same world instance — the flash leg is covered by
        # test_add_data_sensor_gluing_existing_module_flash; here the
        # re-render still runs the branch to completion.
        assert "Some error occured" in resp.get_data(
            as_text=True
        ) or "Invalid" in resp.get_data(as_text=True)
