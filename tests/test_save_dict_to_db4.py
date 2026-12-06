"""save_dict_to_db part 4: the deep-chain save_* families. The fixture
seed the full part graph (SENSE chain: SensorGluing -> HybridGluing ->
ModuleEncapsulation -> ...) so each saver's FKs all resolve."""

import datetime

import pytest

import utilities.save_dict_to_db as sdb
from database_tables import (
    FEHTable,
    GroundBalancerTable,
    HybridGluingTable,
    JigTable,
    MainBridgeTable,
    ModuleCarrierTable,
    ModuleEncapsulationGlueHeightTestTable,
    ModuleEncapsulationTable,
    NoiseTestGiphtTable,
    PullTestTable,
    SEHTable,
    SensorGluingTable,
    SensorHVTailPullTestTable,
    SkeletonTable,
    SkeletonTestTable,
    StumpBridgeTable,
    VTRxTable,
    WireBondingTable,
)
from tests import factories


def part(env, model, mrc_id, **kw):
    """Create and flush one part row for the chain fixture.

    Args:
        env: App env fixture exposing ``db.session``.
        model: SQLAlchemy model class to instantiate.
        mrc_id: ``material_receiver_common_id`` to link the part to.
        **kw: Extra column values; ``JigTable`` is special-cased to take
            only ``user_id`` and ``name``.

    Returns:
        The flushed row with its id populated.
    """
    row = model(material_receiver_common_id=mrc_id, **kw)
    if model is JigTable:
        row = model(
            material_receiver_common_id=mrc_id, user_id=kw["user_id"], name=kw["name"]
        )
    env.db.session.add(row)
    env.db.session.flush()
    return row


