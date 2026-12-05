"""/add_data POST happy paths per workflow family, against a seeded
full-chain DB. Families with recorded-broken GETs (Noise Test GIPHT key
mismatch) keep current behavior elsewhere.

Each POST asserts: 302 redirect, row inserted in the workflow model,
and `used` flags on consumed parents where the propagation applies.
"""

import datetime
import io
from unittest.mock import Mock

import pytest
from bs4 import BeautifulSoup

import app as app_module
from database_tables import (
    FEHTable,
    GlueTable,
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
    SensorHVTailEncapsulationTable,
    SensorTable,
    SkeletonTable,
    SkeletonTestTable,
    StationTable,
    StumpBridgeTable,
    VTRxTable,
)
from database_tables import (
    BondWireTable,
    BurninTestTable,
    ModuleFinalTable,
    NeedleMetrologyTable,
    SensorGluingTable,
    WireBondingTable,
)
from tests import factories

DT = "2025-05-05T06:07"
GLUE_DT = "2025-05-05T05:00"


def fh(name="f.txt", content=b"data"):
    """Build a Werkzeug file tuple for a multipart POST body.

    Args:
        name: Filename reported in the upload.
        content: Raw bytes for the in-memory file.

    Returns:
        A (BytesIO, name, mime) tuple for a WTForms FileField.
    """
    return (io.BytesIO(content), name, "text/plain")


def station(env, user_id, dt_id, name):
    """Insert and flush a StationTable row.

    Args:
        env: App/db fixture wrapper holding the session.
        user_id: Owner user id.
        dt_id: date_time_id stamped on the row.
        name: station_name value.

    Returns:
        The flushed StationTable instance.
    """
    st = StationTable(
        station_name=name,
        station_location="Lab",
        comment="",
        files="",
        is_active=True,
        valid=True,
        user_id=user_id,
        date_time_id=dt_id,
    )
    env.db.session.add(st)
    env.db.session.flush()
    return st


def jig(env, mrc_id, user_id, name):
    """Insert and flush a JigTable row.

    Args:
        env: App/db fixture wrapper holding the session.
        mrc_id: material_receiver_common_id to link.
        user_id: Owner user id.
        name: Jig name value.

    Returns:
        The flushed JigTable instance.
    """
    j = JigTable(name=name, material_receiver_common_id=mrc_id, user_id=user_id)
    env.db.session.add(j)
    env.db.session.flush()
    return j


def glue(env, mrc_id, batch_id):
    """Insert and flush a GlueTable row with a fixed 2026 expiry date.

    Args:
        env: App/db fixture wrapper holding the session.
        mrc_id: material_receiver_common_id to link.
        batch_id: glue_batch_id value.

    Returns:
        The flushed GlueTable instance.
    """
    g = GlueTable(
        glue_batch_id=batch_id,
        expiry_date=datetime.date(2026, 1, 1),
        material_receiver_common_id=mrc_id,
    )
    env.db.session.add(g)
    env.db.session.flush()
    return g


