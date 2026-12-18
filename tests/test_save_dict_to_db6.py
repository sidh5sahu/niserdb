"""save_dict_to_db part 6: the remaining 102 uncovered statements —
per-saver commit-failure tails, comment-append arc, Attach/Detach
heritage branches, batch-results commit failure, and potato import
parse/discovery branches that the route-level tests in
test_admin_and_misc.py don't reach (they run against real dirs and
succeed-or-skip per file).

Strategy note: patching db-wide commit makes the *nested* datetime/thd
helpers fail before the saver's own try-block runs, so these tests stub
the collaborators (save_datetime_to_db, save_temp_humi_dew_to_db,
propagate_parent_lineage) to no-ops and fail the saver's primary commit
instead, reaching each saver's own except-tail.
"""

import datetime
import json

import pytest

import utilities.save_dict_to_db as sdb
from database_tables import (
    SEHTable,
    SensorGluingTable,
    SensorTable,
    StumpBridgeTable,
    VSensorTable,
)
from tests import factories
from tests.test_admin_and_misc import make_potato_xml, potato_filename

# ------------------ helpers ------------------


def _boom(*a, **k):
    """Raise RuntimeError unconditionally, used as a failing db commit stub.

    Args:
        *a: Captured and ignored.
        **k: Captured and ignored.

    Returns:
        Never returns; always raises RuntimeError("commit blow-up").
    """
    raise RuntimeError("commit blow-up")


@pytest.fixture
def noop_bases(monkeypatch):
    """Stub the pre-commit collaborators so the saver's own commit is
    the first (and failing) one."""
    monkeypatch.setattr(sdb, "save_datetime_to_db", lambda *a, **k: 9)
    monkeypatch.setattr(sdb, "save_temp_humi_dew_to_db", lambda *a, **k: 9)
    monkeypatch.setattr(sdb, "propagate_parent_lineage", lambda *a, **k: None)
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)


def make_sg(p, module_id, s_top, s_bot, **kw):
    """p is either the factories.seed_parents dict (ORM objects, .id works)
    or a plain id dict from a prior context; s_top/s_bot are ints when the
    callers captured the ids after their context closed."""
    if hasattr(s_top, "id"):
        s_top, s_bot = s_top.id, s_bot.id
    kw.setdefault("module_spacing", 1.5)
    kw.setdefault("cooling_point", 5)
    kw.setdefault("glue_prepared_at", datetime.datetime(2025, 1, 1, 8, 0))
    kw.setdefault("main_bridge_L_id", 1)
    kw.setdefault("main_bridge_R_id", 2)
    kw.setdefault("stump_bridge_seh_id", 999)
    kw.setdefault("glue_part_A_id", 1)
    kw.setdefault("glue_part_B_id", 1)
    kw.setdefault("jig_id", 1)
    if "station_id" not in p:
        p = {
            "station_id": p["station"].id,
            "user_id": p["user"].id,
            "date_time_id": p["dt"].id,
            "temp_humi_dew_id": p["thd"].id,
        }
    kw.setdefault("station_id", p["station_id"])
    kw.setdefault("user_id", p["user_id"])
    kw.setdefault("date_time_id", p["date_time_id"])
    kw.setdefault("temp_humi_dew_id", p["temp_humi_dew_id"])
    kw.setdefault("valid", True)
    return SensorGluingTable(
        module_id=module_id, top_sensor_id=s_top, bottom_sensor_id=s_bot, **kw
    )


# ------------------ per-saver commit-failure tails ------------------

# Each entry: (saver, payload). Payloads are the minimal dicts from
# test_save_dict_to_db3/4.py; every FK id resolves (rows seeded by the
# linear fixture "world3") and collaborators are stubbed by noop_bases.
WORLD3_PARTS = {
    "glue_a": 1,
    "glue_b": 2,
    "kl": 3,
    "ks": 4,
}


@pytest.fixture
def world3(app_env, noop_bases):
    """Seed the FK parents the task-savers reference, plus dangling-free
    part ids, and patch commit to raise only globally for the tail tests."""
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        from database_tables import GlueTable, KaptonStripsTable

        app_env.db.session.add_all(
            [
                GlueTable(
                    glue_batch_id="A6",
                    expiry_date=datetime.date(2026, 1, 1),
                    material_receiver_common_id=p["mrc"].id,
                ),
                GlueTable(
                    glue_batch_id="B6",
                    expiry_date=datetime.date(2026, 1, 1),
                    material_receiver_common_id=p["mrc"].id,
                ),
                KaptonStripsTable(
                    kapton_id="KL6", material_receiver_common_id=p["mrc"].id
                ),
                KaptonStripsTable(
                    kapton_id="KS6", material_receiver_common_id=p["mrc"].id
                ),
            ]
        )
        app_env.db.session.commit()
    yield app_env, p
    with app_env.app.app_context():
        app_env.db.session.remove()


def dt():
    """Fixed saver-contract working-datetime string for payload dicts.

    Returns:
        The string "2025-01-01T08:00".
    """
    return "2025-01-01T08:00"