@pytest.fixture
def chain(app_env):
    """Full upstream graph: parts -> SensorGluing -> HybridGluing."""
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        sensor_top = factories.seed_sensor(app_env, p["mrc"].id, "S-TOP")
        sensor_bot = factories.seed_sensor(app_env, p["mrc"].id, "S-BOT")
        jig_nm = factories.seed_jig(app_env, p["mrc"].id, p["user"].id, "nmf_jig_a")
        jig_cc = factories.seed_jig(app_env, p["mrc"].id, p["user"].id, "cc_jig_a")
        jig_bt1 = factories.seed_jig(app_env, p["mrc"].id, p["user"].id, "bend1")
        jig_bt2 = factories.seed_jig(app_env, p["mrc"].id, p["user"].id, "bend2")
        jig_wb_top = factories.seed_jig(app_env, p["mrc"].id, p["user"].id, "wb_top")
        jig_wb_bot = factories.seed_jig(app_env, p["mrc"].id, p["user"].id, "wb_bot")
        glue_a = type("G", (), {})
        from database_tables import GlueTable, BondWireTable, WireBonderWedgeToolTable

        glue_a = GlueTable(
            glue_batch_id="partA",
            expiry_date=datetime.date(2026, 1, 1),
            material_receiver_common_id=p["mrc"].id,
        )
        glue_b = GlueTable(
            glue_batch_id="partB",
            expiry_date=datetime.date(2026, 1, 1),
            material_receiver_common_id=p["mrc"].id,
        )
        mb_l = MainBridgeTable(
            main_bridge_id="MBL1", material_receiver_common_id=p["mrc"].id
        )
        mb_r = MainBridgeTable(
            main_bridge_id="MBR1", material_receiver_common_id=p["mrc"].id
        )
        sb = StumpBridgeTable(
            stump_bridge_id="SB1", material_receiver_common_id=p["mrc"].id
        )
        mc = ModuleCarrierTable(
            module_carrier_id="MC1", material_receiver_common_id=p["mrc"].id
        )
        feh_l = FEHTable(feh_id="FEHL1", material_receiver_common_id=p["mrc"].id)
        feh_r = FEHTable(feh_id="FEHR1", material_receiver_common_id=p["mrc"].id)
        seh = SEHTable(seh_id="SEH1", material_receiver_common_id=p["mrc"].id)
        vtrx = VTRxTable(vtrx_id="VTRX1", material_receiver_common_id=p["mrc"].id)
        gb = GroundBalancerTable(
            ground_balancer_id="GB1", material_receiver_common_id=p["mrc"].id
        )
        bw = BondWireTable(
            spool_id="BW1",
            expiry_date=datetime.date(2026, 1, 1),
            material_receiver_common_id=p["mrc"].id,
        )
        wwt = WireBonderWedgeToolTable(
            wedge_tool_id="WT1", material_receiver_common_id=p["mrc"].id
        )
        app_env.db.session.add_all(
            [glue_a, glue_b, mb_l, mb_r, sb, mc, feh_l, feh_r, seh, vtrx, gb, bw, wwt]
        )
        app_env.db.session.flush()

        sensor_gluing = SensorGluingTable(
            module_id="2S_18_5_NIS-11111",
            module_spacing=1.5,
            cooling_point=5,
            glue_prepared_at=datetime.datetime(2025, 1, 1, 8, 0),
            top_sensor_id=sensor_top.id,
            bottom_sensor_id=sensor_bot.id,
            main_bridge_L_id=mb_l.id,
            main_bridge_R_id=mb_r.id,
            stump_bridge_seh_id=sb.id,
            glue_part_A_id=glue_a.id,
            glue_part_B_id=glue_b.id,
            jig_id=jig_nm.id,
            station_id=p["station"].id,
            module_carrier_id=mc.id,
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
            temp_humi_dew_id=p["thd"].id,
        )
        app_env.db.session.add(sensor_gluing)
        app_env.db.session.flush()

        skeleton = SkeletonTable(
            skeleton_id="SKEL_1",
            feh_L_id=feh_l.id,
            feh_R_id=feh_r.id,
            seh_id=seh.id,
            vtrx_id=vtrx.id,
            ground_balancer_id=gb.id,
            carrier_id=jig_cc.id,
            bending_tool_seh_id=jig_bt1.id,
            bending_tool_gb_id=jig_bt2.id,
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
            temp_humi_dew_id=p["thd"].id,
        )
        app_env.db.session.add(skeleton)
        app_env.db.session.flush()

        hybrid_gluing = HybridGluingTable(
            module_id="2S_18_5_NIS-11111",
            sensor_gluing_id=sensor_gluing.id,
            skeleton_id=skeleton.id,
            glue_part_A_id=glue_a.id,
            glue_part_B_id=glue_b.id,
            glue_prepared_at=datetime.datetime(2025, 1, 2, 8, 0),
            station_id=p["station"].id,
            jig_id=jig_nm.id,
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
            temp_humi_dew_id=p["thd"].id,
        )
        app_env.db.session.add(hybrid_gluing)
        app_env.db.session.commit()

        ids = {
            "user": p["user"].id,
            "dt": p["dt"].id,
            "thd": p["thd"].id,
            "station": p["station"].id,
            "sensor_top": sensor_top.id,
            "sensor_bot": sensor_bot.id,
            "jig_nm": jig_nm.id,
            "jig_wb_top": jig_wb_top.id,
            "jig_wb_bot": jig_wb_bot.id,
            "glue_a": glue_a.id,
            "glue_b": glue_b.id,
            "mb_l": mb_l.id,
            "mb_r": mb_r.id,
            "sb": sb.id,
            "mc": mc.id,
            "feh_l": feh_l.id,
            "feh_r": feh_r.id,
            "seh": seh.id,
            "vtrx": vtrx.id,
            "gb": gb.id,
            "bw": bw.id,
            "wwt": wwt.id,
            "sensor_gluing": sensor_gluing.id,
            "skeleton": skeleton.id,
            "hybrid_gluing": hybrid_gluing.id,
        }
        yield app_env, ids
        app_env.db.session.remove()


@pytest.fixture
def user_id(chain, monkeypatch):
    """Seeded user id, with get_current_user_id patched to return it."""
    app_env, ids = chain
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: ids["user"])
    return ids["user"]


def env_datetime():
    """Saver-contract working-datetime string 'YYYY-MM-DDTHH:MM'."""
    # Saver contract: string "YYYY-MM-DDTHH:MM" (propagate does .replace("T", " "))
    return "2025-03-03T04:05"


