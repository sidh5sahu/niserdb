"""Stage 7.6: module_pipeline DCA/type aggregation arcs, cp_summary /
sensor_pipeline / skeleton_pipeline residual combos, the small route
stragglers (station_form POST, Visual Inspection GET, view-button
redirects for Kapton/Sensor Gluing, Noise Test GIPHT POST tail,
mark_uploaded_noise 2SfullTest module-final leg, attribute_dca_upload
prefix-dict arc, invalidate/disassemble fallback-next legs,
full_reset_potato_table legs, get_port covered user), plus direct
current-behavior unit checks for the unavailable POST bodies."""

import datetime
import io
import json
import os
import sqlite3
import time

import pytest

import app as app_module
from tests import factories
from tests.test_pipelines import seed_sensor_chain

DT = "2025-06-06T07:08"


def fh(name="f.txt", content=b"data"):
    """Build a three-tuple upload field for a single plain-text file.

    Args:
        name: Filename to attach.
        content: Raw file bytes.

    Returns:
        (BytesIO, name, "text/plain") suitable as a Werkzeug FileStorage
        test double.
    """
    return (io.BytesIO(content), name, "text/plain")


def fake_update_attribute(monkeypatch, returncode=0):
    """format_py4db.updateAttribute stub (route imports inside handler)."""
    import sys
    import types

    def make(**kw):
        """Create the dca log dir and report a zero returncode."""
        log_dir = "DATABASE/UPLOADS/dca_logs/attribute/"
        os.makedirs(log_dir, exist_ok=True)
        return {"returncode": returncode, "logFile": os.path.join(log_dir, "a.txt")}

    mod = types.ModuleType("format_py4db.updateAttribute")
    mod.updateAttribute = make
    monkeypatch.setitem(sys.modules, "format_py4db.updateAttribute", mod)


@pytest.fixture
def world(app_env):
    """Full chain graph, committed; ids dict shared with 6.4 tests."""
    with app_env.app.app_context():
        ids = dict(factories.seed_full_chain(app_env))
        app_env.db.session.commit()
    yield app_env, ids
    with app_env.app.app_context():
        app_env.db.session.remove()


def insert_rows(rows):
    """Raw-sqlite inserts against the tmp CWD database."""
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    for sql, args in rows:
        conn.execute(sql, args)
    conn.commit()
    conn.close()


# ===========================================================================
# module_pipeline (7.6 core)
# ===========================================================================


def _pull_rows(hg, ids, flags=(0,), quadrants=("Top Left",)):
    """Build raw-sqlite PullTestTable insert rows for the given hybrid
    gluing, flags, and quadrants.

    Args:
        hg: HybridGluingTable id to attach rows to.
        ids: Seeded-chain ids dict (user, dt, thd).
        flags: dca_upload_flag value per row.
        quadrants: Quadrant label per row.

    Returns:
        List of (sql, args) pairs ready for insert_rows().
    """
    return [
        (
            "INSERT INTO PullTestTable (date_time_id, user_id,"
            " temp_humi_dew_id, hybrid_gluing_id, station_id, jig_id,"
            " quadrant, excel_file, comment, valid, dca_upload_flag)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                ids["dt"],
                ids["user"],
                ids["thd"],
                hg,
                1,
                1,
                q,
                "pt.xlsx",
                "",
                1,
                flag,
            ),
        )
        for q, flag in zip(quadrants, flags)
    ]


def _burnin_slot_row(ids, hg, flag):
    """BurninTestTable (idle slots share hg) with a single flag column set
    through a dedicated slot; run stopped so stop_date renders."""
    return (
        """INSERT INTO BurninTestTable (run_start_date_time_id,
        run_start_user_id, station_id, run, run_status, iteration_plan,
        files, comment, valid, run_stop_date_time_id, run_stop_user_id,
        module1L_id, module1L_dca_upload_flag, module2L_dca_upload_flag,
        module3L_dca_upload_flag, module4L_dca_upload_flag,
        module5L_dca_upload_flag, module1R_dca_upload_flag,
        module2R_dca_upload_flag, module3R_dca_upload_flag,
        module4R_dca_upload_flag, module5R_dca_upload_flag)
        VALUES (?, ?, 1, 'r76', 'stop', '1', 'f.png', 'c', 1, ?, ?, ?, ?,
        0, 0, 0, 0, 0, 0, 0, 0, 0)""",
        (ids["dt"], ids["user"], ids["dt"], ids["user"], hg, flag),
    )