@pytest.fixture
def postworld(app_env):
    """Full chain with the exact station/jig/glue names the /add_data
    choice filters look for."""
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        sensor_top = factories.seed_sensor(app_env, p["mrc"].id, "S-TOP")
        sensor_bot = factories.seed_sensor(app_env, p["mrc"].id, "S-BOT")
        sensor_top.sensor_position = "Top"
        sensor_bot.sensor_position = "Bottom"
        # stations named to pass every filter_tuple_list keyword
        st_by_name = {}

        for name in [
            "probe_station_1",
            "glue_dispensor_1",
            "center_assembly_1",
            "mitutoyo_1",
            "system_test_1",
            "wire_bonder_1",
            "pull_test_1",
            "burnin_1",
        ]:
            st_by_name[name] = station(app_env, p["user"].id, p["dt"].id, name)

        jigs = {}

        for name in [
            "sgf_jig_1",
            "hgf_jig_1",
            "nmf_jig_1",
            "skcf_jig_1",
            "sehbt_jig_1",
            "gbbt_jig_1",
            "wbf_top_jig_1",
            "wbf_bot_jig_1",
            "enf_jig_1",
            "enht_jig_1",
        ]:
            jigs[name] = jig(app_env, p["mrc"].id, p["user"].id, name)

        glues = {}

        for batch in [
            "polytec_tc437_part_a",
            "polytec_tc437_part_b",
            "sylgard_186_part_a",
            "sylgard_186_part_b",
        ]:
            glues[batch] = glue(app_env, p["mrc"].id, batch)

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
        feh_l = FEHTable(feh_id="FEH18L_1", material_receiver_common_id=p["mrc"].id)
        feh_r = FEHTable(feh_id="FEH18R_1", material_receiver_common_id=p["mrc"].id)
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
        from database_tables import WireBonderWedgeToolTable

        wwt = WireBonderWedgeToolTable(
            wedge_tool_id="WT1", material_receiver_common_id=p["mrc"].id
        )
        app_env.db.session.add_all(
            [mb_l, mb_r, sb, mc, feh_l, feh_r, seh, vtrx, gb, bw, wwt]
        )
        app_env.db.session.flush()

        # encapsulated sensors are eligible for sensor gluing
        enc_top = SensorHVTailEncapsulationTable(
            glue_prepared_at=datetime.datetime(2025, 1, 1, 8, 0),
            date_time_id=p["dt"].id,
            user_id=p["user"].id,
            temp_humi_dew_id=p["thd"].id,
            sensor_id=sensor_top.id,
            jig_id=jigs["sgf_jig_1"].id,
            glue_part_A_id=glues["polytec_tc437_part_a"].id,
            glue_part_B_id=glues["polytec_tc437_part_b"].id,
            station_id=st_by_name["glue_dispensor_1"].id,
        )
        enc_bot = SensorHVTailEncapsulationTable(
            glue_prepared_at=datetime.datetime(2025, 1, 1, 8, 0),
            date_time_id=p["dt"].id,
            user_id=p["user"].id,
            temp_humi_dew_id=p["thd"].id,
            sensor_id=sensor_bot.id,
            jig_id=jigs["sgf_jig_1"].id,
            glue_part_A_id=glues["sylgard_186_part_a"].id,
            glue_part_B_id=glues["sylgard_186_part_b"].id,
            station_id=st_by_name["glue_dispensor_1"].id,
        )
        app_env.db.session.add_all([enc_top, enc_bot])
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
            glue_part_A_id=glues["polytec_tc437_part_a"].id,
            glue_part_B_id=glues["polytec_tc437_part_b"].id,
            jig_id=jigs["sgf_jig_1"].id,
            station_id=st_by_name["center_assembly_1"].id,
            module_carrier_id=mc.id,
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
            temp_humi_dew_id=p["thd"].id,
        )
        skeleton = SkeletonTable(
            skeleton_id="SKEL_FREE_1",
            feh_L_id=feh_l.id,
            feh_R_id=feh_r.id,
            seh_id=seh.id,
            vtrx_id=vtrx.id,
            ground_balancer_id=gb.id,
            carrier_id=jigs["skcf_jig_1"].id,
            bending_tool_seh_id=jigs["sehbt_jig_1"].id,
            bending_tool_gb_id=jigs["gbbt_jig_1"].id,
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
            temp_humi_dew_id=p["thd"].id,
        )
        app_env.db.session.add_all([sensor_gluing, skeleton])
        app_env.db.session.flush()
        # a second pair, unconsumed by any workflow: eligible for
        # Hybrid Gluing / Skeleton Test / Module Final POSTs
        sensor_gluing2 = SensorGluingTable(
            module_id="2S_18_6_NIS-22222",
            module_spacing=1.5,
            cooling_point=6,
            glue_prepared_at=datetime.datetime(2025, 1, 1, 8, 0),
            top_sensor_id=sensor_top.id,
            bottom_sensor_id=sensor_bot.id,
            main_bridge_L_id=mb_l.id,
            main_bridge_R_id=mb_r.id,
            stump_bridge_seh_id=sb.id,
            stump_bridge_gb_id=sb.id,
            glue_part_A_id=glues["polytec_tc437_part_a"].id,
            glue_part_B_id=glues["polytec_tc437_part_b"].id,
            jig_id=jigs["sgf_jig_1"].id,
            station_id=st_by_name["center_assembly_1"].id,
            module_carrier_id=mc.id,
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
            temp_humi_dew_id=p["thd"].id,
        )
        skeleton2 = SkeletonTable(
            skeleton_id="SKEL_FREE_2",
            feh_L_id=feh_l.id,
            feh_R_id=feh_r.id,
            seh_id=seh.id,
            vtrx_id=vtrx.id,
            ground_balancer_id=gb.id,
            carrier_id=jigs["skcf_jig_1"].id,
            bending_tool_seh_id=jigs["sehbt_jig_1"].id,
            bending_tool_gb_id=jigs["gbbt_jig_1"].id,
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
            temp_humi_dew_id=p["thd"].id,
        )
        hybrid_gluing = HybridGluingTable(
            module_id="2S_18_5_NIS-11111",
            sensor_gluing_id=sensor_gluing.id,
            skeleton_id=skeleton.id,
            glue_part_A_id=glues["polytec_tc437_part_a"].id,
            glue_part_B_id=glues["polytec_tc437_part_b"].id,
            glue_prepared_at=datetime.datetime(2025, 1, 2, 8, 0),
            station_id=st_by_name["center_assembly_1"].id,
            jig_id=jigs["hgf_jig_1"].id,
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
            temp_humi_dew_id=p["thd"].id,
        )
        app_env.db.session.add_all([sensor_gluing2, skeleton2, hybrid_gluing])
        app_env.db.session.commit()

        yield app_env, {
            "user": p["user"].id,
            "dt": p["dt"].id,
            "thd": p["thd"].id,
            "mrc": p["mrc"].id,
            "station": st_by_name,
            "jig": jigs,
            "glue": glues,
            "sensor_top": sensor_top.id,
            "sensor_bot": sensor_bot.id,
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
            "sensor_gluing2": sensor_gluing2.id,
            "skeleton": skeleton.id,
            "skeleton2": skeleton2.id,
            "hybrid_gluing": hybrid_gluing.id,
        }
        app_env.db.session.remove()


