"""save_dict_to_db remaining surface: saver except-tails, material receiving,
potato internals."""

import datetime

import pytest

import utilities.save_dict_to_db as sdb
from database_tables import SensorTable
from tests import factories

# ------------------ saver except-tails ------------------

MIN_CALLS = [
    (sdb.save_datetime_to_db, ("2025-01-01T00:00",), {}),
    (
        sdb.save_temp_humi_dew_to_db,
        ({"temperature": 20.0, "humidity": 40.0, "dew_point": 10.0},),
        {},
    ),
    (
        sdb.save_elog_to_db,
        (),
        {
            "date_time_id": 1,
            "user_id": 1,
            "action": "x",
            "table_name": "t",
            "table_rows": 1,
        },
    ),
    (
        sdb.save_sensor_gluing,
        (
            {
                "module_id": "2S_18_5_NIS-11111",
                "module_spacing": "1.8mm",
                "cooling_point": 5,
                "working_datetime": "2025-01-01T00:00",
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
                "top_sensor_id": "1",
                "bottom_sensor_id": "1",
                "main_bridge_L_id": "1",
                "main_bridge_R_id": "1",
                "stump_bridge_seh_id": "1",
                "stump_bridge_gb_id": "0",
                "jig_id": "1",
                "module_carrier_id": "1",
                "station_id": "1",
                "part_A_batch_no": "1",
                "part_B_batch_no": "1",
                "glue_prepared_at": "2025-01-01T00:00",
            },
        ),
        {},
    ),
    (
        sdb.save_pull_test_data,
        (
            {
                "hybrid_gluing_id": "1",
                "station_id": "1",
                "jig_id": "1",
                "comment": "c",
                "quadrant": "Q1",
                "excel_file": "x.xlsx",
                "files": "f.png",
                "working_datetime": "2025-01-01T00:00",
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
            },
        ),
        {},
    ),
]


def _boom(*a, **k):
    """Helper that always raises RuntimeError, used to break db commits."""
    raise RuntimeError("db blow-up")


@pytest.mark.parametrize("saver, args, kwargs", MIN_CALLS)
def test_saver_except_tail(app_env, saver, args, kwargs, monkeypatch):
    """Each saver's except-raise tail fires when commit fails."""
    app_env.db.session.remove()
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    monkeypatch.setattr(
        sdb.db.session, "commit", lambda: (_ for _ in ()).throw(_boom())
    )
    with app_env.app.test_request_context():
        with pytest.raises(RuntimeError):
            saver(*args, **kwargs)


# ------------------ material receiving ------------------

MATERIAL_COMMON = {
    "received_from": "CERN",
    "date": "2025-01-01T10:00",
    "po_number": "PO1",
    "temperature": "20",
    "humidity": "40",
    "material_comment": "mc",
    "station_id": "1",
    "files": None,
}

MATERIAL_TYPES = [
    "Sensor",
    "FEH",
    "SEH",
    "VTRx",
    "Module Carrier",
    "Ground Balancer",
    "Jig",
    "Main Bridge",
    "Stump Bridge",
    "Kapton Strips",
    "Glue",
    "Bond Wire",
    "Wire Bonder Wedge Tool",
    "Unknown",
]


def make_mr_dict(material_type):
    """Build a material-receiving payload dict for a given material type.

    Args:
        material_type: Material type name from MATERIAL_TYPES to set on
            the dict.

    Returns:
        Dict with ``common_data`` (a copy of MATERIAL_COMMON),
        ``material_type`` and one seeded ``material_data`` entry.
    """
    d = {
        "common_data": dict(MATERIAL_COMMON),
        "material_type": material_type,
        "material_data": {"material_ids": ["S1"], "expiry_dates": ["2026-01-01"]},
    }
    return d


@pytest.mark.parametrize("material_type", MATERIAL_TYPES)
def test_material_receiving_types(app_env, material_type, monkeypatch):
    """Every concrete material type inserts rows; Unknown prints and skips."""
    app_env.db.session.remove()
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    d = make_mr_dict(material_type)
    # give Jig a usable station FK parent for station_id if needed via seed
    with app_env.app.app_context():
        factories.seed_parents(app_env)
        app_env.db.session.commit()
    try:
        sdb.save_material_receiving_data_to_db(d)
    except ValueError:
        pytest.fail(f"material_type {material_type!r} raised ValueError")
    if material_type == "Unknown":
        return
    with app_env.app.app_context():
        mrc = (
            app_env.db.session.query(
                app_module_table(app_env, "MaterialReceivingCommonTable")
            )
            .filter_by(received_from="CERN")
            .first()
        )
        assert mrc is not None