def test_save_sensor_gluing(chain, user_id):
    """saves a SensorGluing row, stripping '1.6mm' spacing to 1.6."""
    app_env, ids = chain
    with app_env.app.test_request_context():
        sdb.save_sensor_gluing(
            {
                "module_id": "2S_18_6_NIS-22222",
                "module_spacing": "1.6mm",
                "cooling_point": 6,
                "files": "sg.png",
                "comment": "c",
                "working_datetime": env_datetime(),
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
                "bottom_sensor_id": str(ids["sensor_bot"]),
                "top_sensor_id": str(ids["sensor_top"]),
                "main_bridge_L_id": str(ids["mb_l"]),
                "main_bridge_R_id": str(ids["mb_r"]),
                "stump_bridge_seh_id": str(ids["sb"]),
                "stump_bridge_gb_id": "0",
                "jig_id": str(ids["jig_nm"]),
                "module_carrier_id": str(ids["mc"]),
                "station_id": str(ids["station"]),
                "part_A_batch_no": str(ids["glue_a"]),
                "part_B_batch_no": str(ids["glue_b"]),
                "glue_prepared_at": datetime.datetime(2025, 3, 3, 3, 0),
            }
        )
    with app_env.app.app_context():
        row = (
            app_env.db.session.query(SensorGluingTable)
            .filter_by(module_id="2S_18_6_NIS-22222")
            .one()
        )
        assert row.module_spacing == 1.6


def test_save_skeleton_data(chain, user_id):
    """saves a Skeleton row with a new skeleton_id and all FK parts."""
    app_env, ids = chain
    with app_env.app.test_request_context():
        sdb.save_skeleton_data(
            {
                "skeleton_id": "SKEL_NEW",
                "comment": "c",
                "files": "sk.png",
                "working_datetime": env_datetime(),
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
                "feh_L_id": str(ids["feh_l"]),
                "feh_R_id": str(ids["feh_r"]),
                "seh_id": str(ids["seh"]),
                "vtrx_id": str(ids["vtrx"]),
                "ground_balancer_id": str(ids["gb"]),
                "carrier_id": str(ids["jig_nm"]),
                "bending_tool_seh_id": str(ids["jig_nm"]),
                "bending_tool_gb_id": str(ids["jig_nm"]),
            }
        )
    with app_env.app.app_context():
        row = (
            app_env.db.session.query(SkeletonTable)
            .filter_by(skeleton_id="SKEL_NEW")
            .one()
        )
        assert row is not None


def test_save_skeleton_test_data(chain, user_id):
    """saves exactly one SkeletonTest row for the seeded skeleton."""
    app_env, ids = chain
    with app_env.app.test_request_context():
        sdb.save_skeleton_test_data(
            {
                "skeleton_id": ids["skeleton"],
                "comment": "c",
                "working_datetime": env_datetime(),
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
                "station_id": str(ids["station"]),
                "gipht_version": "v1",
                "arduino_yml_file": "a.yml",
                "lv_yml_file": "lv.yml",
                "root_file": "r.root",
                "files": "f.png",
            }
        )
    with app_env.app.app_context():
        assert app_env.db.session.query(SkeletonTestTable).count() == 1


def test_save_hybrid_gluing_data(chain, user_id):
    """saves a HybridGluing row linked to seed gluing and skeleton."""
    app_env, ids = chain
    with app_env.app.test_request_context():
        sdb.save_hybrid_gluing_data(
            {
                "module_id": "2S_18_5_NIS-33333",
                "sensor_gluing_id": ids["sensor_gluing"],
                "skeleton_id": ids["skeleton"],
                "files": "hg.png",
                "comment": "c",
                "working_datetime": env_datetime(),
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
                "glue_part_A_id": str(ids["glue_a"]),
                "part_A_batch_no": str(ids["glue_a"]),
                "part_B_batch_no": str(ids["glue_b"]),
                "glue_prepared_at": datetime.datetime(2025, 3, 3, 2, 0),
                "station_id": str(ids["station"]),
                "jig_id": str(ids["jig_nm"]),
            }
        )
    with app_env.app.app_context():
        row = (
            app_env.db.session.query(HybridGluingTable)
            .filter_by(module_id="2S_18_5_NIS-33333")
            .one()
        )
        assert row.sensor_gluing_id == ids["sensor_gluing"]