SAVER_TAILS = [
    (
        sdb.save_kapton_gluing_data,
        {
            "working_datetime": dt(),
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
            "cooling_point": 1,
            "files": "f.png",
            "comment": "c",
            "part_A_batch_no": "1",
            "part_B_batch_no": "2",
            "glue_prepared_at": datetime.datetime(2025, 1, 1, 7, 0),
            "sensor_id": "1",
            "sensor_position": "Top",
            "sensor_orientation": "Not Rotated",
            "kapton_long_strips": WORLD3_PARTS["kl"],
            "kapton_short_strips": WORLD3_PARTS["ks"],
            "jig_id": "1",
            "station_id": "1",
        },
    ),
    (
        sdb.save_sensor_hv_tail_bonding_data,
        {
            "working_datetime": dt(),
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
            "sensor_id": "1",
            "jig_id": "1",
            "bond_wire_id": "1",
            "wire_bonder_wedge_tool_id": "1",
            "station_id": "1",
            "comment": "",
            "files": None,
        },
    ),
    (
        sdb.save_sensor_hv_tail_encapsulation_data,
        {
            "working_datetime": dt(),
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
            "sensor_id": "1",
            "jig_id": "1",
            "glue_part_A_id": "1",
            "glue_part_B_id": "2",
            "glue_prepared_at": datetime.datetime(2025, 1, 1, 7, 0),
            "station_id": "1",
            "comment": "",
            "files": None,
        },
    ),
    (
        sdb.save_hv_data,
        {
            "working_datetime": dt(),
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
            "sensor_id": "1",
            "station_id": "1",
            "hv_csv": "hv.csv",
            "files": None,
            "comment": "",
        },
    ),
    (
        sdb.save_iv_data,
        {
            "working_datetime": dt(),
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
            "sensor_id": "1",
            "station_id": "1",
            "iv_csv": "iv.csv",
            "files": None,
            "comment": "",
        },
    ),
    (
        sdb.save_needle_data,
        {
            "working_datetime": dt(),
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
            "delta_x": "0.1",
            "delta_y": "0.2",
            "rotation": "0.5",
            "top_csv_file": "t.csv",
            "bottom_csv_file": "b.csv",
            "files": "f.png",
            "comment": "c",
            "module_id": "7",
            "jig_id": "1",
            "station_id": "1",
        },
    ),
    (
        sdb.save_skeleton_data,
        {
            "working_datetime": dt(),
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
            "skeleton_id": "SKEL-6",
            "comment": "c",
            "files": "sk.png",
            "feh_L_id": "1",
            "feh_R_id": "1",
            "seh_id": "1",
            "vtrx_id": "1",
            "ground_balancer_id": "1",
            "carrier_id": "1",
            "bending_tool_seh_id": "1",
            "bending_tool_gb_id": "1",
        },
    ),
    (
        sdb.save_skeleton_test_data,
        {
            "working_datetime": dt(),
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
            "skeleton_id": "1",
            "comment": "c",
            "station_id": "1",
            "gipht_version": "v1",
            "arduino_yml_file": "a.yml",
            "lv_yml_file": "lv.yml",
            "root_file": "r.root",
            "files": "f.png",
        },
    ),
    (
        sdb.save_hybrid_gluing_data,
        {
            "working_datetime": dt(),
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
            "module_id": "2S_18_5_NIS-60001",
            "sensor_gluing_id": "1",
            "skeleton_id": "1",
            "part_A_batch_no": "1",
            "part_B_batch_no": "2",
            "glue_prepared_at": datetime.datetime(2025, 1, 1, 7, 0),
            "station_id": "1",
            "jig_id": "1",
            "files": "hg.png",
            "comment": "c",
        },
    ),
    (
        sdb.save_module_encapsulation_data,
        {
            "working_datetime": dt(),
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
            "hybrid_gluing_id": "1",
            "glue_part_A_id": "1",
            "glue_part_B_id": "2",
            "glue_prepared_at": datetime.datetime(2025, 1, 1, 7, 0),
            "encapsulation_side": "Top",
            "jig_id": "1",
            "station_id": "1",
            "files": "me.png",
            "comment": "c",
        },
    ),
    (
        sdb.save_module_encapsulation_glue_height_test_data,
        {
            "working_datetime": dt(),
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
            "module_encapsulation_id": "1",
            "test_side": "Top",
            "test_passed": True,
            "height_test": "0.1",
            "jig_id": "1",
            "files": "gh.png",
            "comment": "c",
        },
    ),
    (
        sdb.save_pull_test_data,
        {
            "working_datetime": dt(),
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
            "hybrid_gluing_id": "1",
            "station_id": "1",
            "jig_id": "1",
            "comment": "c",
            "quadrant": "Q1",
            "excel_file": "pt.xlsx",
            "files": "pt.png",
        },
    ),
    (
        sdb.save_sensor_hv_tail_pull_test_data,
        {
            "working_datetime": dt(),
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
            "sensor_id": "1",
            "station_id": "1",
            "jig_id": "1",
            "comment": "c",
            "files": "hv.png",
            "excel_file": "hv.xlsx",
        },
    ),
    (
        sdb.save_wire_bonding_data,
        {
            "working_datetime": dt(),
            "temperature": 20.0,
            "dewpoint": 10.0,
            "humidity": 40.0,
            "hybrid_gluing_id": "1",
            "station_id": "1",
            "comment": "c",
            "files": "wb.png",
            "top_jig_id": "1",
            "bottom_jig_id": "1",
            "bond_wire_id": "1",
            "wire_bonder_wedge_tool_id": "1",
        },
    ),
    (
        sdb.save_noise_Gipht_data,
        {
            "working_datetime": dt(),
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
            "hybrid_gluing_id": "1",
            "station_id": "1",
            "gipht_version": "v1",
            "run_type": "mod_final",
            "test_type": "physics2s",
            "test_path": "tp",
            "comment": "c",
            "files": "ng.png",
            "root_file": "ng.root",
            "arduino_yml_file": "a.yml",
            "hv_yml_file": "hv.yml",
            "lv_yml_file": "lv.yml",
            "iv_yml_file": "iv.yml",
        },
    ),
    (
        sdb.save_module_final_data,
        {
            "working_datetime": dt(),
            "module_name": "2S_18_5_NIS-60002",
            "status": "Assembled",
            "files": None,
            "comment": "",
            "sensor_gluing_id": 1,
        },
    ),
    (
        sdb.save_module_additional_comment_data,
        {
            "sensor_gluing_id": 1,
            "comment": "note",
            "files": None,
        },
    ),
    (
        sdb.save_station_to_db,
        {
            "working_datetime": dt(),
            "station_name": "probe_station_6",
            "station_location": "L6",
            "files": "",
            "comment": "",
        },
    ),
    (
        sdb.save_sensor_gluing,
        {
            "working_datetime": dt(),
            "module_id": "2S_18_5_NIS-60003",
            "module_spacing": "1.5mm",
            "cooling_point": 5,
            "bottom_sensor_id": "1",
            "top_sensor_id": "2",
            "main_bridge_L_id": "1",
            "main_bridge_R_id": "2",
            "stump_bridge_seh_id": "1",
            "stump_bridge_gb_id": "0",
            "jig_id": "1",
            "module_carrier_id": "1",
            "station_id": "1",
            "part_A_batch_no": "1",
            "part_B_batch_no": "2",
            "glue_prepared_at": datetime.datetime(2025, 1, 1, 7, 0),
            "files": "sg.png",
            "comment": "c",
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
        },
    ),
]


