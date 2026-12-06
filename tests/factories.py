"""Shared factories: seed helpers used across route tests."""

from datetime import datetime

from werkzeug.security import generate_password_hash

from database_tables import (
    DateTimeTable,
    JigTable,
    MaterialReceivingCommonTable,
    SensorTable,
    StationTable,
    TempHumiDewTable,
    UserTable,
)


def seed_user(env, username="worker", is_active=True):
    """Seed one user row and return it.

    Args:
        env: app_env fixture module with an active db session.
        username: unique username for the row.
        is_active: whether the user can log in.

    Returns:
        The persisted UserTable instance.
    """
    u = UserTable(
        username=username,
        password=generate_password_hash("pw"),
        name=username.title(),
        is_active=is_active,
    )
    env.db.session.add(u)
    env.db.session.flush()
    return u


def seed_parents(env):
    """Common FK parents: user, datetime, temp-humi-dew, station."""
    u = seed_user(env)
    dt = DateTimeTable(working_datetime=datetime.now())
    thd = TempHumiDewTable(temperature=20.0, dew_point=10.0, humidity=50.0)
    env.db.session.add_all([dt, thd])
    env.db.session.flush()
    st = StationTable(
        station_name="probe_station_1",
        station_location="Lab",
        comment="",
        files="",
        is_active=True,
        valid=True,
        user_id=u.id,
        date_time_id=dt.id,
    )
    env.db.session.add(st)
    env.db.session.flush()
    mrc = MaterialReceivingCommonTable(
        received_from="CERN",
        material_name="stuff",
        user_id=u.id,
        date_time_id=dt.id,
        temp_humi_dew_id=thd.id,
        station_id=st.id,
    )
    env.db.session.add(mrc)
    env.db.session.flush()
    return {"user": u, "dt": dt, "thd": thd, "station": st, "mrc": mrc}


def seed_sensor(env, mrc_id, sensor_id="S-0001", used=False, valid=True):
    """Seed one sensor part row and return it.

    Args:
        env: app_env fixture module with an active db session.
        mrc_id: material-receiving parent row id.
        sensor_id: business sensor identifier string.
        used: whether the sensor is already consumed downstream.
        valid: whether the row counts as live data.

    Returns:
        The persisted SensorTable instance.
    """
    s = SensorTable(
        sensor_id=sensor_id,
        used=used,
        valid=valid,
        material_receiver_common_id=mrc_id,
    )
    env.db.session.add(s)
    env.db.session.flush()
    return s


def seed_jig(env, mrc_id, user_id, name="nmf_jig_1"):
    """Seed one jig row and return it.

    Args:
        env: app_env fixture module with an active db session.
        mrc_id: material-receiving parent row id.
        user_id: creating user row id.
        name: jig business name.

    Returns:
        The persisted JigTable instance.
    """
    j = JigTable(
        name=name,
        material_receiver_common_id=mrc_id,
        user_id=user_id,
        valid=True,
    )
    env.db.session.add(j)
    env.db.session.flush()
    return j