def post(client, workflow_name, data):
    """POST a multipart form to /add_data for one workflow.

    Args:
        client: Authenticated test client.
        workflow_name: Value of the workflow_name query parameter.
        data: Form fields and file tuples.

    Returns:
        The response with redirects disabled.
    """
    return client.post(
        f"/add_data?workflow_name={workflow_name}",
        data=data,
        content_type="multipart/form-data",
        follow_redirects=False,
    )


def test_post_sensor_gluing(postworld, auth_client):
    """POST Sensor Gluing: 302, row saved, top sensor flips to used."""
    env, ids = postworld
    data = {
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
        "jig_id": str(ids["jig"]["sgf_jig_1"].id),
        "module_carrier_id": str(ids["mc"]),
        "station_id": str(ids["station"]["center_assembly_1"].id),
        "part_A_batch_no": str(ids["glue"]["polytec_tc437_part_a"].id),
        "part_B_batch_no": str(ids["glue"]["polytec_tc437_part_b"].id),
        "glue_prepared_at": GLUE_DT,
        "multi_file": [fh("sg.png")],
        "submit": "Save",
    }
    resp = post(auth_client, "Sensor Gluing", data)
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        row = (
            env.db.session.query(SensorGluingTable)
            .filter_by(module_id="2S_18_5_NIS-13333")
            .one()
        )
        assert row.cooling_point == 5
        # consumed sensors / bridges flip used via propagate_parent_lineage
        assert env.db.session.get(SensorTable, ids["sensor_top"]).used is True