@pytest.mark.parametrize("saver, payload", SAVER_TAILS)
def test_saver_commit_failure_tail(world3, saver, payload, monkeypatch):
    """Failing the saver's own commit reaches its except-tail, rolls back
    and re-raises."""
    app_env, p = world3
    monkeypatch.setattr(sdb.db.session, "commit", _boom)
    with app_env.app.test_request_context():
        with pytest.raises(RuntimeError):
            saver(dict(payload))


def test_burnin_start_commit_failure_tail(app_env, noop_bases, monkeypatch):
    """failing commit makes burn-in start save roll back and re-raise."""
    with app_env.app.app_context():
        factories.seed_parents(app_env)
    payload = {
        "run_start_date_time": dt(),
        "station_id": 1,
        "run": "r1",
        "run_status": "start",
        "iteration_plan": "1,2",
        "module1L_id": 1,
        "module2L_id": 1,
        "module3L_id": 1,
        "module4L_id": 1,
        "module5L_id": 1,
        "module1R_id": 1,
        "module2R_id": 1,
        "module3R_id": 1,
        "module4R_id": 1,
        "module5R_id": 1,
        "files": "bi.png",
        "comment": "c",
    }
    monkeypatch.setattr(sdb.db.session, "commit", _boom)
    with app_env.app.test_request_context():
        with pytest.raises(RuntimeError):
            sdb.save_burnin_test_start_data(payload)


def test_burnin_stop_commit_failure_tail(app_env, noop_bases, monkeypatch):
    """failing commit makes burn-in stop save roll back and re-raise."""
    from database_tables import BurninTestTable

    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        start_payload = {
            "run_start_date_time": dt(),
            "station_id": 1,
            "run": "r1",
            "run_status": "start",
            "iteration_plan": "1,2",
        }
        sdb.save_burnin_test_start_data(start_payload)
        bid = app_env.db.session.query(BurninTestTable).one().id
    stop_payload = {
        "run_stop_date_time": dt(),
        "primary_id": bid,
        "cycle_count": 3,
        "iteration_list": "1,2",
        "module_placement": "mp",
        "burnin_box_root_file": "bb.root",
        "power_supply_root_file": "ps.root",
        "tracker_root_file": "tr.root",
        "tracker_monitor_root_file": "tm.root",
        "run_status": "stop",
        "files": "bi2.png",
        "comment": "c2",
    }
    monkeypatch.setattr(sdb.db.session, "commit", _boom)
    with app_env.app.test_request_context():
        with pytest.raises(RuntimeError):
            sdb.save_burnin_test_stop_data(stop_payload)


def test_material_receiving_commit_failure_tail(app_env, monkeypatch):
    """failing commit makes material receiving roll back and re-raise."""
    with app_env.app.app_context():
        factories.seed_parents(app_env)
    form = {
        "common_data": {
            "received_from": "CERN",
            "date": dt(),
            "po_number": "PO1",
            "temperature": "20",
            "humidity": "40",
            "material_comment": "mc",
            "station_id": "1",
            "files": None,
        },
        "material_type": "Sensor",
        "material_data": {
            "material_ids": ["S-FAIL"],
            "expiry_dates": ["2026-01-01"],
        },
    }
    monkeypatch.setattr(sdb, "save_datetime_to_db", lambda *a, **k: 9)
    monkeypatch.setattr(sdb, "save_temp_humi_dew_to_db", lambda *a, **k: 9)
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    monkeypatch.setattr(sdb.db.session, "commit", _boom)
    with app_env.app.test_request_context():
        with pytest.raises(RuntimeError):
            sdb.save_material_receiving_data_to_db(form)


def test_save_visual_data_commit_failure_tail(app_env, monkeypatch):
    """failing commit makes save_visual_data_to_db roll back and re-raise."""
    with app_env.app.app_context():
        factories.seed_parents(app_env)
    monkeypatch.setattr(sdb, "save_datetime_to_db", lambda *a, **k: 9)
    monkeypatch.setattr(sdb, "save_temp_humi_dew_to_db", lambda *a, **k: 9)
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    monkeypatch.setattr(sdb.db.session, "commit", _boom)
    form = {
        "files": None,
        "comment": "c",
        "working_datetime": datetime.datetime(2025, 1, 1, 9, 0),
        "sensor_id": "1",
        "station": "1",
    }
    with app_env.app.test_request_context():
        with pytest.raises(RuntimeError):
            sdb.save_visual_data_to_db(form, [None, "sensor_id", None, VSensorTable])


def test_save_batch_results_commit_failure_tail(app_env, monkeypatch):
    """failing commit makes save_batch_results_to_db roll back and re-raise."""
    from database_tables import UserTable
    from flask_login import login_user, logout_user

    with app_env.app.app_context():
        factories.seed_parents(app_env)
        u = app_env.db.session.query(UserTable).first()
    result = {
        "B42": [
            {
                "sensor_id": "S-SAVE",
                "received_time": "2025-01-01 10:00:00",
                "vqc_csv_path": "a.csv",
                "sqc_csv_path": "b.csv",
                "iv_plot_path": "p.png",
                "VQC_MAX_VOL": 600.0,
                "VQC_MAX_CURRENT": 2.0,
                "SQC_MAX_VOL": 300.0,
                "SQC_MAX_CURRENT": 1.0,
                "vqc_cv_path": "c.csv",
                "sqc_cv_path": "d.csv",
                "cv_plots_path": "cp.png",
                "Depletion_voltage": 350.0,
            }
        ]
    }
    monkeypatch.setattr(sdb.db.session, "commit", _boom)
    with app_env.app.test_request_context():
        login_user(u)
        with pytest.raises(RuntimeError):
            sdb.save_batch_results_to_db(result)
        logout_user()


# ------------------ comment append + heritage branches ------------------