def seed_full_chain(env):
    """The complete part/workflow graph from test_add_data_post.postworld,
    minus the fixture wrapper: parents, stations, jigs, glues, parts,
    encapsulated sensors, SensorGluing + Skeleton + HybridGluing chains.
    Must run inside app_context; returns the same ids dict as postworld."""
    import datetime as _dt

    from database_tables import (
        BondWireTable,
        FEHTable,
        GlueTable,
        GroundBalancerTable,
        HybridGluingTable,
        MainBridgeTable,
        ModuleCarrierTable,
        SEHTable,
        SensorGluingTable,
        SensorHVTailEncapsulationTable,
        SkeletonTable,
        StumpBridgeTable,
        VTRxTable,
        WireBonderWedgeToolTable,
    )

    p = seed_parents(env)
    sensor_top = seed_sensor(env, p["mrc"].id, "S-TOP")
    sensor_bot = seed_sensor(env, p["mrc"].id, "S-BOT")
    sensor_top.sensor_position = "Top"
    sensor_bot.sensor_position = "Bottom"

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
        st = StationTable(
            station_name=name,
            station_location="Lab",
            comment="",
            files="",
            is_active=True,
            valid=True,
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
        )
        env.db.session.add(st)
        env.db.session.flush()
        st_by_name[name] = st.id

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
        j = JigTable(
            name=name,
            material_receiver_common_id=p["mrc"].id,
            user_id=p["user"].id,
            valid=True,
        )
        env.db.session.add(j)
        env.db.session.flush()
        jigs[name] = j.id

    glues = {}
    for batch in [
        "polytec_tc437_part_a",
        "polytec_tc437_part_b",
        "sylgard_186_part_a",
        "sylgard_186_part_b",
    ]:
        g = GlueTable(
            glue_batch_id=batch,
            expiry_date=_dt.date(2026, 1, 1),
            material_receiver_common_id=p["mrc"].id,
        )
        env.db.session.add(g)
        env.db.session.flush()
        glues[batch] = g.id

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
        expiry_date=_dt.date(2026, 1, 1),
        material_receiver_common_id=p["mrc"].id,
    )
    wwt = WireBonderWedgeToolTable(
        wedge_tool_id="WT1", material_receiver_common_id=p["mrc"].id
    )
    env.db.session.add_all([mb_l, mb_r, sb, mc, feh_l, feh_r, seh, vtrx, gb, bw, wwt])
    env.db.session.flush()

    enc_top = SensorHVTailEncapsulationTable(
        glue_prepared_at=_dt.datetime(2025, 1, 1, 8, 0),
        date_time_id=p["dt"].id,
        user_id=p["user"].id,
        temp_humi_dew_id=p["thd"].id,
        sensor_id=sensor_top.id,
        jig_id=jigs["sgf_jig_1"],
        glue_part_A_id=glues["polytec_tc437_part_a"],
        glue_part_B_id=glues["polytec_tc437_part_b"],
        station_id=st_by_name["glue_dispensor_1"],
    )
    enc_bot = SensorHVTailEncapsulationTable(
        glue_prepared_at=_dt.datetime(2025, 1, 1, 8, 0),
        date_time_id=p["dt"].id,
        user_id=p["user"].id,
        temp_humi_dew_id=p["thd"].id,
        sensor_id=sensor_bot.id,
        jig_id=jigs["sgf_jig_1"],
        glue_part_A_id=glues["sylgard_186_part_a"],
        glue_part_B_id=glues["sylgard_186_part_b"],
        station_id=st_by_name["glue_dispensor_1"],
    )
    env.db.session.add_all([enc_top, enc_bot])
    env.db.session.flush()

    sensor_gluing = SensorGluingTable(
        module_id="2S_18_5_NIS-11111",
        module_spacing=1.5,
        cooling_point=5,
        glue_prepared_at=_dt.datetime(2025, 1, 1, 8, 0),
        top_sensor_id=sensor_top.id,
        bottom_sensor_id=sensor_bot.id,
        main_bridge_L_id=mb_l.id,
        main_bridge_R_id=mb_r.id,
        stump_bridge_seh_id=sb.id,
        glue_part_A_id=glues["polytec_tc437_part_a"],
        glue_part_B_id=glues["polytec_tc437_part_b"],
        jig_id=jigs["sgf_jig_1"],
        station_id=st_by_name["center_assembly_1"],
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
        carrier_id=jigs["skcf_jig_1"],
        bending_tool_seh_id=jigs["sehbt_jig_1"],
        bending_tool_gb_id=jigs["gbbt_jig_1"],
        user_id=p["user"].id,
        date_time_id=p["dt"].id,
        temp_humi_dew_id=p["thd"].id,
    )
    env.db.session.add_all([sensor_gluing, skeleton])
    env.db.session.flush()

    sensor_gluing2 = SensorGluingTable(
        module_id="2S_18_6_NIS-22222",
        module_spacing=1.5,
        cooling_point=6,
        glue_prepared_at=_dt.datetime(2025, 1, 1, 8, 0),
        top_sensor_id=sensor_top.id,
        bottom_sensor_id=sensor_bot.id,
        main_bridge_L_id=mb_l.id,
        main_bridge_R_id=mb_r.id,
        stump_bridge_seh_id=sb.id,
        stump_bridge_gb_id=sb.id,
        glue_part_A_id=glues["polytec_tc437_part_a"],
        glue_part_B_id=glues["polytec_tc437_part_b"],
        jig_id=jigs["sgf_jig_1"],
        station_id=st_by_name["center_assembly_1"],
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
        carrier_id=jigs["skcf_jig_1"],
        bending_tool_seh_id=jigs["sehbt_jig_1"],
        bending_tool_gb_id=jigs["gbbt_jig_1"],
        user_id=p["user"].id,
        date_time_id=p["dt"].id,
        temp_humi_dew_id=p["thd"].id,
    )
    hybrid_gluing = HybridGluingTable(
        module_id="2S_18_5_NIS-11111",
        sensor_gluing_id=sensor_gluing.id,
        skeleton_id=skeleton.id,
        glue_part_A_id=glues["polytec_tc437_part_a"],
        glue_part_B_id=glues["polytec_tc437_part_b"],
        glue_prepared_at=_dt.datetime(2025, 1, 2, 8, 0),
        station_id=st_by_name["center_assembly_1"],
        jig_id=jigs["hgf_jig_1"],
        user_id=p["user"].id,
        date_time_id=p["dt"].id,
        temp_humi_dew_id=p["thd"].id,
    )
    env.db.session.add_all([sensor_gluing2, skeleton2, hybrid_gluing])
    env.db.session.commit()
    return {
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