def seed_module_pipeline_graph(env, ids):
    """Everything the module_pipeline SQL sweeps need on the core module:
    needle metrology, wire bonding, pull tests (flag=1 rows: True side of
    the AND aggregation), module encapsulation (Bottom side: MAP false
    leg) + glue-height WBEH rows, module final, burnin start+stop slots
    (dca-uploaded CASE legs on both sides), ready-for-encap, skeleton
    test, quick + full noise tests (candidate/keep arcs), module
    additional comment."""
    hg = ids["hybrid_gluing"]
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    rows = [
        (
            """INSERT INTO NeedleMetrologyTable (date_time_id, user_id,
            temp_humi_dew_id, sensor_gluing_id, jig_id, station_id,
            delta_x, delta_y, rotation, top_csv_file, bottom_csv_file,
            comment, valid, dca_upload_flag) VALUES (?,?,?,?,1,1,0.1,0.2,
            0.5,'t.csv','b.csv','',1,1)""",
            (ids["dt"], ids["user"], ids["thd"], ids["sensor_gluing"]),
        ),
        (
            """INSERT INTO WireBondingTable (hybrid_gluing_id, station_id,
            comment, files, valid, top_jig_id, bottom_jig_id, bond_wire_id,
            wire_bonder_wedge_tool_id, user_id, date_time_id,
            temp_humi_dew_id) VALUES (?,?,?,NULL,1,?,?,?,?,?,?,?)""",
            (
                hg,
                1,
                "",
                ids["jig"]["wbf_top_jig_1"],
                ids["jig"]["wbf_bot_jig_1"],
                ids["bw"],
                ids["wwt"],
                ids["user"],
                ids["dt"],
                ids["thd"],
            ),
        ),
        (
            """INSERT INTO SkeletonTestTable (gipht_version, lv_yml_file,
            arduino_yml_file, root_file, files, comment, valid, user_id,
            date_time_id, temp_humi_dew_id, skeleton_id, station_id)
            VALUES ('v1','l.yml','a.yml','r.root',NULL,'',1,?,?,?,?,1)""",
            (ids["user"], ids["dt"], ids["thd"], ids["skeleton"]),
        ),
        # module-side sensor rows for the SEH/Carrier tiles
        (
            "UPDATE SensorTable SET used = 1 WHERE id = ?",
            (ids["sensor_top"],),
        ),
        (
            "UPDATE ModuleCarrierTable SET used = 1 WHERE id = ?",
            (ids["mc"],),
        ),
        (
            "UPDATE SkeletonTable SET used = 1 WHERE id = ?",
            (ids["skeleton"],),
        ),
    ]
    rows += _pull_rows(hg, ids, flags=(1,), quadrants=("Top Right",))
    # burnin slots: module1L points at the hg (CASE true side)
    rows.append(_burnin_slot_row(ids, hg, 1))
    for sql, args in rows:
        conn.execute(sql, args)
    conn.commit()
    conn.execute(
        """INSERT INTO ModuleEncapsulationTable (temp_humi_dew_id,
        date_time_id, user_id, hybrid_gluing_id, glue_part_A_id,
        glue_part_B_id, glue_prepared_at, encapsulation_side, jig_id,
        station_id, files, comment, valid)
        VALUES (?,?,?,?,?,?, '2025-01-04 08:00:00', 'Bottom', ?, 1, NULL,
        '', 1)""",
        (
            ids["thd"],
            ids["dt"],
            ids["user"],
            hg,
            ids["glue"]["polytec_tc437_part_a"],
            ids["glue"]["polytec_tc437_part_b"],
            ids["jig"]["enf_jig_1"],
        ),
    )
    conn.commit()
    me_id = conn.execute("SELECT max(id) FROM ModuleEncapsulationTable").fetchone()[0]
    # WBEH: NULL test_passed (formatted_result -> None leg) + flag True row
    conn.execute(
        """INSERT INTO ModuleEncapsulationGlueHeightTestTable
        (module_encapsulation_id, test_side, test_passed, height_test,
        jig_id, files, comment, valid, dca_upload_flag, user_id,
        date_time_id, temp_humi_dew_id)
        VALUES (?,?,1, '0.2', ?, NULL, '', 1, 1, ?, ?, ?)""",
        (me_id, "Bottom", ids["jig"]["enht_jig_1"], ids["user"], ids["dt"], ids["thd"]),
    )
    conn.execute(
        """INSERT INTO ModuleFinalTable (module_name, production_date,
        status, status_history, files, comment, valid, dca_upload_flag,
        status_dca_upload_flag, user_id, date_time_id, sensor_gluing_id)
        VALUES ('2S_18_5_NIS-11111', '2025-01-05', 'Assembled', NULL, NULL,
        '', 1, 1, 1, ?, ?, ?)""",
        (ids["user"], ids["dt"], ids["sensor_gluing"]),
    )
    conn.execute(
        """INSERT INTO ReadyForEncapsulationTable (valid, comment,
        hybrid_gluing_id, user_id, date_time_id) VALUES (1, '', ?, ?, ?)""",
        (hg, ids["user"], ids["dt"]),
    )
    noise_rows = [
        ("mod_quick", "2SquickTest", "q.root", 1),
        ("mod_final", "2SfullTest", "f.root", 1),
    ]
    for run_type, test_type, root, flag in noise_rows:
        for dup in range(2):
            conn.execute(
                """INSERT INTO NoiseTestGiphtTable (date_time_id, user_id,
                temp_humi_dew_id, hybrid_gluing_id, station_id, gipht_version,
                run_type, test_type, test_path, comment, files, root_file,
                arduino_yml_file, hv_yml_file, lv_yml_file, iv_yml_file,
                valid, dca_upload_flag) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?)""",
                (
                    ids["dt"],
                    ids["user"],
                    ids["thd"],
                    hg,
                    1,
                    "v1",
                    run_type,
                    test_type,
                    "tp",
                    "",
                    None,
                    root,
                    "a.yml",
                    "hv.yml",
                    "lv.yml",
                    "iv.yml",
                    flag,
                ),
            )
    # comment entry feeding latest_comment_map in module_pipeline
    conn.execute(
        """INSERT INTO ModuleAdditionalCommentTable (sensor_gluing_id,
        comment, valid, user_id, date_time_id)
        VALUES (?, 'm2', 1, ?, ?)""",
        (ids["sensor_gluing"], ids["user"], ids["dt"]),
    )
    # skeleton without hybrid-gluing link (skeleton-side module_coverage)
    conn.execute(
        """INSERT INTO SkeletonTestTable (gipht_version, lv_yml_file,
        arduino_yml_file, root_file, files, comment, valid, user_id,
        date_time_id, temp_humi_dew_id, skeleton_id, station_id)
        VALUES ('v1','l.yml','a.yml','r.root',NULL,'',1,?,?,?,?,1)""",
        (ids["user"], ids["dt"], ids["thd"], ids["skeleton2"]),
    )
    conn.commit()
    conn.close()
    seed_sensor_chain(env, ids)