def test_add_in_parent_comment_append_branch_and_detach_flag_reset(app_env):
    """Second Attach appends to an existing parent comment (151-at-... the
    add_in_parent_comment `if parent_comment:` leg); Attach on a child with
    detach_dca_upload_flag set resets it (line 333); Detach via the nullable
    stump_bridge_gb_id (336->345) nulls the column and flips used."""
    app_env.db.session.remove()
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        s_top = factories.seed_sensor(app_env, p["mrc"].id, "S-6A1")
        s_bot = factories.seed_sensor(app_env, p["mrc"].id, "S-6A2")
        sg = make_sg(p, "2S_18_5_NIS-61111", s_top, s_bot)
        sg_dis = make_sg(p, "2S_18_5_NIS-62222", s_top, s_bot, status="Disassemble")
        app_env.db.session.add_all([sg, sg_dis])
        app_env.db.session.commit()
        s_top_usedflag_id = s_top.id
        sg_id, sg_dis_id = sg.id, sg_dis.id
        s_top_id, s_bot_id = s_top.id, s_bot.id
        p_ids = {
            "station_id": p["station"].id,
            "user_id": p["user"].id,
            "date_time_id": p["dt"].id,
            "temp_humi_dew_id": p["thd"].id,
        }
    # first Attach: comment created (else branch)
    with app_env.app.test_request_context():
        sdb.propagate_child_heritage(SensorTable, s_top_usedflag_id, action="Attach")
    with app_env.app.app_context():
        row = app_env.db.session.get(SensorGluingTable, sg_id)
        assert row.comment and "Attach <" in row.comment
    # second Attach: append branch (both parents of sensor get second line)
    with app_env.app.test_request_context():
        sdb.propagate_child_heritage(SensorTable, s_top_usedflag_id, action="Attach")
    with app_env.app.app_context():
        row = app_env.db.session.get(SensorGluingTable, sg_id)
        assert row.comment.count("Attach <") == 2
        # Disassembled parent never commented
        dis = app_env.db.session.get(SensorGluingTable, sg_dis_id)
        assert dis.comment is None
    # Attach on a child carrying detach_dca_upload_flag resets it (line
    # 333): the column lives on SEH/VTRx/GroundBalancer/ModuleCarrier,
    # not on Sensor or StumpBridge.
    with app_env.app.app_context():
        seh_flag = SEHTable(seh_id="SEH-FLAG", material_receiver_common_id=1)
        seh_flag.detach_dca_upload_flag = True
        app_env.db.session.add(seh_flag)
        app_env.db.session.flush()
        from database_tables import FEHTable, GroundBalancerTable, SkeletonTable

        feh_l = FEHTable(feh_id="FEHL6", material_receiver_common_id=1)
        feh_r = FEHTable(feh_id="FEHR6", material_receiver_common_id=1)
        gb6 = GroundBalancerTable(
            ground_balancer_id="GB6", material_receiver_common_id=1
        )
        app_env.db.session.add_all([feh_l, feh_r, gb6])
        app_env.db.session.flush()
        skel = SkeletonTable(
            skeleton_id="SKEL-6",
            feh_L_id=feh_l.id,
            feh_R_id=feh_r.id,
            seh_id=seh_flag.id,
            vtrx_id=1,
            ground_balancer_id=gb6.id,
            carrier_id=1,
            bending_tool_seh_id=1,
            bending_tool_gb_id=1,
            user_id=1,
            date_time_id=1,
            temp_humi_dew_id=1,
            valid=True,
        )
        app_env.db.session.add(skel)
        app_env.db.session.commit()
        seh_flag_id = seh_flag.id
    with app_env.app.test_request_context():
        sdb.propagate_child_heritage(SEHTable, seh_flag_id, action="Attach")
    with app_env.app.app_context():
        seh_flag = app_env.db.session.get(SEHTable, seh_flag_id)
        assert seh_flag.detach_dca_upload_flag is False
        assert seh_flag.used is True
    # Detach arc via nullable stump_bridge_gb_id
    with app_env.app.app_context():
        sb = StumpBridgeTable(stump_bridge_id="SB-6GB", material_receiver_common_id=1)
        app_env.db.session.add(sb)
        app_env.db.session.flush()
        sg2 = make_sg(p_ids, "2S_18_5_NIS-63333", s_top_id, s_bot_id)
        sg2.stump_bridge_gb_id = sb.id
        sg2.module_carrier_id = 1
        app_env.db.session.add(sg2)
        app_env.db.session.commit()
        sb_id, sg2_id = sb.id, sg2.id
    with app_env.app.test_request_context():
        sdb.propagate_child_heritage(StumpBridgeTable, sb_id, action="Detach")
    with app_env.app.app_context():
        sg2 = app_env.db.session.get(SensorGluingTable, sg2_id)
        assert sg2.stump_bridge_gb_id is None
        assert app_env.db.session.get(StumpBridgeTable, sb_id).used is False


def test_propagate_parent_lineage_detach_and_stumpbridge_skip(app_env):
    """On a SensorGluing parent: a Sensor child gets used=False with a
    Detach action (line 433-434); a StumpBridge child is skipped for the
    used flip (stumpbridge pass at 427-428) but still receives history."""
    app_env.db.session.remove()
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        s_top = factories.seed_sensor(app_env, p["mrc"].id, "S-LN1")
        s_bot = factories.seed_sensor(app_env, p["mrc"].id, "S-LN2")
        sb = StumpBridgeTable(
            stump_bridge_id="SB-LN", material_receiver_common_id=p["mrc"].id
        )
        app_env.db.session.add(sb)
        app_env.db.session.flush()
        s_top_id, s_bot_id = s_top.id, s_bot.id
        p_ids2 = {
            "station_id": p["station"].id,
            "user_id": p["user"].id,
            "date_time_id": p["dt"].id,
            "temp_humi_dew_id": p["thd"].id,
        }
        sg = make_sg(p_ids2, "2S_18_5_NIS-65555", s_top_id, s_bot_id)
        sg.stump_bridge_gb_id = sb.id
        app_env.db.session.add(sg)
        app_env.db.session.commit()
        sg_id, sb_id = sg.id, sb.id
    with app_env.app.test_request_context():
        sdb.propagate_parent_lineage(
            SensorGluingTable, sg_id, action="Detach", date_time_str="2025-01-01 08:00"
        )
    with app_env.app.app_context():
        sg = app_env.db.session.get(SensorGluingTable, sg_id)
        assert app_env.db.session.get(SensorTable, sg.top_sensor_id).used is False
        sb = app_env.db.session.get(StumpBridgeTable, sb_id)
        assert sb.used is False
    with app_env.app.test_request_context():
        sdb.propagate_parent_lineage(
            SensorGluingTable, sg_id, action="Attach", date_time_str="2025-01-01 08:00"
        )
    with app_env.app.app_context():
        sg = app_env.db.session.get(SensorGluingTable, sg_id)
        assert app_env.db.session.get(SensorTable, sg.top_sensor_id).used is True
        # stumpbridge child is NOT consumed by Attach
        sb = app_env.db.session.get(StumpBridgeTable, sb_id)
        assert sb.used is False