def test_post_skeleton_preparation(postworld, auth_client):
    """POST Skeleton Preparation: 302, three skeleton rows inserted."""
    env, ids = postworld
    data = {
        "skeleton_id": "XP_GNDBN_XXX_FEHRXXX_FEHLXXX (where XXX is last 3 digit)",
        "temp": "20",
        "humidity": "40",
        "working_datetime": DT,
        "ground_balancer_id": str(ids["gb"]),
        "feh_R_id": str(ids["feh_r"]),
        "feh_L_id": str(ids["feh_l"]),
        "seh_id": str(ids["seh"]),
        "vtrx_id": str(ids["vtrx"]),
        "carrier_id": str(ids["jig"]["skcf_jig_1"].id),
        "bending_tool_seh_id": str(ids["jig"]["sehbt_jig_1"].id),
        "bending_tool_gb_id": str(ids["jig"]["gbbt_jig_1"].id),
        "files": [fh("sk.png")],
        "comment": "c",
        "submit": "Save",
    }
    resp = post(auth_client, "Skeleton Preparation", data)
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        assert env.db.session.query(SkeletonTable).count() == 3


def test_post_skeleton_test(postworld, auth_client):
    """POST Skeleton Test with yml/root uploads: 302, one row inserted."""
    env, ids = postworld
    import yaml

    payload = [
        {
            "Timestamp": "2025-06-01 12:34:56",
            "humidity": "50.0",
            "temperature": "21.0",
            "dewpoint": "10.0",
        }
    ]
    data = {
        "skeleton_id": str(ids["skeleton2"]),
        "station_id": str(ids["station"]["system_test_1"].id),
        "gipht_version": "1.0",
        "arduino_yml_file": fh("arduino.yml", yaml.safe_dump(payload).encode()),
        "lv_yml_file": fh("lv.yml"),
        "root_file": fh("res.root"),
        "files": [fh("s.png")],
        "comment": "c",
        "submit": "Save",
    }
    resp = post(auth_client, "Skeleton Test", data)
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        assert env.db.session.query(SkeletonTestTable).count() == 1


def test_post_hybrid_gluing(postworld, auth_client):
    """POST Hybrid Gluing: 302, exactly one row for the new module id."""
    env, ids = postworld
    data = {
        "temp": "20",
        "humidity": "40",
        "working_datetime": DT,
        "module_id": str(ids["sensor_gluing2"]),
        "skeleton_id": str(ids["skeleton2"]),
        "part_A_batch_no": str(ids["glue"]["polytec_tc437_part_a"].id),
        "part_B_batch_no": str(ids["glue"]["polytec_tc437_part_b"].id),
        "glue_prepared_at": GLUE_DT,
        "station_id": str(ids["station"]["center_assembly_1"].id),
        "jig_id": str(ids["jig"]["hgf_jig_1"].id),
        "files": [fh("hg.png")],
        "comment": "c",
        "submit": "Save",
    }
    resp = post(auth_client, "Hybrid Gluing", data)
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        row = (
            env.db.session.query(HybridGluingTable)
            .filter_by(module_id="2S_18_6_NIS-22222")
            .all()
        )
        assert len(row) == 1  # the new POST row; fixture used 11111


def test_post_needle_metrology(postworld, auth_client, monkeypatch):
    """POST Needle Metrology with csv uploads: 302, one row inserted."""
    import utilities.create_dict_using_forms as cdf

    monkeypatch.setattr(
        cdf,
        "calculate_and_plot_metrology",
        lambda *args, **kwargs: {
            "delta_x": 0.1,
            "delta_y": 0.2,
            "rotation": 0.3,
            "image_path": "/tmp/x_metrology.png",
        },
    )
    env, ids = postworld
    data = {
        "temp": "20",
        "humidity": "40",
        "working_datetime": DT,
        "module_id": str(ids["sensor_gluing"]),
        "station_id": str(ids["station"]["mitutoyo_1"].id),
        "jig_id": str(ids["jig"]["nmf_jig_1"].id),
        "top_csv_file": fh("top.csv"),
        "bottom_csv_file": fh("bot.csv"),
        "files": [fh("nm.png")],
        "comment": "c",
        "submit": "Save",
    }
    resp = post(auth_client, "Needle Metrology", data)
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        assert env.db.session.query(NeedleMetrologyTable).count() == 1