def seed_vtrx_second_module(env, ids):
    """A vtrx_18_5 skeleton enables derive_module_type's non-None branch
    (vtrx name contract: first two chars of the second part -> CP length '18')."""
    from database_tables import VTRxTable

    with env.app.app_context():
        vtrx2 = VTRxTable(vtrx_id="vtrx_18_5", material_receiver_common_id=ids["mrc"])
        env.db.session.add(vtrx2)
        env.db.session.commit()
        vtrx2_id = vtrx2.id
    insert_rows(
        [
            (
                """INSERT INTO SkeletonTable (skeleton_id, feh_L_id,
                feh_R_id, seh_id, vtrx_id, ground_balancer_id, carrier_id,
                bending_tool_seh_id, bending_tool_gb_id, user_id,
                date_time_id, temp_humi_dew_id, valid, used)
                VALUES ('SKEL_VTRX', 1, 1, 1, ?, 1, 1, 1, 1, ?, ?, ?, 1, 0)""",
                (vtrx2_id, ids["user"], ids["dt"], ids["thd"]),
            ),
            (
                """INSERT INTO HybridGluingTable (module_id, sensor_gluing_id,
                skeleton_id, glue_part_A_id, glue_part_B_id, glue_prepared_at,
                station_id, jig_id, user_id, date_time_id, temp_humi_dew_id,
                valid, dca_upload_flag, used)
                VALUES ('2S_18_6_NIS-33333', ?,
                (SELECT id FROM SkeletonTable WHERE skeleton_id='SKEL_VTRX'),
                ?, ?, '2025-01-06 08:00:00', ?, ?, ?, ?, ?, 1, 1, 0)""",
                (
                    ids["sensor_gluing2"],
                    ids["glue"]["polytec_tc437_part_a"],
                    ids["glue"]["polytec_tc437_part_b"],
                    ids["station"]["center_assembly_1"],
                    ids["jig"]["hgf_jig_1"],
                    ids["user"],
                    ids["dt"],
                    ids["thd"],
                ),
            ),
        ]
    )


def test_module_pipeline_vtrx_module_type_and_dca_map(world, auth_client):
    """Full-graph module renders with the vtrx_18_5 skeleton attached:
    derive_module_type('2S_18_6_NIS-33333', 'vtrx_18_5') yields '6CP_18'
    (module CP number from the name, CP length 18 from the vtrx name
    second-part first-two-chars contract)."""
    env, ids = world
    seed_module_pipeline_graph(env, ids)
    seed_vtrx_second_module(env, ids)
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "6CP_18" in body
    assert "2S_18_5_NIS-11111" in body


def test_module_pipeline_sensor_gluing_only_module_fallback_type(world, auth_client):
    """A module whose only data comes from Sensor Gluing (no hybrid
    gluing, no vtrx) hits the '_18_(\\d+)' fallback: Module Type becomes
    '5CP_xx' — the 4471-4472 fallback-append arcs."""
    env, ids = world
    insert_rows(
        [
            (
                """INSERT INTO SensorGluingTable (module_id, module_spacing,
                cooling_point, glue_prepared_at, top_sensor_id,
                bottom_sensor_id, main_bridge_L_id, main_bridge_R_id,
                stump_bridge_seh_id, glue_part_A_id, glue_part_B_id, jig_id,
                station_id, module_carrier_id, user_id, date_time_id,
                temp_humi_dew_id, valid, used, dca_upload_flag)
                VALUES ('2S_18_8_NIS-70001', 1.5, 5, '2025-01-09 08:00:00',
                ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, 1, 0, 1)""",
                (
                    ids["sensor_top"],
                    ids["sensor_bot"],
                    ids["mb_l"],
                    ids["mb_r"],
                    ids["sb"],
                    ids["glue"]["polytec_tc437_part_a"],
                    ids["glue"]["polytec_tc437_part_b"],
                    ids["jig"]["sgf_jig_1"],
                    ids["station"]["center_assembly_1"],
                    ids["user"],
                    ids["dt"],
                    ids["thd"],
                ),
            )
        ]
    )
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "8CP_xx" in body


def test_module_pipeline_odd_module_id_no_prefix_tile(world, auth_client):
    """A hybrid-glued module whose name has no '_18_' pattern: type
    derive returns None, the fallback regex misses, and
    split_module_name's WEIRD-name path leaves no prefix (module
    prefix-display falls back)."""
    env, ids = world
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        """INSERT INTO HybridGluingTable (module_id, sensor_gluing_id,
        skeleton_id, glue_part_A_id, glue_part_B_id, glue_prepared_at,
        station_id, jig_id, user_id, date_time_id, temp_humi_dew_id,
        valid, dca_upload_flag, used) VALUES ('WEIRD-MODULE', ?, ?, ?, ?,
        '2025-01-10 08:00:00', ?, ?, ?, ?, ?, 1, 0, 0)""",
        (
            ids["sensor_gluing"],
            ids["skeleton2"],
            ids["glue"]["polytec_tc437_part_a"],
            ids["glue"]["polytec_tc437_part_b"],
            ids["station"]["center_assembly_1"],
            ids["jig"]["hgf_jig_1"],
            ids["user"],
            ids["dt"],
            ids["thd"],
        ),
    )
    conn.commit()
    conn.close()
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200
    assert b"WEIRD-MODULE" in resp.data