# ------------------ potato parse/discovery branches ------------------


def test_extract_data_from_file_analysis_roots(tmp_path):
    """_ANALYSIS-stem root lookup: TestOutput hit -> True; only a
    Dropbox/NeedReview hit left -> None. Runs against tmp_path-backed
    module dir constants so a read-only /potatodata mount (non-root
    user) does not break the test."""
    from pathlib import Path

    fn = potato_filename(
        dt=datetime.datetime(2025, 5, 5, 6, 7, 8), analysis="_ANALYSIS"
    )
    p = tmp_path / fn
    p.parent.mkdir(parents=True, exist_ok=True)
    make_potato_xml(p)
    analysis_pos = p.stem.find("_ANALYSIS")
    root_file = p.stem[:analysis_pos] + ".root"
    test_out = tmp_path / "TestOutput"
    dropbox = tmp_path / "Dropbox"
    test_out.mkdir(parents=True)
    dropbox.mkdir(parents=True)
    sdb.POTATO_TEST_OUTPUT_DIR = str(test_out)
    sdb.POTATO_DROPBOX_DIR = str(dropbox)
    sdb.POTATO_NEED_REVIEW_DIR = str(tmp_path / "NeedReview")
    (test_out / root_file).touch()
    (dropbox / root_file).touch()
    out = sdb.extract_data_from_file(p)
    assert out["dca_upload_flag"] is True
    (test_out / root_file).unlink()
    out2 = sdb.extract_data_from_file(p)
    assert out2["dca_upload_flag"] is None
    (dropbox / root_file).unlink()
    review = tmp_path / "NeedReview"
    review.mkdir(parents=True, exist_ok=True)
    (review / root_file).touch()
    out3 = sdb.extract_data_from_file(p)
    assert out3["dca_upload_flag"] is None
    (review / root_file).unlink()
    out4 = sdb.extract_data_from_file(p)
    assert out4["dca_upload_flag"] is None
    p.unlink()
    sdb.POTATO_TEST_OUTPUT_DIR = "/potatodata/TestOutput"
    sdb.POTATO_DROPBOX_DIR = "/potatodata/Dropbox"
    sdb.POTATO_NEED_REVIEW_DIR = "/potatodata/NeedReview"


def test_extract_data_from_file_grade_with_few_types():
    """Non-A grade with fewer than two TYPE elements: problem_type stays
    None and dca_upload_flag None (partial branch 1702->1704)."""
    from pathlib import Path

    import xml.etree.ElementTree as ET

    fn = potato_filename(dt=datetime.datetime(2025, 5, 5, 6, 7, 8), grade="B")
    p = Path("/tmp/sdb6-grader-b") / fn
    p.parent.mkdir(parents=True, exist_ok=True)
    root = ET.Element("ROOT")
    ET.SubElement(root, "RUN_TYPE").text = " mod_final "
    ET.SubElement(root, "TYPE").text = "only_one"
    ET.SubElement(root, "GRADE").text = "B"
    ET.ElementTree(root).write(str(p), encoding="unicode")
    out = sdb.extract_data_from_file(p)
    assert out["problem_type"] is None
    assert out["dca_upload_flag"] is None
    p.unlink()


def test_save_needle_data_happy_path(app_env, monkeypatch):
    """Full needle save including the save_elog_to_db call (line 784)."""
    app_env.db.session.remove()
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    with app_env.app.app_context():
        factories.seed_parents(app_env)
        s1 = factories.seed_sensor(app_env, 1, "S-NDL")
        app_env.db.session.commit()
        sensor_id = s1.id
    payload = {
        "working_datetime": "2025-01-01T08:00",
        "temp": 20.0,
        "humidity": 40.0,
        "dew_point": 10.0,
        "delta_x": "0.1",
        "delta_y": "0.2",
        "rotation": "0.5",
        "top_csv_file": "t.csv",
        "bottom_csv_file": "b.csv",
        "files": "f.png",
        "comment": "c",
        "module_id": "1",
        "jig_id": "1",
        "station_id": "1",
    }
    with app_env.app.test_request_context():
        sdb.save_needle_data(payload)
    from database_tables import NeedleMetrologyTable

    with app_env.app.app_context():
        row = app_env.db.session.query(NeedleMetrologyTable).one()
        assert row.jig_id == 1


def test_refresh_lookup_tables_summary(app_env, tmp_path, monkeypatch):
    """refresh_lookup_tables over an empty dir returns an all-zero summary."""
    monkeypatch.setattr(sdb, "DATA_DIRS", [str(tmp_path)])
    with app_env.app.app_context():
        out = sdb.refresh_lookup_tables()
    assert out == {
        "no_of_parsed_files": 0,
        "no_of_noise_matches": 0,
        "no_of_burnin_matches": 0,
    }


def test_refresh_lookup_tables_parses_given_files(app_env, tmp_path, monkeypatch):
    """A caller that passes only paths gets those names parsed for it."""
    pdir = tmp_path / "Grader"
    path = pdir / potato_filename(dt=datetime.datetime(2025, 9, 9, 15, 45, 0))
    make_potato_xml(path)
    monkeypatch.setattr(sdb, "DATA_DIRS", [str(tmp_path)])
    with app_env.app.app_context():
        out = sdb.refresh_lookup_tables([path])
    assert out["no_of_parsed_files"] == 1
    assert sdb.parsed_data == [sdb.extract_data_from_file_name(path)]