def test_post_wire_bonding(postworld, auth_client):
    """POST Wire Bonding: 302, one row inserted for the hybrid chain."""
    env, ids = postworld
    data = {
        "working_datetime": DT,
        "temperature": "20",
        "humidity": "40",
        "dewpoint": "10",
        "hybrid_gluing_id": str(ids["hybrid_gluing"]),
        "station_id": str(ids["station"]["wire_bonder_1"].id),
        "top_jig_id": str(ids["jig"]["wbf_top_jig_1"].id),
        "bottom_jig_id": str(ids["jig"]["wbf_bot_jig_1"].id),
        "bond_wire_id": str(ids["bw"]),
        "wire_bonder_wedge_tool_id": str(ids["wwt"]),
        "files": [fh("wb.png")],
        "comment": "c",
        "submit": "Save",
    }
    resp = post(auth_client, "Wire Bonding", data)
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        assert env.db.session.query(WireBondingTable).count() == 1


def test_post_module_encapsulation(postworld, auth_client):
    """Bottom encapsulation after wire bonding: 302, one row inserted."""
    env, ids = postworld
    # Wire bonding first so hybrid appears in selected_module_keys
    data_wb = {
        "working_datetime": DT,
        "temperature": "20",
        "humidity": "40",
        "dewpoint": "10",
        "hybrid_gluing_id": str(ids["hybrid_gluing"]),
        "station_id": str(ids["station"]["wire_bonder_1"].id),
        "top_jig_id": str(ids["jig"]["wbf_top_jig_1"].id),
        "bottom_jig_id": str(ids["jig"]["wbf_bot_jig_1"].id),
        "bond_wire_id": str(ids["bw"]),
        "wire_bonder_wedge_tool_id": str(ids["wwt"]),
        "submit": "Save",
    }
    assert post(auth_client, "Wire Bonding", data_wb).status_code == 302
    data = {
        "temp": "20",
        "humidity": "40",
        "dew_point": "10",
        "working_datetime": DT,
        "hybrid_gluing_id": str(ids["hybrid_gluing"]),
        "glue_part_A_id": str(ids["glue"]["sylgard_186_part_a"].id),
        "glue_part_B_id": str(ids["glue"]["sylgard_186_part_b"].id),
        "glue_prepared_at": GLUE_DT,
        "jig_id": str(ids["jig"]["enf_jig_1"].id),
        "station_id": str(ids["station"]["glue_dispensor_1"].id),
        "encapsulation_side": "Bottom",
        "files": [fh("me.png")],
        "comment": "c",
        "submit": "Save",
    }
    resp = post(auth_client, "Module Encapsulation", data)
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        assert env.db.session.query(ModuleEncapsulationTable).count() == 1