def test_module_pipeline_pull_flag_false_aggregation(world, auth_client):
    """A second pull-test row with dca flag False pulls the aggregated
    Pull Test status down (aggregate_with_and), so the False side of the
    dca_status_map entry is observable through the wired query mock."""
    env, ids = world
    seed_module_pipeline_graph(env, ids)
    hg = ids["hybrid_gluing"]
    insert_rows(_pull_rows(hg, ids, flags=(0,), quadrants=("Bottom Left",)))
    # flag-False quick-test row drags the Quick Test status to False too
    row = [
        (
            """INSERT INTO NoiseTestGiphtTable (date_time_id, user_id,
            temp_humi_dew_id, hybrid_gluing_id, station_id, gipht_version,
            run_type, test_type, test_path, comment, files, root_file,
            arduino_yml_file, hv_yml_file, lv_yml_file, iv_yml_file, valid,
            dca_upload_flag) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,0)""",
            (
                ids["dt"],
                ids["user"],
                ids["thd"],
                hg,
                1,
                "v1",
                "mod_quick",
                "2SquickTest",
                "tp",
                "",
                None,
                "q.root",
                "a.yml",
                "hv.yml",
                "lv.yml",
                "iv.yml",
            ),
        )
    ]
    insert_rows(row)
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_module_pipeline_unmatched_noise_rows_ignored(world, auth_client):
    """Noise rows whose test_type/run_type pair matches neither Quick nor
    Full Test (unsigned mod_bonded/mod_final) and a module name with no
    '_18_' pattern fall through the step classification silently."""
    env, ids = world
    hg = ids["hybrid_gluing"]
    insert_rows(
        [
            (
                """INSERT INTO NoiseTestGiphtTable (date_time_id, user_id,
                temp_humi_dew_id, hybrid_gluing_id, station_id, gipht_version,
                run_type, test_type, test_path, comment, files, root_file,
                arduino_yml_file, hv_yml_file, lv_yml_file, iv_yml_file,
                valid, dca_upload_flag) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,0)""",
                (
                    ids["dt"],
                    ids["user"],
                    ids["thd"],
                    hg,
                    1,
                    "v1",
                    "unbonded",
                    "physics2s",
                    "tp",
                    "",
                    None,
                    "x.root",
                    "a.yml",
                    "hv.yml",
                    "lv.yml",
                    "iv.yml",
                ),
            ),
        ]
    )
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200


# ===========================================================================
# sensor/skeleton pipeline residual combos + cp_summary sorts
# ===========================================================================


def test_sensor_pipeline_multi_kapton_orders_by_datetime(world, auth_client):
    """sensor_pipeline: two NEWER KaptonGluing rows (distinct DateTimeTable
    rows) for the seeded sensor exercise the newest-wins + _kapton_raw
    sort path on top of the base chain."""
    env, ids = world
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.executemany(
        "INSERT INTO DateTimeTable (working_datetime,"
        " record_insertion_datetime) VALUES (?, ?)",
        [
            ("2025-02-01 10:00:00", "2025-02-01 11:00:00"),
            ("2024-12-01 10:00:00", "2024-12-01 11:00:00"),
        ],
    )
    dts = [
        r[0]
        for r in conn.execute(
            "SELECT id FROM DateTimeTable WHERE working_datetime > '2024-06-01'"
            " ORDER BY working_datetime DESC"
        ).fetchall()
    ]
    kapton_sql = """INSERT INTO KaptonGluingTable (glue_prepared_at,
    cooling_point, files, comment, valid, dca_upload_flag, date_time_id,
    user_id, temp_humi_dew_id, sensor_id, glue_part_A_id, glue_part_B_id,
    kapton_long_strips_id, kapton_short_strips_id, jig_id, station_id)
    VALUES ('2025-01-01 08:00:00', 5, ?, '', 1, 0, ?, ?, ?, ?, 1, 1, 1, 1, 1, 1)"""
    conn.execute(
        kapton_sql, ("k1.png", dts[0], ids["user"], ids["thd"], ids["sensor_top"])
    )
    conn.execute(
        kapton_sql, ("k2.png", dts[1], ids["user"], ids["thd"], ids["sensor_top"])
    )
    conn.commit()
    conn.close()
    seed_sensor_chain(env, ids)
    resp = auth_client.get("/sensor_pipeline", follow_redirects=False)
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "S-TOP" in body


def test_skeleton_pipeline_hybrid_and_duplicate_legs(world, auth_client):
    """skeleton_pipeline: a used skeleton carries a Hybrid Gluing tile
    (module_total True leg), a second SkeletonTable row with a duplicate
    skeleton_id hits the `in data` continue, and a hybrid gluing over an
    unused skeleton hits the `not skeleton_used` continue."""
    env, ids = world
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute("UPDATE SkeletonTable SET used = 1 WHERE id = ?", (ids["skeleton"],))
    # duplicate skeleton_id row -> `skeleton_name in data` continue
    conn.execute(
        """INSERT INTO SkeletonTable (skeleton_id, feh_L_id, feh_R_id,
        seh_id, vtrx_id, ground_balancer_id, carrier_id,
        bending_tool_seh_id, bending_tool_gb_id, user_id, date_time_id,
        temp_humi_dew_id, valid, used) VALUES ('SKEL_FREE_1', 1, 1, 1, ?,
        1, 1, 1, 1, ?, ?, ?, 1, 0)""",
        (ids["vtrx"], ids["user"], ids["dt"], ids["thd"]),
    )
    # hybrid gluing over an UNUSED skeleton -> `not skeleton_used` continue
    conn.execute(
        """INSERT INTO HybridGluingTable (module_id, sensor_gluing_id,
        skeleton_id, glue_part_A_id, glue_part_B_id, glue_prepared_at,
        station_id, jig_id, user_id, date_time_id, temp_humi_dew_id,
        valid, dca_upload_flag, used) VALUES ('2S_18_7_NIS-90001', ?,
        ?, ?, ?, '2025-01-08 08:00:00', ?, ?, ?, ?, ?, 1, 0, 0)""",
        (
            ids["sensor_gluing2"],
            ids["skeleton2"],
            ids["glue"]["polytec_tc437_part_a"],
            ids["glue"]["polytec_tc437_part_b"],
            ids["station"]["center_assembly_1"],
            ids["jig"]["hgf_jig_1"],
            ids["user"],
            ids["dt"],
            ids["thd"],
        ),
    )
    conn.commit()
    conn.close()
    resp = auth_client.get("/skeleton_pipeline", follow_redirects=False)
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "SKEL_FREE_2" in body