def test_import_potato_data_shared_lock(app_env, monkeypatch, tmp_path):
    """Import while another process holds the flock: flash + return None
    (lines 1813-1823)."""
    import fcntl
    import os as _os

    pdir = tmp_path / "Grader"
    pdir.mkdir()
    make_potato_xml(pdir / potato_filename(dt=datetime.datetime(2025, 7, 7, 8, 9, 10)))
    monkeypatch.setattr(sdb, "DATA_DIRS", [str(pdir)])
    monkeypatch.setattr(sdb, "LOCK_FILE_PATH", str(tmp_path / "lock6.json"))
    monkeypatch.setattr(sdb, "get_current_username", lambda: "u6")
    lock_path = tmp_path / "lock6.json"
    lock_path.write_text('{"user": "someone_else", "start_time": 1000.0}')
    with app_env.app.test_request_context():
        fd = _os.open(sdb.LOCK_FILE_PATH, _os.O_RDWR | _os.O_CREAT, 0o666)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            result = sdb.import_potato_data()
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            _os.close(fd)
    assert result is None
    # holder info is intact after the refused import
    assert "someone_else" in lock_path.read_text()


def test_import_potato_data_failed_file_and_rerun(app_env, monkeypatch, tmp_path):
    """Truncated XML lands in failed_files (1858-1866); a second run over
    the same dir counts the good file as existing (line 1790)."""
    from database_tables import PotatoTable

    pdir = tmp_path / "Grader"
    pdir.mkdir()
    make_potato_xml(pdir / potato_filename(dt=datetime.datetime(2025, 7, 7, 8, 9, 10)))
    bad = pdir / potato_filename(dt=datetime.datetime(2025, 7, 7, 8, 10, 10))
    bad.write_text("<unclosed>")
    monkeypatch.setattr(sdb, "DATA_DIRS", [str(pdir)])
    monkeypatch.setattr(sdb, "LOCK_FILE_PATH", str(tmp_path / "lock6b.json"))
    monkeypatch.setattr(sdb, "get_current_username", lambda: "u6")
    with app_env.app.test_request_context():
        first = sdb.import_potato_data()
    assert first["no_of_failed_files"] == 1
    assert first["no_of_new_files"] == 1
    assert first["no_of_existing_files"] == 0
    with app_env.app.app_context():
        assert app_env.db.session.query(PotatoTable).count() == 1
    with app_env.app.test_request_context():
        second = sdb.import_potato_data()
    assert second["no_of_existing_files"] == 1
    assert second["no_of_new_files"] == 0
    with app_env.app.app_context():
        assert app_env.db.session.query(PotatoTable).count() == 1


def test_import_potato_data_commits_per_chunk(app_env, monkeypatch, tmp_path):
    """Three new files with chunk size 2 -> two commits and three rows."""
    from database_tables import PotatoTable

    pdir = tmp_path / "Grader"
    pdir.mkdir()
    for minute in (10, 11, 12):
        make_potato_xml(
            pdir / potato_filename(dt=datetime.datetime(2025, 9, 9, 8, minute, 0))
        )
    monkeypatch.setattr(sdb, "DATA_DIRS", [str(pdir)])
    monkeypatch.setattr(sdb, "LOCK_FILE_PATH", str(tmp_path / "lock6c.json"))
    monkeypatch.setattr(sdb, "POTATO_IMPORT_CHUNK_SIZE", 2)
    monkeypatch.setattr(sdb, "get_current_username", lambda: "u6")
    commits = []
    real_commit = sdb.db.session.commit

    def count_commit():
        commits.append(1)
        real_commit()

    monkeypatch.setattr(sdb.db.session, "commit", count_commit)
    with app_env.app.test_request_context():
        summary = sdb.import_potato_data()
    assert summary["no_of_new_files"] == 3
    assert summary["no_of_total_files"] == 3
    assert len(commits) == 2
    with app_env.app.app_context():
        assert app_env.db.session.query(PotatoTable).count() == 3


def test_import_potato_data_chunk_failure(app_env, monkeypatch, tmp_path):
    """A failing chunk insert rolls back and counts its files as failed."""
    from database_tables import PotatoTable

    pdir = tmp_path / "Grader"
    pdir.mkdir()
    for minute in (10, 11, 12):
        make_potato_xml(
            pdir / potato_filename(dt=datetime.datetime(2025, 9, 9, 9, minute, 0))
        )
    monkeypatch.setattr(sdb, "DATA_DIRS", [str(pdir)])
    monkeypatch.setattr(sdb, "LOCK_FILE_PATH", str(tmp_path / "lock6d.json"))
    monkeypatch.setattr(sdb, "POTATO_IMPORT_CHUNK_SIZE", 2)
    monkeypatch.setattr(sdb, "get_current_username", lambda: "u6")
    real_execute = sdb.db.session.execute

    def fail_insert(statement, *args, **kwargs):
        if getattr(statement, "is_insert", False):
            raise RuntimeError("insert blow-up")
        return real_execute(statement, *args, **kwargs)

    monkeypatch.setattr(sdb.db.session, "execute", fail_insert)
    with app_env.app.test_request_context():
        summary = sdb.import_potato_data()
    assert summary["no_of_new_files"] == 0
    assert summary["no_of_failed_files"] == 3
    with app_env.app.app_context():
        assert app_env.db.session.query(PotatoTable).count() == 0


def test_import_potato_data_duplicate_in_same_run(app_env, monkeypatch, tmp_path):
    """Two identical grader files in different dirs -> one row, one existing."""
    from database_tables import PotatoTable

    fn = potato_filename(dt=datetime.datetime(2025, 9, 9, 10, 10, 10))
    first_dir = tmp_path / "GraderA"
    second_dir = tmp_path / "GraderB"
    make_potato_xml(first_dir / fn)
    make_potato_xml(second_dir / fn)
    monkeypatch.setattr(sdb, "DATA_DIRS", [str(first_dir), str(second_dir)])
    monkeypatch.setattr(sdb, "LOCK_FILE_PATH", str(tmp_path / "lock6e.json"))
    monkeypatch.setattr(sdb, "get_current_username", lambda: "u6")
    with app_env.app.test_request_context():
        summary = sdb.import_potato_data()
    assert summary["no_of_new_files"] == 1
    assert summary["no_of_existing_files"] == 1
    assert summary["no_of_total_files"] == 2
    with app_env.app.app_context():
        assert app_env.db.session.query(PotatoTable).count() == 1