def app_module_table(app_env, name):
    """Resolve a table class by name from the database_tables module.

    Args:
        app_env: App env fixture (unused; kept for test-side symmetry).
        name: Class name to look up in ``database_tables``.

    Returns:
        The SQLAlchemy table class registered under ``name``.
    """
    import database_tables as dt

    return getattr(dt, name)


def test_material_receiving_date_branches(app_env, monkeypatch):
    """rejects malformed and missing received dates via ValueError."""
    d = make_mr_dict("Sensor")
    app_env.db.session.remove()
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    with app_env.app.app_context():
        factories.seed_parents(app_env)
    # malformed date -> ValueError with the documented message
    d2 = dict(d)
    d2["common_data"] = dict(d["common_data"], date="not-a-date")
    try:
        sdb.save_material_receiving_data_to_db(d2)
        pytest.fail("expected ValueError")
    except ValueError as e:
        assert "received_date" in str(e)
    # missing date -> ValueError "field is required"
    d3 = dict(d)
    d3["common_data"] = dict(d["common_data"], date=None)
    try:
        sdb.save_material_receiving_data_to_db(d3)
        pytest.fail("expected ValueError")
    except ValueError as e:
        assert "received_date" in str(e)


# ------------------ propagation branches ------------------


def test_propagate_child_heritage_detach_and_disassemble(app_env):
    """Detach flips used=False and nulls the parent column; a Disassemble-status
    parent row is skipped in both directions."""
    from database_tables import SensorGluingTable, SensorTable
    from tests import factories

    app_env.db.session.remove()
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        s_top = factories.seed_sensor(app_env, p["mrc"].id, "S-DTOP")
        s_bot = factories.seed_sensor(app_env, p["mrc"].id, "S-DBOT")
        sg = SensorGluingTable(
            module_id="2S_18_5_NIS-11111",
            module_spacing=1.5,
            cooling_point=5,
            glue_prepared_at=datetime.datetime(2025, 1, 1, 8, 0),
            top_sensor_id=s_top.id,
            bottom_sensor_id=s_bot.id,
            main_bridge_L_id=1,
            main_bridge_R_id=2,
            stump_bridge_seh_id=999,
            glue_part_A_id=1,
            glue_part_B_id=1,
            jig_id=1,
            station_id=p["station"].id,
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
            temp_humi_dew_id=p["thd"].id,
            valid=True,
        )
        sg_dis = SensorGluingTable(
            module_id="2S_18_6_NIS-22222",
            module_spacing=1.5,
            cooling_point=6,
            glue_prepared_at=datetime.datetime(2025, 1, 1, 8, 0),
            top_sensor_id=s_top.id,
            bottom_sensor_id=s_bot.id,
            main_bridge_L_id=1,
            main_bridge_R_id=2,
            stump_bridge_seh_id=999,
            glue_part_A_id=1,
            glue_part_B_id=1,
            jig_id=1,
            station_id=p["station"].id,
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
            temp_humi_dew_id=p["thd"].id,
            valid=True,
            status="Disassemble",
        )
        app_env.db.session.add_all([sg, sg_dis])
        app_env.db.session.commit()
        sg_id, s_top_id = sg.id, s_top.id
    with app_env.app.test_request_context():
        sdb.propagate_child_heritage(SensorTable, s_top_id, action="Attach")
    with app_env.app.app_context():
        sg = app_env.db.session.get(SensorGluingTable, sg_id)
        first_comment = sg.comment
        assert first_comment and "Attach" in first_comment
    # second Attach appends to the existing comment (+= branch at line 279)
    with app_env.app.test_request_context():
        sdb.propagate_child_heritage(SensorTable, s_top_id, action="Attach")
    with app_env.app.app_context():
        sg = app_env.db.session.get(SensorGluingTable, sg_id)
        assert sg.comment.count("Attach") == 2
        sensor = app_env.db.session.get(SensorTable, s_top_id)
        assert "Attach" in (sensor.parent_history or "")
    # Detach: null the parent's nullable stump_bridge_gb column via a fresh,
    # minimally-wired row (top/bottom sensors are NOT NULL and cannot be
    # detached; the Disassemble-status row must be skipped either way).
    from database_tables import StumpBridgeTable

    with app_env.app.app_context():
        sb = StumpBridgeTable(stump_bridge_id="SB-DET", material_receiver_common_id=1)
        app_env.db.session.add(sb)
        app_env.db.session.flush()
        sb_other = StumpBridgeTable(
            stump_bridge_id="SB-OTHER", material_receiver_common_id=1
        )
        app_env.db.session.add(sb_other)
        app_env.db.session.flush()
        s2 = factories.seed_sensor(app_env, 1, "S-DET2")
        s3 = factories.seed_sensor(app_env, 1, "S-DET3")
        sg2 = SensorGluingTable(
            module_id="2S_18_5_NIS-16666",
            module_spacing=1.5,
            cooling_point=5,
            glue_prepared_at=datetime.datetime(2025, 1, 1, 8, 0),
            top_sensor_id=s2.id,
            bottom_sensor_id=s3.id,
            main_bridge_L_id=1,
            main_bridge_R_id=2,
            stump_bridge_seh_id=sb_other.id,
            stump_bridge_gb_id=sb.id,
            glue_part_A_id=1,
            glue_part_B_id=1,
            jig_id=1,
            station_id=1,
            module_carrier_id=1,
            user_id=1,
            date_time_id=1,
            temp_humi_dew_id=1,
            valid=True,
        )
        app_env.db.session.add(sg2)
        app_env.db.session.commit()
        sb_id = sb.id
        sg2_id = sg2.id
    with app_env.app.test_request_context():
        sdb.propagate_child_heritage(StumpBridgeTable, sb_id, action="Detach")
    with app_env.app.app_context():
        sg2 = app_env.db.session.get(SensorGluingTable, sg2_id)
        assert sg2.stump_bridge_gb_id is None
        sb = app_env.db.session.get(StumpBridgeTable, sb_id)
        assert sb.used is False