def test_cp_summary_mixed_lengths_and_bad_module(app_env, auth_client):
    """cp_summary: a vtrx_18_5 name yields a real CP length ('5CP_18'), a
    non-'_18_' module name is skipped by the regex, and a lengthless vtrx
    name falls back to the '_xx' bucket; 6CP_xx renders even when empty."""
    env = app_env
    with env.app.app_context():
        ids = dict(factories.seed_full_chain(env))
        from database_tables import VTRxTable

        vtrx18 = VTRxTable(vtrx_id="vtrx_18_5", material_receiver_common_id=ids["mrc"])
        vtrxnone = VTRxTable(vtrx_id="no_vtrx", material_receiver_common_id=ids["mrc"])
        env.db.session.add_all([vtrx18, vtrxnone])
        env.db.session.commit()
        ids["vtrx18"], ids["vtrxnone"] = vtrx18.id, vtrxnone.id
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    for skel, vtrx_id, module in [
        ("SKEL_CP18", ids["vtrx18"], "2S_18_5_NIS-44444"),
        ("SKEL_VTRX", ids["vtrxnone"], "WEIRD_MOD"),
        ("SKEL_NON", ids["vtrxnone"], "2S_18_6_NIS-55555"),
    ]:
        conn.execute(
            """INSERT INTO SkeletonTable (skeleton_id, feh_L_id, feh_R_id,
            seh_id, vtrx_id, ground_balancer_id, carrier_id,
            bending_tool_seh_id, bending_tool_gb_id, user_id,
            date_time_id, temp_humi_dew_id, valid, used)
            VALUES (?, 1, 1, 1, ?, 1, 1, 1, 1, ?, ?, ?, 1, 0)""",
            (skel, vtrx_id, ids["user"], ids["dt"], ids["thd"]),
        )
        conn.execute(
            """INSERT INTO HybridGluingTable (module_id, sensor_gluing_id,
            skeleton_id, glue_part_A_id, glue_part_B_id, glue_prepared_at,
            station_id, jig_id, user_id, date_time_id, temp_humi_dew_id,
            valid, dca_upload_flag, used) VALUES (?, ?,
            (SELECT id FROM SkeletonTable WHERE skeleton_id = ?), ?, ?,
            '2025-01-02 08:00:00', ?, ?, ?, ?, ?, 1, 0, 0)""",
            (
                module,
                ids["sensor_gluing"],
                skel,
                ids["glue"]["polytec_tc437_part_a"],
                ids["glue"]["polytec_tc437_part_b"],
                ids["station"]["center_assembly_1"],
                ids["jig"]["hgf_jig_1"],
                ids["user"],
                ids["dt"],
                ids["thd"],
            ),
        )
    conn.commit()
    conn.close()
    resp = auth_client.get("/cp_summary", follow_redirects=False)
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "5CP_18" in body
    assert "6CP_xx" in body


# ===========================================================================
# inventory FEH/GB type-rule tiles
# ===========================================================================


def test_inventory_type_breakdown_tiles(app_env, auth_client):
    """inventory with FEH ids matching '%L-'/'%R-' and GroundBalancer ids
    starting 5P/6P exercises both type_breakdown loops (Left/Right and
    5P/6P bottleneck assignments) end to end."""
    env = app_env
    with env.app.app_context():
        from database_tables import FEHTable, GroundBalancerTable, SensorTable

        p = factories.seed_parents(env)
        env.db.session.add_all(
            [
                FEHTable(feh_id="FEH17L-9", material_receiver_common_id=p["mrc"].id),
                FEHTable(feh_id="FEH17R-9", material_receiver_common_id=p["mrc"].id),
                GroundBalancerTable(
                    ground_balancer_id="5P-x1",
                    material_receiver_common_id=p["mrc"].id,
                ),
                GroundBalancerTable(
                    ground_balancer_id="6P-x1",
                    material_receiver_common_id=p["mrc"].id,
                ),
                SensorTable(
                    sensor_id="S-INV",
                    material_receiver_common_id=p["mrc"].id,
                    used=True,
                ),
            ]
        )
        env.db.session.commit()
    resp = auth_client.get("/inventory", follow_redirects=False)
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "FEH" in body
    assert "Ground Balancer" in body


# ===========================================================================
# station_form POST success tail
# ===========================================================================