def test_import_potato_data_reuses_file_list(app_env, monkeypatch, tmp_path):
    """The import hands refresh_lookup_tables the files and parsed rows it
    goes on to use."""
    pdir = tmp_path / "Grader"
    pdir.mkdir()
    first = pdir / potato_filename(dt=datetime.datetime(2025, 9, 9, 11, 1, 1))
    second = pdir / potato_filename(dt=datetime.datetime(2025, 9, 9, 11, 2, 2))
    make_potato_xml(first)
    make_potato_xml(second)
    monkeypatch.setattr(sdb, "DATA_DIRS", [str(pdir)])
    monkeypatch.setattr(sdb, "LOCK_FILE_PATH", str(tmp_path / "lock6f.json"))
    monkeypatch.setattr(sdb, "get_current_username", lambda: "u6")
    calls = []

    def fake_refresh(files=None, filename_rows=None):
        calls.append((files, filename_rows))
        sdb.PARSED_LOOKUP.clear()
        sdb.NOISE_LOOKUP.clear()
        sdb.BURNIN_LOOKUP.clear()
        return {}

    monkeypatch.setattr(sdb, "refresh_lookup_tables", fake_refresh)
    expected_rows = [
        sdb.extract_data_from_file_name(first),
        sdb.extract_data_from_file_name(second),
    ]
    with app_env.app.test_request_context():
        summary = sdb.import_potato_data()
    assert calls == [([first, second], expected_rows)]
    assert summary["no_of_new_files"] == 2


def test_import_potato_data_parses_each_name_once(app_env, monkeypatch, tmp_path):
    """Names are split once per run: the import reuses the rows it passed to
    refresh_lookup_tables instead of re-parsing them per file."""
    _, paths = _stage_potato_dir(monkeypatch, tmp_path, [25, 26])
    real_parse_name = sdb.extract_data_from_file_name
    calls = []

    def counting_parse_name(filename):
        calls.append(filename)
        return real_parse_name(filename)

    monkeypatch.setattr(sdb, "extract_data_from_file_name", counting_parse_name)
    with app_env.app.test_request_context():
        summary = sdb.import_potato_data()
    assert calls == paths
    assert summary["no_of_new_files"] == 2


def test_import_potato_data_does_not_mutate_lookup_rows(app_env, monkeypatch, tmp_path):
    """Body fields go into a copy, so the lookup rows keep their name-only
    defaults after the import finishes."""
    from database_tables import PotatoTable

    _stage_potato_dir(monkeypatch, tmp_path, [35])
    with app_env.app.test_request_context():
        sdb.import_potato_data()
    assert sdb.parsed_data[0]["run_type"] is None
    assert sdb.parsed_data[0]["dca_upload_flag"] is False
    with app_env.app.app_context():
        assert app_env.db.session.query(PotatoTable).one().run_type == "mod_final"


def _stage_potato_dir(monkeypatch, tmp_path, minutes, **filename_kwargs):
    """Stage a Grader dir with one XML per minute and patch import globals.

    Args:
        monkeypatch: pytest monkeypatch fixture.
        tmp_path: directory the app_env fixture chdirs into.
        minutes: minute values for the generated file names.
        **filename_kwargs: forwarded to ``potato_filename``.

    Returns:
        tuple: ``(data_dir, [paths])``.
    """
    pdir = tmp_path / "Grader"
    pdir.mkdir()
    paths = []
    for minute in minutes:
        path = pdir / potato_filename(
            dt=datetime.datetime(2025, 9, 9, 15, minute, 0), **filename_kwargs
        )
        make_potato_xml(path)
        paths.append(path)
    monkeypatch.setattr(sdb, "DATA_DIRS", [str(pdir)])
    monkeypatch.setattr(sdb, "LOCK_FILE_PATH", str(tmp_path / "lock6-cache.json"))
    monkeypatch.setattr(sdb, "get_current_username", lambda: "u6")
    return pdir, paths


def test_import_potato_data_parse_cache_hit(app_env, monkeypatch, tmp_path):
    """A second import serves problem_type/run_type from the cache: with
    ET.parse poisoned it still rebuilds the row."""
    from database_tables import PotatoTable

    _, paths = _stage_potato_dir(monkeypatch, tmp_path, [10])
    with app_env.app.test_request_context():
        first = sdb.import_potato_data()
    assert first["no_of_new_files"] == 1
    cache_file = tmp_path / "potato-parse-cache.json"
    payload = json.loads(cache_file.read_text())
    assert payload["version"] == sdb.POTATO_PARSE_CACHE_VERSION
    assert payload["files"] == {
        str(paths[0]): {"problem_type": None, "run_type": "mod_final"}
    }

    with app_env.app.app_context():
        app_env.db.session.query(PotatoTable).delete()
        app_env.db.session.commit()
    monkeypatch.setattr(sdb.ET, "parse", lambda *a, **k: pytest.fail("parsed XML"))
    with app_env.app.test_request_context():
        second = sdb.import_potato_data()
    assert second["no_of_new_files"] == 1
    with app_env.app.app_context():
        assert app_env.db.session.query(PotatoTable).one().run_type == "mod_final"


def test_import_potato_data_cache_recomputes_dca_flag(app_env, monkeypatch, tmp_path):
    """A .root companion appearing later flips dca_upload_flag even when the
    XML body comes from the cache."""
    from pathlib import Path

    from database_tables import PotatoTable

    _, paths = _stage_potato_dir(monkeypatch, tmp_path, [20], analysis="_ANALYSIS")
    test_out = tmp_path / "TestOutput"
    test_out.mkdir()
    monkeypatch.setattr(sdb, "POTATO_TEST_OUTPUT_DIR", str(test_out))
    with app_env.app.test_request_context():
        sdb.import_potato_data()
    with app_env.app.app_context():
        assert app_env.db.session.query(PotatoTable).one().dca_upload_flag is None

    stem = Path(paths[0]).stem
    (test_out / (stem[: stem.find("_ANALYSIS")] + ".root")).touch()
    with app_env.app.app_context():
        app_env.db.session.query(PotatoTable).delete()
        app_env.db.session.commit()
    monkeypatch.setattr(sdb.ET, "parse", lambda *a, **k: pytest.fail("parsed XML"))
    with app_env.app.test_request_context():
        second = sdb.import_potato_data()
    assert second["no_of_new_files"] == 1
    with app_env.app.app_context():
        assert app_env.db.session.query(PotatoTable).one().dca_upload_flag is True