def test_save_module_encapsulation_data(chain, user_id):
    """saves exactly one ModuleEncapsulation row for the seeded gluing."""
    app_env, ids = chain
    with app_env.app.test_request_context():
        sdb.save_module_encapsulation_data(
            {
                "hybrid_gluing_id": str(ids["hybrid_gluing"]),
                "glue_part_A_id": str(ids["glue_a"]),
                "glue_part_B_id": str(ids["glue_b"]),
                "glue_prepared_at": datetime.datetime(2025, 3, 3, 1, 0),
                "encapsulation_side": "Top",
                "jig_id": str(ids["jig_nm"]),
                "station_id": str(ids["station"]),
                "files": "me.png",
                "comment": "c",
                "working_datetime": env_datetime(),
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
            }
        )
    with app_env.app.app_context():
        assert app_env.db.session.query(ModuleEncapsulationTable).count() == 1


def test_save_glue_height_test_data(chain, user_id):
    """saves one glue-height test row for the seeded encapsulation."""
    app_env, ids = chain
    me = ModuleEncapsulationTable(
        hybrid_gluing_id=ids["hybrid_gluing"],
        glue_part_A_id=ids["glue_a"],
        glue_part_B_id=ids["glue_b"],
        glue_prepared_at=datetime.datetime(2025, 3, 3, 1, 0),
        encapsulation_side="Top",
        jig_id=ids["jig_nm"],
        station_id=ids["station"],
        user_id=ids["user"],
        date_time_id=ids["dt"],
        temp_humi_dew_id=ids["thd"],
    )
    with app_env.app.app_context():
        app_env.db.session.add(me)
        app_env.db.session.commit()
        me_id = me.id
    with app_env.app.test_request_context():
        sdb.save_module_encapsulation_glue_height_test_data(
            {
                "module_encapsulation_id": str(me_id),
                "test_side": "Top",
                "test_passed": True,
                "height_test": "0.1",
                "jig_id": str(ids["jig_nm"]),
                "files": "gh.png",
                "comment": "c",
                "working_datetime": env_datetime(),
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
            }
        )
    with app_env.app.app_context():
        rows = app_env.db.session.query(ModuleEncapsulationGlueHeightTestTable).all()
        assert len(rows) == 1
        assert rows[0].module_encapsulation_id == me_id


def test_save_pull_test_data(chain, user_id):
    """saves a PullTest row with the submitted quadrant preserved."""
    app_env, ids = chain
    with app_env.app.test_request_context():
        sdb.save_pull_test_data(
            {
                "hybrid_gluing_id": str(ids["hybrid_gluing"]),
                "station_id": str(ids["station"]),
                "jig_id": str(ids["jig_nm"]),
                "comment": "c",
                "quadrant": "Q1",
                "excel_file": "pt.xlsx",
                "files": "pt.png",
                "working_datetime": env_datetime(),
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
            }
        )
    with app_env.app.app_context():
        row = app_env.db.session.query(PullTestTable).one()
        assert row.quadrant == "Q1"


def test_save_sensor_hv_tail_pull_test_data(chain, user_id):
    """saves exactly one sensor HV-tail pull-test row for the seeded sensor."""
    app_env, ids = chain
    with app_env.app.test_request_context():
        sdb.save_sensor_hv_tail_pull_test_data(
            {
                "sensor_id": str(ids["sensor_top"]),
                "station_id": ids["station"],
                "jig_id": ids["jig_nm"],
                "comment": "c",
                "files": "hv.png",
                "excel_file": "hv.xlsx",
                "working_datetime": env_datetime(),
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
            }
        )
    with app_env.app.app_context():
        assert app_env.db.session.query(SensorHVTailPullTestTable).count() == 1


def test_save_wire_bonding_data(chain, user_id):
    """saves one WireBonding row with both jigs and the bond wire."""
    app_env, ids = chain
    with app_env.app.test_request_context():
        sdb.save_wire_bonding_data(
            {
                "hybrid_gluing_id": ids["hybrid_gluing"],
                "station_id": ids["station"],
                "comment": "c",
                "files": "wb.png",
                "top_jig_id": ids["jig_wb_top"],
                "bottom_jig_id": ids["jig_wb_bot"],
                "bond_wire_id": ids["bw"],
                "wire_bonder_wedge_tool_id": ids["wwt"],
                "working_datetime": env_datetime(),
                "temperature": 20.0,
                "dewpoint": 10.0,
                "humidity": 40.0,
            }
        )
    with app_env.app.app_context():
        assert app_env.db.session.query(WireBondingTable).count() == 1