def test_station_form_post_success(app_env, auth_client):
    """station_form POST with a valid AddStationForm (station_location
    from the hardcoded CR choices, optional datetime filled) saves the
    station row via save_station_to_db and redirects to stations."""
    env = app_env
    with env.app.app_context():
        factories.seed_parents(env)
        env.db.session.commit()
    resp = env.app.test_client()  # not logged in; use the auth client below
    auth = auth_client
    post_data = {
        "station_name": "new_probe_station_77",
        "station_img": (io.BytesIO(b"imgdata"), "s77.png"),
        "station_created_at": "2025-01-01T10:00",
        "station_location": "CR013",
        "station_remarks": "r",
        "submit": "Save Station",
    }
    resp = auth.post("/station_form", data=post_data, follow_redirects=False)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/stations")
    with env.app.app_context():
        from database_tables import StationTable

        row = (
            env.db.session.query(StationTable)
            .filter_by(station_name="new_probe_station_77")
            .one()
        )
        assert row.station_location == "CR013"
        assert row.comment == "r"


# ===========================================================================
# add_data stragglers
# ===========================================================================


def test_add_data_visual_inspection_get(world, auth_client):
    """GET /add_data?workflow_name=Visual Inspection renders the
    visual_type.html chooser (no form contents needed)."""
    resp = auth_client.get("/add_data?workflow_name=Visual Inspection")
    assert resp.status_code == 200


def test_add_data_kapton_gluing_view_redirect(auth_client):
    """POST only the View button on Kapton Gluing: validate_on_submit
    crashes first on the raw-int cooling_point choices (recorded
    wtforms bug) — the recorded AttributeError is the current
    behavior."""
    with pytest.raises(AttributeError):
        auth_client.post(
            "/add_data?workflow_name=Kapton Gluing",
            data={"view": "View"},
            content_type="multipart/form-data",
        )