def test_import_potato_data_cache_prunes_deleted_file(app_env, monkeypatch, tmp_path):
    """The rewritten cache keeps only the files the run scanned."""
    _, paths = _stage_potato_dir(monkeypatch, tmp_path, [30, 31])
    with app_env.app.test_request_context():
        sdb.import_potato_data()
    cache_file = tmp_path / "potato-parse-cache.json"
    assert set(json.loads(cache_file.read_text())["files"]) == {str(p) for p in paths}

    paths[1].unlink()
    with app_env.app.test_request_context():
        second = sdb.import_potato_data()
    assert second["no_of_existing_files"] == 1
    assert set(json.loads(cache_file.read_text())["files"]) == {str(paths[0])}


def test_import_potato_data_cache_rejects_bad_payloads(app_env, monkeypatch, tmp_path):
    """Corrupt, non-object, wrong-version and files-not-a-map payloads all
    read as empty and are rewritten in the current format."""
    _stage_potato_dir(monkeypatch, tmp_path, [40])
    cache_file = tmp_path / "potato-parse-cache.json"
    for payload in (
        "{not json}",
        "[]",
        '{"version": 0, "files": {}}',
        '{"version": 1, "files": []}',
    ):
        cache_file.write_text(payload)
        assert sdb._read_potato_parse_cache() == {}

    cache_file.write_text("{not json}")
    with app_env.app.test_request_context():
        summary = sdb.import_potato_data()
    assert summary["no_of_new_files"] == 1
    assert (
        json.loads(cache_file.read_text())["version"] == sdb.POTATO_PARSE_CACHE_VERSION
    )


def test_import_potato_data_force_parses_again(app_env, monkeypatch, tmp_path):
    """force=True ignores a populated cache and parses every file again."""
    _, paths = _stage_potato_dir(monkeypatch, tmp_path, [50])
    with app_env.app.test_request_context():
        sdb.import_potato_data()
    calls = []
    real_parse = sdb.ET.parse

    def counting_parse(*args, **kwargs):
        calls.append(args[0])
        return real_parse(*args, **kwargs)

    monkeypatch.setattr(sdb.ET, "parse", counting_parse)
    with app_env.app.test_request_context():
        sdb.import_potato_data()
    assert calls == []
    with app_env.app.test_request_context():
        sdb.import_potato_data(force=True)
    assert calls == [paths[0]]


def test_import_potato_data_cache_write_failure(app_env, monkeypatch, tmp_path):
    """An unwritable cache path only warns: the import still inserts its rows."""
    from database_tables import PotatoTable

    _stage_potato_dir(monkeypatch, tmp_path, [55])
    monkeypatch.setattr(
        sdb, "POTATO_PARSE_CACHE_PATH", tmp_path / "missing-dir" / "cache.json"
    )
    with app_env.app.test_request_context():
        summary = sdb.import_potato_data()
    assert summary["no_of_new_files"] == 1
    with app_env.app.app_context():
        assert app_env.db.session.query(PotatoTable).count() == 1
    assert not (tmp_path / "missing-dir").exists()


def test_import_potato_data_keeps_parse_cache_in_memory(app_env, monkeypatch, tmp_path):
    """After the first import the map stays in memory: deleting the cache
    file does not force a re-parse until the process restarts."""
    from database_tables import PotatoTable

    _stage_potato_dir(monkeypatch, tmp_path, [5])
    with app_env.app.test_request_context():
        sdb.import_potato_data()
    cache_file = tmp_path / "potato-parse-cache.json"
    cache_file.unlink()

    with app_env.app.app_context():
        app_env.db.session.query(PotatoTable).delete()
        app_env.db.session.commit()
    monkeypatch.setattr(sdb.ET, "parse", lambda *a, **k: pytest.fail("parsed XML"))
    with app_env.app.test_request_context():
        second = sdb.import_potato_data()
    assert second["no_of_new_files"] == 1
    with app_env.app.app_context():
        assert app_env.db.session.query(PotatoTable).one().run_type == "mod_final"
    assert not cache_file.exists()


def test_import_potato_data_reloads_parse_cache_after_restart(
    app_env, monkeypatch, tmp_path
):
    """A cold in-memory map reads the file again, so a restarted process
    reuses what the previous one wrote."""
    from database_tables import PotatoTable

    _stage_potato_dir(monkeypatch, tmp_path, [15])
    with app_env.app.test_request_context():
        sdb.import_potato_data()

    with app_env.app.app_context():
        app_env.db.session.query(PotatoTable).delete()
        app_env.db.session.commit()
    monkeypatch.setattr(sdb, "_POTATO_PARSE_CACHE", None)
    monkeypatch.setattr(sdb.ET, "parse", lambda *a, **k: pytest.fail("parsed XML"))
    with app_env.app.test_request_context():
        second = sdb.import_potato_data()
    assert second["no_of_new_files"] == 1
    with app_env.app.app_context():
        assert app_env.db.session.query(PotatoTable).one().run_type == "mod_final"


def test_propagate_parent_lineage_commit_failure_tail(app_env, monkeypatch):
    """propagate_parent_lineage rolls back and re-raises on commit failure
    (lines 448-450)."""
    app_env.db.session.remove()
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        s_top = factories.seed_sensor(app_env, p["mrc"].id, "S-PLX")
        s_bot = factories.seed_sensor(app_env, p["mrc"].id, "S-PLY")
        sg = make_sg(p, "2S_18_5_NIS-64444", s_top, s_bot)
        app_env.db.session.add(sg)
        app_env.db.session.commit()
        sg_id = sg.id
    monkeypatch.setattr(sdb.db.session, "commit", _boom)
    with app_env.app.test_request_context():
        with pytest.raises(RuntimeError):
            sdb.propagate_parent_lineage(
                SensorGluingTable, sg_id, date_time_str="2025-01-01 08:00"
            )