def test_save_noise_Gipht_data(chain, user_id):
    """saves a NoiseTestGipht row with the submitted run_type preserved."""
    app_env, ids = chain
    with app_env.app.test_request_context():
        sdb.save_noise_Gipht_data(
            {
                "hybrid_gluing_id": ids["hybrid_gluing"],
                "station_id": ids["station"],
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
                "working_datetime": env_datetime(),
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
            }
        )
    with app_env.app.app_context():
        row = app_env.db.session.query(NoiseTestGiphtTable).one()
        assert row.run_type == "mod_final"


def test_save_burnin_test_start_and_stop(chain, user_id):
    """burn-in start then stop set the row to 'stop' with cycle_count 3."""
    app_env, ids = chain
    with app_env.app.test_request_context():
        sdb.save_burnin_test_start_data(
            {
                "run_start_date_time": env_datetime(),
                "station_id": ids["station"],
                "run": "run1",
                "run_status": "start",
                "iteration_plan": "1,2,3",
                "module1L_id": ids["hybrid_gluing"],
                "module2L_id": ids["hybrid_gluing"],
                "module3L_id": ids["hybrid_gluing"],
                "module4L_id": ids["hybrid_gluing"],
                "module5L_id": ids["hybrid_gluing"],
                "module1R_id": ids["hybrid_gluing"],
                "module2R_id": ids["hybrid_gluing"],
                "module3R_id": ids["hybrid_gluing"],
                "module4R_id": ids["hybrid_gluing"],
                "module5R_id": ids["hybrid_gluing"],
                "files": "bi.png",
                "comment": "c",
            }
        )
        from database_tables import BurninTestTable

        with app_env.app.app_context():
            bid = app_env.db.session.query(BurninTestTable).one().id
        sdb.save_burnin_test_stop_data(
            {
                "run_stop_date_time": env_datetime(),
                "primary_id": bid,
                "cycle_count": 3,
                "iteration_list": "1,2,3",
                "module_placement": "mp",
                "burnin_box_root_file": "bb.root",
                "power_supply_root_file": "ps.root",
                "tracker_root_file": "tr.root",
                "tracker_monitor_root_file": "tm.root",
                "run_status": "stop",
                "files": "bi2.png",
                "comment": "c2",
            }
        )
    with app_env.app.app_context():
        from database_tables import BurninTestTable

        row = app_env.db.session.get(BurninTestTable, bid)
        assert row.run_status == "stop"
        assert row.cycle_count == 3


def test_save_burnin_test_stop_unknown_id(chain, user_id):
    """raises ValueError for burn-in stop on an unknown primary_id."""
    app_env, ids = chain
    with app_env.app.test_request_context():
        with pytest.raises(ValueError):
            sdb.save_burnin_test_stop_data(
                {"run_stop_date_time": env_datetime(), "primary_id": 9999}
            )


def test_propagate_child_heritage_grandparent_loop(chain):
    """Attach a sensor: walk Sensor -> SensorGluing (parent) ->
    HybridGluing (grandparent) and stamp comments/history."""
    app_env, ids = chain
    with app_env.app.test_request_context():
        sdb.propagate_child_heritage(
            __import__("database_tables").SensorTable,
            ids["sensor_top"],
            action="Attach",
        )
    with app_env.app.app_context():
        from database_tables import HybridGluingTable, SensorGluingTable, SensorTable

        sensor = app_env.db.session.get(SensorTable, ids["sensor_top"])
        assert sensor.used is True
        sg = app_env.db.session.get(SensorGluingTable, ids["sensor_gluing"])
        # only the child's `used` flips; parents get comment stamps
        assert "Attach" in (sg.comment or "")
        assert "Attach" in (sensor.parent_history or "")
        hg = app_env.db.session.get(HybridGluingTable, ids["hybrid_gluing"])
        assert "Attach" in (hg.comment or "")