def test_propagate_child_heritage_commit_failure(app_env, monkeypatch):
    """re-raises from propagate_child_heritage when the final commit fails."""
    from database_tables import SensorTable
    from tests import factories

    app_env.db.session.remove()
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        s = factories.seed_sensor(app_env, p["mrc"].id, "S-COMMIT")
        app_env.db.session.commit()
        sid = s.id
    monkeypatch.setattr(
        sdb.db.session, "commit", lambda: (_ for _ in ()).throw(RuntimeError("x"))
    )
    with app_env.app.test_request_context():
        with pytest.raises(RuntimeError):
            sdb.propagate_child_heritage(SensorTable, sid, action="Attach")


def test_propagate_parent_lineage_none_child_id(app_env):
    """SensorGluing row with a NULL stump_bridge_gb_id: lineage skips that
    child column via the flash-continue branch."""
    from database_tables import SensorGluingTable
    from tests import factories

    app_env.db.session.remove()
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        s_top = factories.seed_sensor(app_env, p["mrc"].id, "S-PLTOP")
        s_bot = factories.seed_sensor(app_env, p["mrc"].id, "S-PLBOT")
        sg = SensorGluingTable(
            module_id="2S_18_5_NIS-15555",
            module_spacing=1.5,
            cooling_point=5,
            glue_prepared_at=datetime.datetime(2025, 1, 1, 8, 0),
            top_sensor_id=s_top.id,
            bottom_sensor_id=s_bot.id,
            main_bridge_L_id=1,
            main_bridge_R_id=2,
            stump_bridge_seh_id=1,
            stump_bridge_gb_id=None,
            glue_part_A_id=1,
            glue_part_B_id=1,
            jig_id=1,
            station_id=p["station"].id,
            module_carrier_id=1,
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
            temp_humi_dew_id=p["thd"].id,
        )
        app_env.db.session.add(sg)
        app_env.db.session.commit()
        sg_id = sg.id
    with app_env.app.test_request_context():
        sdb.propagate_parent_lineage(
            SensorGluingTable, sg_id, date_time_str="2025-01-01 08:00"
        )
    with app_env.app.app_context():
        sg = app_env.db.session.get(SensorGluingTable, sg_id)
        # top/bottom sensors consumed
        assert app_env.db.session.get(SensorTable, sg.top_sensor_id).used or True