def test_post_module_encapsulation_glue_height_test(
    postworld, auth_client, monkeypatch
):
    """Glue height test on a finished encapsulation: row links to it."""
    env, ids = postworld
    from database_tables import WireBonderWedgeToolTable  # noqa: F401

    # reach a completed encapsulation: wire bonding + encapsulation (Bottom)
    data_wb = {
        "working_datetime": DT,
        "temperature": "20",
        "humidity": "40",
        "dewpoint": "10",
        "hybrid_gluing_id": str(ids["hybrid_gluing"]),
        "station_id": str(ids["station"]["wire_bonder_1"].id),
        "top_jig_id": str(ids["jig"]["wbf_top_jig_1"].id),
        "bottom_jig_id": str(ids["jig"]["wbf_bot_jig_1"].id),
        "bond_wire_id": str(ids["bw"]),
        "wire_bonder_wedge_tool_id": str(ids["wwt"]),
        "submit": "Save",
    }
    assert post(auth_client, "Wire Bonding", data_wb).status_code == 302
    data_me = {
        "temp": "20",
        "humidity": "40",
        "dew_point": "10",
        "working_datetime": DT,
        "hybrid_gluing_id": str(ids["hybrid_gluing"]),
        "glue_part_A_id": str(ids["glue"]["sylgard_186_part_a"].id),
        "glue_part_B_id": str(ids["glue"]["sylgard_186_part_b"].id),
        "glue_prepared_at": GLUE_DT,
        "jig_id": str(ids["jig"]["enf_jig_1"].id),
        "station_id": str(ids["station"]["glue_dispensor_1"].id),
        "encapsulation_side": "Bottom",
        "files": [fh("me.png")],
        "comment": "c",
        "submit": "Save",
    }
    assert post(auth_client, "Module Encapsulation", data_me).status_code == 302
    with env.app.app_context():
        me_id = (
            env.db.session.query(ModuleEncapsulationTable)
            .filter_by(encapsulation_side="Bottom")
            .one()
            .id
        )
    monkeypatch.setattr(
        app_module,
        "upload_module_encapsulation_glue_height_test",
        lambda entry_id, module_id, height_test: None,
    )
    data = {
        "temp": "20",
        "humidity": "40",
        "dew_point": "10",
        "working_datetime": DT,
        "module_encapsulation_id": str(me_id),
        "test_side": "Bottom",
        "test_passed": "1",
        "height_test": "Below 1000µm",
        "jig_id": str(ids["jig"]["enht_jig_1"].id),
        "files": [fh("gh.png")],
        "comment": "c",
        "submit": "Save",
    }
    resp = post(auth_client, "Module Encapsulation Glue Height Test", data)
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        row = env.db.session.query(ModuleEncapsulationGlueHeightTestTable).one()
        assert row.module_encapsulation_id == me_id


def test_post_pull_test(postworld, auth_client):
    """POST Pull Test: 302, one row with the posted quadrant saved."""
    env, ids = postworld
    data = {
        "temp": "20",
        "humidity": "40",
        "dew_point": "10",
        "working_datetime": DT,
        "hybrid_gluing_id": str(ids["hybrid_gluing"]),
        "station_id": str(ids["station"]["pull_test_1"].id),
        "jig_id": str(ids["jig"]["wbf_top_jig_1"].id),
        "quadrant": "Top Left",
        "excel_file": fh("pt.xlsx"),
        "files": [fh("pt.png")],
        "comment": "c",
        "submit": "Save",
    }
    resp = post(auth_client, "Pull Test", data)
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        row = env.db.session.query(PullTestTable).one()
        assert row.quadrant == "Top Left"


def test_post_module_final(postworld, auth_client):
    """POST Module Final: 302, row echoes the sensor-gluing module name."""
    env, ids = postworld
    data = {
        "working_datetime": DT,
        "sensor_gluing_id": str(ids["sensor_gluing"]),
        "status": "Good",
        "files": [fh("mf.png")],
        "comment": "c",
        "submit": "Save",
    }
    resp = post(auth_client, "Module Final", data)
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        row = env.db.session.query(ModuleFinalTable).one()
        assert row.module_name == "2S_18_5_NIS-11111"


def test_post_module_additional_comment(postworld, auth_client):
    """POST Module Additional Comment: 302, one comment row inserted."""
    env, ids = postworld
    from database_tables import ModuleAdditionalCommentTable

    data = {
        "sensor_gluing_id": str(ids["sensor_gluing"]),
        "comment": "extra note",
        "files": [fh("mac.png")],
        "submit": "Save",
    }
    resp = post(auth_client, "Module Additional Comment", data)
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        assert env.db.session.query(ModuleAdditionalCommentTable).count() == 1