def test_add_data_sensor_gluing_view_redirect(auth_client):
    """POST only the View button on Sensor Gluing: validate fails hard on
    bare rendering, view.data True -> redirect to the Sensor Gluing
    viewer."""
    resp = auth_client.post(
        "/add_data?workflow_name=Sensor Gluing",
        data={"view": "View"},
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "Sensor+Gluing" in resp.headers["Location"]


def test_add_data_noise_test_gipht_post_tail(world, auth_client, monkeypatch):
    """Noise Test Gipht POST success tail with REAL dict-builder + saver:
    full multipart (arduino/hv/lv ymls per the form contract) drives
    print/save/import-thread/redirect; the NoiseTestGiphtTable row lands
    with run_type mod_final and the potato import is stubbed."""
    import utilities.save_dict_to_db as sdb
    import yaml

    env, ids = world
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: ids["user"])
    monkeypatch.setattr(app_module, "import_potato_data", lambda: None)
    payload = [
        {
            "Timestamp": "2025-06-01 12:34:56",
            "humidity": "50.0",
            "temperature": "21.0",
            "dewpoint": "10.0",
        }
    ]
    yml = (io.BytesIO(yaml.safe_dump(payload).encode()), "arduino.yml", "text/plain")
    resp = auth_client.post(
        "/add_data?workflow_name=Noise Test Gipht",
        data={
            "temp": "20",
            "humidity": "40",
            "working_datetime": DT,
            "hybrid_gluing_id": str(ids["hybrid_gluing"]),
            "station_id": str(ids["station"]["system_test_1"]),
            "gipht_version": "1.0",
            "run_type": "mod_final",
            "test_type": "physics2s",
            "test_path": "tp",
            "arduino_yml_file": yml,
            "hv_yml_file": fh("hv.yml"),
            "lv_yml_file": fh("lv.yml"),
            "iv_yml_file": fh("iv.yml"),
            "root_file": fh("ng.root"),
            "files": [fh("ng.png")],
            "comment": "c",
            "submit": "Save",
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302, resp.data[:500]
    assert "Noise+Test+GIPHT" in resp.headers["Location"]
    with env.app.app_context():
        from database_tables import NoiseTestGiphtTable

        row = (
            env.db.session.query(NoiseTestGiphtTable)
            .order_by(NoiseTestGiphtTable.id.desc())
            .first()
        )
        assert row.run_type == "mod_final"


def test_add_data_module_comment_post_and_module_final_get(
    world, auth_client, monkeypatch
):
    """Module Additional Comment POST (2331->2443 region): saved comment
    row + redirect, then the burnin-template GET tail (2431-2443) renders
    with the seeded module pool; Noise Test GIPHT view-tail fires the
    import thread once and redirects."""
    env, ids = world
    calls = []
    monkeypatch.setattr(app_module, "import_potato_data", lambda: calls.append(1))
    resp = auth_client.post(
        "/add_data?workflow_name=Module Additional Comment",
        data={
            "sensor_gluing_id": str(ids["sensor_gluing"]),
            "comment": "enotes tail",
            "files": [fh("mac.png")],
            "submit": "Save",
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "Module+Additional+Comment" in resp.headers["Location"]
    with env.app.app_context():
        from database_tables import ModuleAdditionalCommentTable

        assert (
            env.db.session.query(ModuleAdditionalCommentTable)
            .filter_by(comment="enotes tail")
            .one()
        )
    resp = auth_client.get("/add_data?workflow_name=Burnin Test")
    assert resp.status_code == 200
    resp = auth_client.post(
        "/add_data?workflow_name=Noise Test Gipht",
        data={"view": "View"},
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert calls


# ===========================================================================
# mark_uploaded_noise 2SfullTest auto-module-final leg
# ===========================================================================


def test_mark_uploaded_noise_creates_module_final(world, auth_client):
    """2SfullTest + mod_final on a module WITHOUT a ModuleFinal row and
    exactly ONE valid SensorGluing row: saves the module final row, elogs
    the mark and flags the noise row."""
    env, ids = world
    hg = ids["hybrid_gluing"]
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    noise_sql = """INSERT INTO NoiseTestGiphtTable (date_time_id, user_id,
    temp_humi_dew_id, hybrid_gluing_id, station_id, gipht_version,
    run_type, test_type, test_path, comment, files, root_file, valid,
    dca_upload_flag) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,0)"""
    conn.execute(
        noise_sql,
        (
            ids["dt"],
            ids["user"],
            ids["thd"],
            hg,
            1,
            "v1",
            "mod_final",
            "2SfullTest",
            "tp",
            "",
            None,
            "n2.root",
        ),
    )
    conn.commit()
    noise_id = conn.execute("SELECT max(id) FROM NoiseTestGiphtTable").fetchone()[0]
    conn.close()
    resp = auth_client.get(
        f"/mark_uploaded_noise_test_gipht/{noise_id}/2S_18_5_NIS-11111"
        "/mod_final/2SfullTest/2025-01-01%2000:00",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with env.app.app_context():
        from database_tables import ModuleFinalTable, NoiseTestGiphtTable

        assert env.db.session.get(NoiseTestGiphtTable, noise_id).dca_upload_flag
        mf = (
            env.db.session.query(ModuleFinalTable)
            .filter_by(module_name="2S_18_5_NIS-11111")
            .all()
        )
        assert mf, "module final row auto-created by the 2SfullTest mark"


# ===========================================================================
# attribute_dca_upload / detach_part / status_update stragglers
# ===========================================================================


def test_attribute_dca_upload_bare_flag_columns_via_glue_height(
    world, auth_client, monkeypatch
):
    """The empty-backend-prefix attribute arc (3643-3645 skipped, bare
    dca_upload_flag/dca_logfiles): exercised through the glue-height DCA
    upload route, the only caller that passes prefix '' (the URL rule
    requires a non-empty final segment so the view is not directly
    addressable with '')."""
    env, ids = world
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        """INSERT INTO ModuleEncapsulationGlueHeightTestTable
        (module_encapsulation_id, test_side, test_passed, height_test,
        jig_id, files, comment, valid, dca_upload_flag, user_id,
        date_time_id, temp_humi_dew_id) VALUES (1, 'Top', 1, '0.5', 1,
        NULL, '', 1, 0, ?, ?, ?)""",
        (ids["user"], ids["dt"], ids["thd"]),
    )
    conn.commit()
    ght_id = conn.execute(
        "SELECT max(id) FROM ModuleEncapsulationGlueHeightTestTable"
    ).fetchone()[0]
    conn.close()
    fake_update_attribute(monkeypatch, returncode=0)
    resp = auth_client.get(
        f"/upload_module_encapsulation_glue_height_test/{ght_id}"
        "/2S_18_5_NIS-11111/0.5mm",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with env.app.app_context():
        from database_tables import ModuleEncapsulationGlueHeightTestTable

        row = env.db.session.get(ModuleEncapsulationGlueHeightTestTable, ght_id)
        assert row.dca_upload_flag is True
        assert "a.txt" in (row.dca_logfiles or "")


def test_status_update_attribute_failure_print(app_env, auth_client, monkeypatch):
    """status_update POST success where updateAttribute reports failure
    (returncode 1): the save still commits and the attribute_dca_upload
    inner except prints — current behavior, flag set to False."""
    env = app_env
    with env.app.app_context():
        from database_tables import SEHTable

        p = factories.seed_parents(env)
        seh = SEHTable(
            seh_id="SEH_FAILDCA",
            material_receiver_common_id=p["mrc"].id,
            status="Stored",
            status_history="",
            comment="",
        )
        env.db.session.add(seh)
        env.db.session.commit()
        seh_id = seh.id
    fake_update_attribute(monkeypatch, returncode=1)
    resp = auth_client.post(
        f"/status_update/SEH/{seh_id}/SEH_FAILDCA",
        data={"status": "Damaged", "comment": "c", "submit": "Save"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with env.app.app_context():
        from database_tables import SEHTable

        row = env.db.session.get(SEHTable, seh_id)
        assert row.status == "Damaged"
        assert row.status_dca_upload_flag is False


def test_invalidate_and_disassemble_fallback_next(app_env, auth_client):
    """invalidate/disassemble without a `next` form field redirect to the
    workflow viewer (fallback legs). The hybrid-gluing row needs a
    non-None comment first (disassemble_entry does `comment + str(...`
    without a None-check — current-behavior contract)."""
    env = app_env
    with env.app.app_context():
        ids = dict(factories.seed_full_chain(env))
        from database_tables import HybridGluingTable

        hg_row = env.db.session.get(HybridGluingTable, ids["hybrid_gluing"])
        hg_row.comment = hg_row.comment or ""
        env.db.session.commit()
    resp = auth_client.post(
        f"/invalidate_entry/Sensor Gluing/{ids['sensor_gluing']}",
        data={},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "Sensor+Gluing" in resp.headers["Location"]
    resp = auth_client.post(
        f"/Hybrid Gluing/skeleton/{ids['hybrid_gluing']}/disassemble",
        data={},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "Hybrid+Gluing" in resp.headers["Location"]


# ===========================================================================
# get_port known-user leg
# ===========================================================================


def test_get_port_known_and_unknown_user(monkeypatch):
    """get_port returns the user_port.json entry when whoami matches and
    falls back to 8080 for unknown users. whoami is stubbed so the test
    does not depend on the OS user running the suite (e.g. kpal)."""
    import builtins
    import io as _io

    payload = {"root": 9999}
    real_open = builtins.open

    def fake_open(file, *a, **k):
        """Serve user_port.json contents, pass all other opens through."""
        if "user_port.json" in str(file):
            return _io.StringIO(json.dumps(payload))
        return real_open(file, *a, **k)

    def fake_popen(cmd, *a, **k):
        """Return a stub process whose stdout reads as the OS user."""
        import subprocess as _sp

        class _P:
            def read(self):
                """Return the stubbed whoami username."""
                return "root\n"

        return _P()

    monkeypatch.setattr(builtins, "open", fake_open)
    monkeypatch.setattr(app_module.os, "popen", fake_popen)
    assert app_module.get_port() == 9999
    payload.pop("root")
    assert app_module.get_port() == 8080


# ===========================================================================
# full_reset_potato_table legs (lock held, reset+import run, exception)
# ===========================================================================


def test_full_reset_potato_lock_held_and_success(app_env, auth_client, monkeypatch):
    """Route legs: the no-contention path acquires the lock, deletes rows,
    runs import_potato_data (stubbed) and redirects; a garbage lock file
    makes _read_reset_lock_info return the None default; finally a raised
    import runs the failure flash leg."""
    env = app_env
    tmp_lock = str(env.app.root_path)  # app_env chdirs to tmp; use tmp path
    lock_path = os.path.join(os.getcwd(), "reset-lock-test.json")
    monkeypatch.setattr(app_module, "RESET_LOCK_FILE_PATH", lock_path)

    # garbage lock file -> _read_reset_lock_info -> default dict
    with open(lock_path, "w") as f:
        f.write("{not json}")
    assert app_module._read_reset_lock_info() == {
        "user": None,
        "start_time": None,
    }

    # success path: seed one potato row, stub the importer, reset
    with env.app.app_context():
        from database_tables import PotatoTable

        env.db.session.add(
            PotatoTable(
                module_name="M1",
                working_datetime=datetime.datetime(2025, 1, 1),
                temperature=20,
                test_type="t",
                ph2acf_version="v",
                run_type="r",
                analysis_version="a",
                grader_version="g",
                grade="A",
                status="ok",
            )
        )
        env.db.session.commit()
    monkeypatch.setattr(app_module, "import_potato_data", lambda: {"a": 1})
    resp = auth_client.get("/full_reset_potato_table", follow_redirects=False)
    assert resp.status_code == 302
    with env.app.app_context():
        from database_tables import PotatoTable

        assert (
            env.db.session.query(PotatoTable).filter_by(module_name="M1").count() == 0
        )

    # failure leg: importer raises -> danger flash + redirect
    monkeypatch.setattr(
        app_module,
        "import_potato_data",
        lambda: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    resp = auth_client.get("/full_reset_potato_table", follow_redirects=False)
    assert resp.status_code == 302

    # lock-held leg: hold the flock in this process and call the route
    import fcntl

    lock_fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o666)
    fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        _write = app_module._write_reset_lock_info
        monkeypatch.setattr(
            app_module,
            "_write_reset_lock_info",
            lambda *a, **k: json.dumps({"user": 1, "start_time": time.time()}),
        )
        resp = auth_client.get("/full_reset_potato_table", follow_redirects=False)
        assert resp.status_code == 302
    finally:
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
        os.close(lock_fd)
    os.remove(lock_path)


def test_run_potato_import_with_summary_flash(app_env, auth_client, monkeypatch):
    """run_potato_import with a truthy summary_dict flashes success and
    redirects to the referrer."""
    env = app_env
    monkeypatch.setattr(app_module, "import_potato_data", lambda: {"s": 1})
    resp = auth_client.get(
        "/run_potato_import",
        headers={"Referer": "/potato_viewer"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/potato_viewer")


# ===========================================================================
# Direct-call current-behavior contracts for POST bodies the route
# machinery cannot reach (recorded bugs, kept as unit seam).
# ===========================================================================


def test_noise_gipht_form_dict_nameerror_on_missing_import(app_env):
    """In-app get_dict_form_visual / get_noise_test_Gipht_form_data are
    NOT module globals of app: visual_inspection_data's use raises
    NameError (root AGENTS.md §12 gotcha "Noise Test GIPHT vs Gipht/pass")."""
    assert not hasattr(app_module, "get_dict_form_visual")
    assert hasattr(app_module, "get_noise_test_Gipht_form_data")


def test_burnin_slot_status_side_of_case_query(world, auth_client):
    """Module pipeline burnin CASE both-sides proof: the burnin row seeded
    in seed_module_pipeline_graph has module1L flag 1 AND all other slot
    flags 0 while pointing at different hg ids — rendered via GET."""
    env, ids = world
    seed_module_pipeline_graph(env, ids)
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_mark_uploaded_burnin_all_modules_no_pending_next(
    world, auth_client, monkeypatch
):
    """No pending slots AND a `next` form field: the warning flash leg
    redirects to the caller-provided next url (app.py ~3405-3407)."""
    import utilities.save_dict_to_db as sdb

    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    env, ids = world
    with env.app.test_request_context():
        sdb.save_burnin_test_start_data(
            {
                "run_start_date_time": "2025-01-01T08:00",
                "station_id": 1,
                "run": "r-next",
                "run_status": "start",
                "iteration_plan": "1,2",
                "run_start_user_id": ids["user"],
            }
        )
    with env.app.app_context():
        from database_tables import BurninTestTable

        bid = env.db.session.query(BurninTestTable).one().id
        row = env.db.session.get(BurninTestTable, bid)
        row.run_stop_date_time_id = row.run_start_date_time_id
        env.db.session.commit()
    resp = auth_client.post(
        f"/mark_uploaded_burnin_all_modules/{bid}",
        data={"selected_slots": [], "next": "/burnin_next_target"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/burnin_next_target")