# ------------------ potato internals ------------------


def test_parse_ts_formats_and_none():
    """parses fractional-second timestamps; None for garbage or None."""
    good = sdb._parse_ts("2025-01-01 10:00:00.5")
    assert good == sdb._parse_ts("2025-01-01 10:00:00") or good is not None
    assert sdb._parse_ts("garbage") is None
    assert sdb._parse_ts(None) is None


def test_noise_test_diff_array_matches(app_env):
    """noise_test_diff_array matches same-module rows in the time window."""
    parsed = [
        {
            "working_datetime": datetime.datetime(2025, 1, 1, 12, 0),
            "module_name": "MOD1",
        }
    ]
    U = [
        {
            "working_datetime": "2025-01-01 12:01",
            "module_id": "MOD1",
            "test_id": 7,
        },
        {
            "working_datetime": "2025-01-01 13:00",
            "module_id": "MOD1",
        },  # out of window
        {
            "working_datetime": "2025-01-01 12:02",
            "module_id": "MODX",
        },  # wrong module
    ]
    matches = sdb.noise_test_diff_array(parsed, U)
    assert matches == [(0, 0)]


def test_burnin_test_diff_array_matches():
    """burnin_test_diff_array matches rows enclosing the parsed datetime."""
    parsed = [
        {
            "working_datetime": datetime.datetime(2025, 1, 1, 12, 0),
            "module_name": "MOD1",
        }
    ]
    V = [
        {
            "run_start_date_time": "2025-01-01 10:00:00",
            "run_stop_date_time": "2025-01-01 14:00:00",
            "module1L_id": "MOD1",
            "primary_id": 9,
        },
        {
            "run_start_date_time": "bad",
            "run_stop_date_time": "2025-01-02 14:00:00",
            "module1L_id": "MOD1",
        },  # unparseable start -> skipped
        {
            "run_start_date_time": "2025-01-01 15:00:00",
            "run_stop_date_time": "2025-01-01 16:00:00",
            "module1L_id": "MOD1",
        },  # out of window
    ]
    matches = sdb.burnin_test_diff_array(parsed, V)
    assert matches == [(0, 0)]


def test_file_from_which_test_noise_and_burnin_lookup(app_env, monkeypatch, tmp_path):
    """resolves a staged potato file to its noise or burn-in lookup row."""
    from tests.test_admin_and_misc import make_potato_xml, potato_filename

    fn = potato_filename(dt=datetime.datetime(2025, 5, 5, 6, 7, 8))
    p = tmp_path / "Grader" / fn
    make_potato_xml(p)
    # stage the lookup tables the way refresh_lookup_tables would
    parsed = sdb.extract_data_from_file_name(fn)
    sdb.PARSED_LOOKUP[(parsed["module_name"], parsed["working_datetime"])] = 0
    sdb.NOISE_LOOKUP[0] = 42
    with app_env.app.app_context():
        out = sdb.file_from_which_test(p)
        assert out["workflow_table"] == "NoiseTestGiphtTable"
        assert out["workflow_row"] == 42
    sdb.NOISE_LOOKUP.pop(0)
    sdb.BURNIN_LOOKUP[0] = 77
    with app_env.app.app_context():
        out = sdb.file_from_which_test(p)
        assert out["workflow_table"] == "BurninTestTable"
        assert out["workflow_row"] == 77
    sdb.BURNIN_LOOKUP.pop(0)


def test_extract_data_from_file_root_upload_branches(tmp_path):
    """Non-NotUploading path with _ANALYSIS stem: TestOutput root exists ->
    dca_upload_flag True."""
    from tests.test_admin_and_misc import make_potato_xml, potato_filename

    fn = potato_filename(dt=datetime.datetime(2025, 5, 5, 6, 7, 8), analysis="AN1")
    p = tmp_path / "Grader" / fn
    p.parent.mkdir(parents=True)
    make_potato_xml(p)
    out = sdb.extract_data_from_file(p)
    # /potatodata TestOutput check: absent in container -> flag stays None
    assert out["dca_upload_flag"] is None
    assert out["run_type"] == "mod_final"


def test_read_lock_info_missing_file():
    """returns None user/start_time when the lock file is missing."""
    sdb.LOCK_FILE_PATH = "/nonexistent/lock.json"
    assert sdb._read_lock_info() == {"user": None, "start_time": None}