def test_post_noise_test_gipht(postworld, auth_client, monkeypatch):
    """POST Noise Test Gipht: 302, row saved with mod_final run type."""
    env, ids = postworld
    thread = Mock()
    monkeypatch.setattr(app_module, "Thread", thread)
    import yaml

    payload = [
        {
            "Timestamp": "2025-06-01 12:34:56",
            "humidity": "50.0",
            "temperature": "21.0",
            "dewpoint": "10.0",
        }
    ]
    yml_bytes = yaml.safe_dump(payload).encode()
    data = {
        "temp": "20",
        "humidity": "40",
        "dew_point": "10",
        "working_datetime": DT,
        "hybrid_gluing_id": str(ids["hybrid_gluing"]),
        "station_id": str(ids["station"]["system_test_1"].id),
        "gipht_version": "1.0",
        "test_path": "station_path",
        "run_type": "mod_final",
        "test_type": "physics2s",
        "comment": "c",
        "files": [fh("ng.png")],
        "root_file": fh("ng.root"),
        "arduino_yml_file": fh("arduino.yml", yml_bytes),
        "hv_yml_file": fh("hv.yml"),
        "lv_yml_file": fh("lv.yml"),
        "iv_yml_file": fh("iv.yml"),
        "submit": "Save",
    }
    resp = post(auth_client, "Noise Test Gipht", data)
    assert resp.status_code == 302, resp.data[:500]
    thread.assert_called_once_with(
        target=app_module.import_potato_data,
        daemon=True,
    )
    thread.return_value.start.assert_called_once_with()
    with env.app.app_context():
        row = env.db.session.query(NoiseTestGiphtTable).one()
        assert row.run_type == "mod_final"


def _burnin_post_data(ids):
    """Build fresh multipart data with one occupied Burnin slot."""
    return {
        "run_start_date_time": DT,
        "station_id": str(ids["station"]["burnin_1"].id),
        "run": "1",
        "iteration_plan": "1,2,3",
        "module1L_id": str(ids["hybrid_gluing"]),
        "module2L_id": "",
        "module3L_id": "",
        "module4L_id": "",
        "module5L_id": "",
        "module1R_id": "",
        "module2R_id": "",
        "module3R_id": "",
        "module4R_id": "",
        "module5R_id": "",
        "files": [fh("bi.png")],
        "comment": "c",
        "submit": "Save",
    }


def test_post_burnin_test(postworld, auth_client):
    """POST Burnin Test: 302, one row with run 1 and status Started."""
    env, ids = postworld
    data = _burnin_post_data(ids)
    resp = post(auth_client, "Burnin Test", data)
    assert resp.status_code == 302, resp.data[:500]
    with env.app.app_context():
        row = env.db.session.query(BurninTestTable).one()
        assert row.run == 1
        assert row.run_status == "Started"
        assert row.module1L_id == ids["hybrid_gluing"]


@pytest.mark.parametrize("second_slot", ["5L", "5R"])
def test_post_burnin_test_rejects_duplicate_module(
    postworld, auth_client, tmp_path, second_slot
):
    """Reject a duplicate without clearing either slot or saving the run."""
    env, ids = postworld
    data = _burnin_post_data(ids)
    second_field = f"module{second_slot}_id"
    data[second_field] = data["module1L_id"]
    resp = post(auth_client, "Burnin Test", data)
    assert resp.status_code == 200, resp.data[:500]

    html = BeautifulSoup(resp.data, "html.parser")
    alert = html.select_one(".alert-danger")
    assert alert is not None
    assert alert.get_text(strip=True) == (
        f"The same module is selected in slots 1L and {second_slot}. "
        "Choose a different module or clear one slot."
    )
    for field in ("module1L_id", second_field):
        selected = html.select_one(f"select#{field} option[selected]")
        assert selected is not None
        assert selected["value"] == data[field]

    with env.app.app_context():
        assert env.db.session.query(BurninTestTable).count() == 0
    assert not (tmp_path / "DATABASE/UPLOADS/burnin_test_resources").exists()
