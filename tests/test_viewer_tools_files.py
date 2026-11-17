"""Stage 7.1: viewer_tools file-serving helpers and pure-helper edges.

Covers every download_* helper (serve_uploaded_file returners and the
dca_logs downloaders), split_module_name's misaligned-name global, page
clamps in get_station_info_for_viewer, get_part_history_table on both
table branches, get_undetached_ids, and getter named-file/dca-logfile
arcs. Raw-sqlite recipes are copied verbatim from
tests/test_viewer_tools_seeded.py.
"""

import os
import sqlite3

import pytest

from tests import factories
import utilities.viewer_tools as vt


@pytest.fixture
def seeds(app_env):
    """seed_full_chain + the verbatim workflow-grid rows + rows the
    unhit arcs need: dca_logfiles pulldowns, excel/hv_csv named files,
    a SensorHVTailPullTestTable row, extra rows to force loop-back arcs,
    potato rows, material receivers with files, elog rows."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        from database_tables import SensorTable

        # get_sensor_process_summary only matches sensors with a
        # non-NULL orientation (recipe from test_workflow_viewer_sweep).
        for sid in (ids["sensor_top"], ids["sensor_bot"]):
            row = app_env.db.session.get(SensorTable, sid)
            row.sensor_orientation = "Not Rotated"
        app_env.db.session.commit()
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    hg = ids["hybrid_gluing"]

    def run(sql, args=()):
        """Execute one raw-sqlite insert against the seeded nisers.db.

        Args:
            sql: SQL statement with ``?`` placeholders.
            args: Tuple of values bound to the placeholders.

        Returns:
            None
        """
        conn.execute(sql, args)

    # --- verbatim recipes from test_viewer_tools_seeded.py ---
    run(
        """INSERT INTO KaptonGluingTable (glue_prepared_at, cooling_point,
        files, comment, valid, dca_upload_flag, date_time_id, user_id,
        temp_humi_dew_id, sensor_id, glue_part_A_id, glue_part_B_id,
        kapton_long_strips_id, kapton_short_strips_id, jig_id, station_id)
        VALUES ('2025-01-01 08:00:00', 5, 'k.png', 'c', 1, 1, ?, ?, ?, ?,
        1, 1, 1, 1, 1, 1)""",
        (ids["dt"], ids["user"], ids["thd"], ids["sensor_top"]),
    )
    run(
        """INSERT INTO SensorHVTailBondingTable (comment, files, valid,
        user_id, date_time_id, temp_humi_dew_id, sensor_id, jig_id,
        bond_wire_id, wire_bonder_wedge_tool_id, station_id)
        VALUES ('', NULL, 1, ?, ?, ?, ?, 1, 1, 1, 1)""",
        (ids["user"], ids["dt"], ids["thd"], ids["sensor_top"]),
    )
    run(
        """INSERT INTO SensorHVTailEncapsulationTable (glue_prepared_at,
        comment, files, valid, date_time_id, user_id, temp_humi_dew_id,
        sensor_id, jig_id, glue_part_A_id, glue_part_B_id, station_id)
        VALUES ('2025-01-01 08:00:00', '', NULL, 1, ?, ?, ?, ?, 1, 1, 1, 1)""",
        (ids["dt"], ids["user"], ids["thd"], ids["sensor_top"]),
    )
    # HV rows: hv_csv set (named-file arc) and NULL (its False arc).
    run(
        """INSERT INTO HVTable (hv_csv, files, comment, valid,
        date_time_id, user_id, station_id, sensor_id, temp_humi_dew_id)
        VALUES ('hv.csv', 'hv.png', 'c', 1, ?, ?, 1, ?, ?)""",
        (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
    )
    run(
        """INSERT INTO HVTable (hv_csv, files, comment, valid,
        date_time_id, user_id, station_id, sensor_id, temp_humi_dew_id)
        VALUES (NULL, NULL, 'c2', 1, ?, ?, 1, ?, ?)""",
        (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
    )
    # IV rows: dca_logfiles set (pulldown arc) and NULL (False arc +
    # loop-back), iv_csv NULL on the second row (its False arc).
    run(
        """INSERT INTO IVTable (iv_csv, files, comment, valid,
        dca_upload_flag, dca_logfiles, date_time_id, user_id,
        station_id, sensor_id, temp_humi_dew_id)
        VALUES ('iv.csv', 'iv.png', 'c', 1, 1, 'iv-a.log,iv-b.log', ?, ?, 1, ?, ?)""",
        (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
    )
    run(
        """INSERT INTO IVTable (iv_csv, files, comment, valid,
        dca_upload_flag, dca_logfiles, date_time_id, user_id,
        station_id, sensor_id, temp_humi_dew_id)
        VALUES (NULL, NULL, 'c2', 1, 0, NULL, ?, ?, 1, ?, ?)""",
        (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
    )
    # Needle metrology row: extra file + dca_logfiles (1073-1099).
    run(
        """INSERT INTO NeedleMetrologyTable (date_time_id, user_id,
        temp_humi_dew_id, sensor_gluing_id, jig_id, station_id, delta_x,
        delta_y, rotation, top_csv_file, bottom_csv_file, comment, valid,
        dca_upload_flag, files, dca_logfiles)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,1,'nm-extra.png','nm-dca.log')""",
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
            1,
        ),
    )
    run(
        """INSERT INTO SkeletonTestTable (gipht_version, lv_yml_file,
        arduino_yml_file, root_file, files, comment, valid, user_id,
        date_time_id, temp_humi_dew_id, skeleton_id, station_id)
        VALUES ('v1', 'l.yml', 'a.yml', 'r.root', 'st.png', 'c', 1,
        ?, ?, ?, ?, 1)""",
        (ids["user"], ids["dt"], ids["thd"], ids["skeleton"]),
    )
    # Pull test rows: excel + dca_logfiles arcs, and a NULL-excel row
    # (False arc + loop-back).
    run(
        """INSERT INTO PullTestTable (date_time_id, user_id,
        temp_humi_dew_id, hybrid_gluing_id, station_id, jig_id,
        quadrant, excel_file, comment, files, valid, dca_upload_flag,
        dca_logfiles)
        VALUES (?,?,?,?,?,?,?,?,?,?,1,1,'pt-dca.log')""",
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
    )
    run(
        """INSERT INTO PullTestTable (date_time_id, user_id,
        temp_humi_dew_id, hybrid_gluing_id, station_id, jig_id,
        quadrant, excel_file, comment, files, valid, dca_upload_flag,
        dca_logfiles)
        VALUES (?,?,?,?,?,?,?,?,?,?,1,0,NULL)""",
        (ids["dt"], ids["user"], ids["thd"], hg, 1, 1, "Q2", None, "c2", None),
    )
    run(
        """INSERT INTO WireBondingTable (hybrid_gluing_id, station_id,
        comment, files, valid, top_jig_id, bottom_jig_id, bond_wire_id,
        wire_bonder_wedge_tool_id, user_id, date_time_id,
        temp_humi_dew_id)
        VALUES (?,?,?,NULL,1,?,?,?,?,?,?,?)""",
        (
            hg,
            1,
            "c",
            ids["jig"]["wbf_top_jig_1"],
            ids["jig"]["wbf_bot_jig_1"],
            ids["bw"],
            ids["wwt"],
            ids["user"],
            ids["dt"],
            ids["thd"],
        ),
    )
    # Noise test rows: dca_logfiles pulldown (1770-1773) on the first,
    # NULL-dca loop-back on the second (mod_quick run).
    run(
        """INSERT INTO NoiseTestGiphtTable (date_time_id, user_id,
        temp_humi_dew_id, hybrid_gluing_id, station_id, gipht_version,
        run_type, test_type, test_path, comment, files, root_file,
        arduino_yml_file, hv_yml_file, lv_yml_file, iv_yml_file, valid,
        dca_upload_flag, dca_logfiles)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,1,'n-dca.log')""",
        (
            ids["dt"],
            ids["user"],
            ids["thd"],
            hg,
            1,
            "v1",
            "mod_final",
            "physics2s",
            "tp",
            "c",
            "ng.png",
            "n.root",
            "a.yml",
            "hv.yml",
            "lv.yml",
            "iv.yml",
        ),
    )
    run(
        """INSERT INTO NoiseTestGiphtTable (date_time_id, user_id,
        temp_humi_dew_id, hybrid_gluing_id, station_id, gipht_version,
        run_type, test_type, test_path, comment, files, root_file,
        arduino_yml_file, hv_yml_file, lv_yml_file, iv_yml_file, valid,
        dca_upload_flag, dca_logfiles)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,0,NULL)""",
        (
            ids["dt"],
            ids["user"],
            ids["thd"],
            hg,
            1,
            "v1",
            "mod_quick",
            "physics2s",
            "tp2",
            "c2",
            "ng2.png",
            None,
            None,
            None,
            None,
            None,
        ),
    )
    run(
        """INSERT INTO ModuleFinalTable (module_name, production_date,
        status, files, comment, valid, dca_upload_flag,
        status_dca_upload_flag, user_id, date_time_id, sensor_gluing_id)
        VALUES ('2S_18_5_NIS-11111', '2025-01-05', 'Assembled', NULL,
        '', 1, 1, 1, ?, ?, ?)""",
        (ids["user"], ids["dt"], ids["sensor_gluing"]),
    )
    run(
        """INSERT INTO ModuleEncapsulationTable (temp_humi_dew_id,
        date_time_id, user_id, hybrid_gluing_id, glue_part_A_id,
        glue_part_B_id, glue_prepared_at, encapsulation_side, jig_id,
        station_id, files, comment, valid)
        VALUES (?,?,?,?,?,?, '2025-01-03 08:00:00', 'Top', 1, 1, NULL,
        'c', 1)""",
        (ids["thd"], ids["dt"], ids["user"], hg, 1, 1),
    )
    run(
        """INSERT INTO BurninTestTable (run_start_date_time_id,
        run_start_user_id, station_id, run, run_status, iteration_plan,
        files, comment, valid, module1L_dca_upload_flag,
        module2L_dca_upload_flag, module3L_dca_upload_flag,
        module4L_dca_upload_flag, module5L_dca_upload_flag,
        module1R_dca_upload_flag, module2R_dca_upload_flag,
        module3R_dca_upload_flag, module4R_dca_upload_flag,
        module5R_dca_upload_flag, module1L_id)
        VALUES (?, ?, 1, 'r-vt', 'start', '1,2', NULL, 'c', 1,
        0,0,0,0,0,0,0,0,0,0, ?)""",
        (ids["dt"], ids["user"], hg),
    )
    run(
        """INSERT INTO ModuleEncapsulationGlueHeightTestTable
        (module_encapsulation_id, test_side, test_passed, height_test,
        jig_id, files, comment, valid, dca_upload_flag, user_id,
        date_time_id, temp_humi_dew_id)
        VALUES ((SELECT max(id) FROM ModuleEncapsulationTable), 'Top',
        1, '0.1', 1, NULL, 'c', 1, 1, ?, ?, ?)""",
        (ids["user"], ids["dt"], ids["thd"]),
    )
    run(
        """INSERT INTO ModuleAdditionalCommentTable (comment, files,
        valid, user_id, date_time_id, sensor_gluing_id)
        VALUES ('c', NULL, 1, ?, ?, ?)""",
        (ids["user"], ids["dt"], ids["sensor_gluing"]),
    )
    # --- end verbatim block (module/burnin slots above extended) ---

    # SensorHVTailPullTestTable: last missing step table for
    # get_sensor_process_summary + the 740-761 getter loop.
    run(
        """INSERT INTO SensorHVTailPullTestTable (comment, files,
        excel_file, status, status_history, valid, user_id, date_time_id,
        temp_humi_dew_id, sensor_id, station_id, jig_id)
        VALUES ('c', 'pt-file.png', 'pt-excel.xlsx', NULL, NULL,
        1, ?, ?, ?, ?, 1, 1)""",
        (ids["user"], ids["dt"], ids["thd"], ids["sensor_top"]),
    )
    # Raw-material receiver row with files: process_uploaded_files
    # branch of get_material_receiver_data.
    run(
        """INSERT INTO MaterialReceivingCommonTable (received_from,
        po_number, material_name, files, comment, valid, user_id,
        date_time_id, temp_humi_dew_id, station_id)
        VALUES ('CERN', 'PO-1', 'raw material', 'mr-photo.png', 'c', 1,
        ?, ?, ?, 1)""",
        (ids["user"], ids["dt"], ids["thd"]),
    )
    # dca_logfiles columns for SensorGluing/HybridGluing pulldowns.
    run(
        """UPDATE HybridGluingTable SET dca_logfiles='hg-dca.log'
        WHERE id = ?""",
        (hg,),
    )
    run(
        """UPDATE SensorGluingTable SET dca_logfiles='sg-dca.log'
        WHERE id = ?""",
        (ids["sensor_gluing"],),
    )
    # ElogTable rows for get_elog_data grouping and lookup legs.
    run(
        "INSERT INTO ElogTable (date_time_id, user_id, action,"
        " table_name, table_rows, remarks_material_receiver)"
        " VALUES (?, ?, 'added', 'SkeletonTestTable', ?, 'r')",
        (ids["dt"], ids["user"], str(ids["skeleton"])),
    )
    run(
        "INSERT INTO ElogTable (date_time_id, user_id, action,"
        " table_name, table_rows, remarks_material_receiver)"
        " VALUES (?, ?, 'added', 'KaptonGluingTable', '1', 'r')",
        (ids["dt"], ids["user"]),
    )
    run(
        "INSERT INTO ElogTable (date_time_id, user_id, action,"
        " table_name, table_rows, remarks_material_receiver)"
        " VALUES (?, ?, 'updated', 'PotatoTable', '1,2', NULL)",
        (ids["dt"], ids["user"]),
    )
    # PotatoTable rows keyed to the burnin row for get_burnin_test_data
    # Query 2 (RANK over grader_version, grouped per slot).
    run(
        """INSERT INTO PotatoTable (module_name, working_datetime,
        temperature, test_type, ph2acf_version, run_type,
        analysis_version, grader_version, grade, status, valid,
        problem_type, comment, dca_upload_flag, workflow_table,
        workflow_row)
        VALUES ('2S_18_5_NIS-11111', '2025-01-10 08:00:00', 20,
        'physics2s', 'v1', 'mod_final', 'an1', 'g1', 'A', 'ok', 1,
        NULL, 'c', 1, 'BurninTestTable', 1)""",
        (),
    )
    run(
        """INSERT INTO PotatoTable (module_name, working_datetime,
        temperature, test_type, ph2acf_version, run_type,
        analysis_version, grader_version, grade, status, valid,
        problem_type, comment, dca_upload_flag, workflow_table,
        workflow_row)
        VALUES ('2S_18_5_NIS-11111', '2025-01-10 09:00:00', 20,
        'physics2s', 'v1', 'mod_final', 'an1', 'g2', 'B', 'ok', 1,
        NULL, 'c2', 0, 'BurninTestTable', 1)""",
        (),
    )
    # Third sensor with orientation (so get_sensor_process_summary finds
    # it) but wired into no SensorGluing row: module_id resolves None and
    # the 'Sensor Gluing' query is skipped via the 2195 continue.
    run(
        """INSERT INTO SensorTable (sensor_id, sensor_position,
        sensor_orientation, valid, used, dca_upload_flag,
        status_dca_upload_flag, material_receiver_common_id)
        VALUES ('S-ORPHAN', NULL, 'Not Rotated', 1, 0, 0, 0, ?)""",
        (ids["mrc"],),
    )
    conn.commit()
    conn.close()
    yield app_env, ids
    with app_env.app.app_context():
        app_env.db.session.remove()


# ------------------ download_* helpers ------------------

DOWNLOADS = [
    ("download_material_receiver_file", vt.MATERIAL_UPLOAD_FOLDER),
    ("download_kapton_gluing_file", vt.KAPTON_GLUING_UPLOAD_FOLDER),
    (
        "download_sensor_hv_tail_encapsulation_file",
        vt.SENSOR_HV_TAIL_ENCAPSULATION_UPLOAD_FOLDER,
    ),
    (
        "download_sensor_hv_tail_pull_test_file",
        vt.SENSOR_HV_TAIL_PULL_TEST_UPLOAD_FOLDER,
    ),
    ("download_sensor_hv_isolation_file", vt.HV_UPLOAD_FOLDER),
    ("download_sensor_iv_file", vt.IV_UPLOAD_FOLDER),
    ("download_sensor_gluing_file", vt.SENSOR_GLUING_UPLOAD_FOLDER),
    ("download_needle_metrology_file", vt.NEEDLE_METROLOGY_UPLOAD_FOLDER),
    ("download_skeleton_test_file", vt.SKELETON_TEST_UPLOAD_FOLDER),
    ("download_hybrid_gluing_file", vt.HYBRID_GLUING_UPLOAD_FOLDER),
    ("download_pull_test_file", vt.PULL_TEST_UPLOAD_FOLDER),
    ("download_wire_bonding_file", vt.WIRE_BONDING_UPLOAD_FOLDER),
    ("download_module_encapsulation_file", vt.MODULE_ENCAPSULATION_UPLOAD_FOLDER),
    (
        "download_module_encapsulation_glue_height_file",
        vt.MODULE_ENCAPSULATION_UPLOAD_FOLDER,
    ),
    ("download_noise_test_file", vt.NOISE_TEST_UPLOAD_FOLDER),
    ("download_burnin_file", vt.BURNIN_TEST_UPLOAD_FOLDER),
    ("download_elog_file", vt.ELOG_UPLOAD_FOLDER),
    (
        "download_module_additional_comment_file",
        "DATABASE/UPLOADS/module_additional_comment_resources/",
    ),
    (
        "download_sensor_hv_tail_bonding_file",
        vt.SENSOR_HV_TAIL_BONDING_UPLOAD_FOLDER,
    ),
]


DCA_LOGS = [
    ("download_sensor_iv_dca_logs", vt.DCA_LOGS_SENSOR_IV),
    ("download_sensor_gluing_dca_logs", vt.DCA_LOGS_SENSOR_GLUING),
    ("download_module_metrology_dca_logs", vt.DCA_LOGS_NEEDLE_METROLOGY),
    ("download_hybrid_gluing_dca_logs", vt.DCA_LOGS_HYBRID_GLUING),
    ("download_pull_test_dca_logs", vt.DCA_LOGS_PULL_TEST),
    ("download_noise_test_dca_logs_file", vt.DCA_LOGS_NOISE_TEST),
]


@pytest.mark.parametrize("func_name, folder", DOWNLOADS, ids=[d[0] for d in DOWNLOADS])
def test_download_helpers_hit_and_miss(app_env, func_name, folder):
    """Existing file -> 200 attachment response; missing -> 404 tuple."""
    os.makedirs(folder, exist_ok=True)
    fname = "f.png"
    with open(os.path.join(folder, fname), "w") as f:
        f.write("payload")
    func = getattr(vt, func_name)

    assert func("no_such_file.png") == ("File Not Found", 404)

    with app_env.app.test_request_context():
        resp = func(fname)
    assert resp.status_code == 200
    assert resp.direct_passthrough


@pytest.mark.parametrize("func_name, folder", DCA_LOGS, ids=[d[0] for d in DCA_LOGS])
def test_dca_logs_downloaders_hit_and_miss(app_env, func_name, folder):
    """dca_logs downloaders: found -> send_from_directory, missing ->
    ('File Not Found', 404)."""
    os.makedirs(folder, exist_ok=True)
    fname = "a.log"
    with open(os.path.join(folder, fname), "w") as f:
        f.write("log data")

    func = getattr(vt, func_name)
    assert func("no_such_file.log") == ("File Not Found", 404)
    with app_env.app.test_request_context():
        resp = func(fname)
    assert resp.status_code == 200
    assert "a.log" in resp.headers["Content-Disposition"]


def test_serve_uploaded_file_inline(app_env):
    """?inline=1 serves the same file without the attachment header."""
    os.makedirs(vt.MATERIAL_UPLOAD_FOLDER, exist_ok=True)
    with open(os.path.join(vt.MATERIAL_UPLOAD_FOLDER, "in.png"), "w") as f:
        f.write("data")
    with app_env.app.test_request_context("/?inline=1"):
        resp = vt.serve_uploaded_file(vt.MATERIAL_UPLOAD_FOLDER, "in.png")
    assert resp.status_code == 200
    assert "inline" in resp.headers["Content-Disposition"]


# ------------------ get_station_info_for_viewer clamps ------------------


def test_get_station_info_clamps(seeds):
    """clamps page<1/per_page<1, returns [] past the end with total intact."""

    # page<1 and per_page<1 both clamp; first station is the newest.
    data, total = vt.get_station_info_for_viewer(page=0, per_page=0)
    assert data[0]["station_name"] == "burnin_1"
    assert total >= 8

    # page past the end -> empty items, total unchanged.
    data, total = vt.get_station_info_for_viewer(page=99, per_page=1)
    assert data == []
    assert total >= 8

    # concrete second page content.
    page2, total2 = vt.get_station_info_for_viewer(page=2, per_page=1)
    assert len(page2) == 1
    assert total2 == total


# ------------------ get_undetached_ids and friends ------------------


def test_get_undetached_ids_used_rows(seeds):
    """includes a used=1 sensor id in the undetached-ids lookup."""

    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute("UPDATE SensorTable SET used=1 WHERE id=?", (seeds[1]["sensor_top"],))
    conn.commit()
    conn.close()
    out = vt.get_undetached_ids("SensorTable")
    assert seeds[1]["sensor_top"] in out


def test_get_id_from_name_jig(seeds):
    """finds a jig by id value via the default-column path, None on a miss."""

    # default-column path (JigTable lookup by primary id value).
    assert vt.get_id_from_name("sgf_jig_1", "JigTable") is not None
    assert vt.get_id_from_name("no-such-jig", "JigTable") is None


# ------------------ get_part_history_table ------------------


def _by_row_id(table):
    """Index get_part_history_table rows by their first column (row id)."""
    return {row[0]: row for row in vt.get_part_history_table(table)}


def test_get_part_history_table_flat_branch(seeds):
    """Multi-attach history with a Detach entry and an Invalidate pair:
    detach entries are dropped outright (no pairing on this branch), the
    Invalidate line removes the entry it cancels."""
    app_env, ids = seeds
    hist_a = (
        "Attach in <SensorGluingTable|49> 2S_18_5_NIS-10042"
        " at 2025-09-08 16:15\n"
        "Attach in <SensorGluingTable|50> EXTRA-A at 2025-09-09 16:15\n"
        "Invalidate <SensorGluingTable|50> at 2025-09-09 16:20\n"
        "Detach in <SensorGluingTable|49> 2S_18_5_NIS-10042"
        " at 2025-09-10 16:15"
    )
    hist_b = (
        "Attach in <SensorGluingTable|60> FIRST-B at 2025-09-01 10:00\n"
        "Attach in <SensorGluingTable|61> SECOND-B at 2025-09-02 10:00"
    )
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    # used=1: current = last attach; the Detach entry is simply skipped,
    # so the first attach still shows in previous.
    conn.execute(
        "UPDATE ModuleCarrierTable SET parent_history=?, used=1 WHERE id=?",
        (hist_a, ids["mc"]),
    )
    # used=0: current None, every attach lands in previous, descending.
    conn.execute(
        "UPDATE MainBridgeTable SET parent_history=?, used=0 WHERE id=?",
        (hist_b, ids["mb_l"]),
    )
    # Invalidate first-line edge: nothing to pop (287->289 false arc).
    conn.execute(
        "UPDATE StumpBridgeTable SET parent_history=?, used=0 WHERE id=?",
        (
            "Invalidate <SensorGluingTable|9> at 2025-09-01 10:00\n"
            "Attach in <SensorGluingTable|10> SB-X at 2025-09-02 10:00",
            ids["sb"],
        ),
    )
    conn.commit()
    conn.close()

    mc = _by_row_id("ModuleCarrierTable")[ids["mc"]]
    assert mc[1] == "2S_18_5_NIS-10042"  # current = surviving attach
    assert mc[3] == []  # EXTRA-A was removed by its Invalidate; Detach keeps nothing

    mb = _by_row_id("MainBridgeTable")[ids["mb_l"]]
    assert mb[1] is None
    assert mb[3] == ["SECOND-B", "FIRST-B"]

    sb = _by_row_id("StumpBridgeTable")[ids["sb"]]
    assert sb[1] is None
    assert sb[3] == ["SB-X"]

    # unknown table -> empty list (else: pass).
    assert vt.get_part_history_table("NoSuchTable") == []


def test_get_part_history_table_ref_branch(seeds):
    """capture_ref branch: refs resolve through HybridGluingTable
    skeleton_id -> module_id, formatted '<module> --> <name>'."""
    app_env, ids = seeds
    hist_mixed = (
        "Attach in <SkeletonTable|{skel}> NAME-REAL"
        " at 2025-09-08 16:15\n"
        "Attach in <SkeletonTable|999999> NAME-GHOST"
        " at 2025-09-09 16:15"
    ).format(skel=ids["skeleton"])
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    # used=1: current shows the resolved module of the LAST attach.
    conn.execute(
        "UPDATE FEHTable SET parent_history=?, used=1 WHERE id=?",
        (hist_mixed, ids["feh_l"]),
    )
    # used=0 with an unresolved ref: current None, 'None --> ...' prev.
    conn.execute(
        "UPDATE FEHTable SET parent_history=?, used=0 WHERE id=?",
        (hist_mixed, ids["feh_r"]),
    )
    conn.execute(
        "UPDATE VTRxTable SET parent_history=?, used=0 WHERE id=?",
        (hist_mixed, ids["vtrx"]),
    )
    conn.commit()
    conn.close()

    feh = _by_row_id("FEHTable")
    # current = LAST attach (the ghost ref resolves to None); previous
    # holds the resolved module for the real ref (descending order).
    assert feh[ids["feh_l"]][1] == "None --> NAME-GHOST"
    assert feh[ids["feh_l"]][3] == ["2S_18_5_NIS-11111 --> NAME-REAL"]
    # used=0: current None; previous descends, both formatted.
    assert feh[ids["feh_r"]][1] is None
    assert feh[ids["feh_r"]][3] == [
        "None --> NAME-GHOST",
        "2S_18_5_NIS-11111 --> NAME-REAL",
    ]
    vtrx = _by_row_id("VTRxTable")[ids["vtrx"]]
    assert vtrx[1] is None
    assert vtrx[3] == [
        "None --> NAME-GHOST",
        "2S_18_5_NIS-11111 --> NAME-REAL",
    ]


def test_strip_invalidated_lines_back_to_back(app_env):
    """Leading Invalidate (nothing to pop -> 287 false arc), then a
    second Invalidate right after a pop: both no-ops, not errors."""
    cleaned = vt.strip_invalidated_lines(
        "Invalidate <SensorGluingTable|1> at 2025-01-01 10:00\n"
        "Attach in <SensorGluingTable|2> X at 2025-01-01 11:00\n"
        "Invalidate <SensorGluingTable|3> at 2025-01-01 12:00\n"
        "Invalidate <SensorGluingTable|4> at 2025-01-01 13:00\n"
        "Attach in <SensorGluingTable|5> Y at 2025-01-01 14:00"
    )
    # The leading Invalidate finds an empty buffer (287 false arc) and
    # drops itself; the pop leaves empty so the next Invalidate is a
    # no-op too.
    assert cleaned == ["Attach in <SensorGluingTable|5> Y at 2025-01-01 14:00"]


def test_parse_history_entries_capture_ref_false(app_env):
    """capture_ref=False: plain pattern + ref None leg."""
    entries = vt.parse_history_entries(
        "Attach in <SensorGluingTable|1> AName at 2025-01-01 10:00",
        capture_ref=False,
    )
    assert entries == [{"letter": "A", "ref": None, "name": "AName"}]


# ------------------ split_module_name ------------------


def test_split_module_name_arcs(app_env, monkeypatch):
    """covers misaligned-name, dash, digit, and literal-NIS branches."""

    # isolate the module-global set: no cross-test pollution.
    monkeypatch.setattr(vt, "_MISALIGNED_MODULE_NAMES", set())

    assert vt.split_module_name("") == ("", "")
    # misaligned name: first call adds it to the set (103)...
    assert vt.split_module_name("SEH_X") == ("", "SEH_X")
    # ...the second call takes the in-set branch.
    assert vt.split_module_name("SEH_X") == ("", "SEH_X")
    # NOTE: the `2S_18_C_NIS-` return at line 91 is dead code — the
    # dash branch below it fires first for "2S_18_5_NIS-11111" too
    # (rsplit once). Assert the actual behavior.
    assert vt.split_module_name("2S_18_5_NIS-11111") == (
        "2S_18_5_NIS-",
        "11111",
    )
    # Only an input matching ^2S_18_[^_]+-NIS *without* a further dash
    # would take the literal branch; construct one: 2S_18_5NIS? no.
    # Verify: the regex ^2S_18_[^_]+-NIS matches '2S_18_5_NIS-11111'
    # ([^_]+ = '5', then '-NIS' must literally follow; here '5' is
    # followed by '_NIS', so no match) — branch unreachable for real
    # ids; covered indirectly below.
    assert vt.split_module_name("2S_18_5-NIS") == ("2S_18_C_NIS-", "2S_18_5-NIS")
    # dash branch: prefix keeps the dash; empty suffix -> whole name.
    assert vt.split_module_name("PART-01") == ("PART-", "01")
    assert vt.split_module_name("PART-") == ("PART-", "PART-")
    # digit branch: no dash, trailing digits split off.
    assert vt.split_module_name("PART7") == ("PART", "7")
    assert vt.split_module_name("PART") == ("", "PART")


# ------------------ getter named-file / dca-pulldown arcs ------------------


def test_get_sensor_iv_tests_variants(seeds):
    """labels IV named files and dca-logfile urls; None/[] when absent."""

    rows = vt.get_sensor_iv_tests()
    with_csv = [r for r in rows if r["id"] == 1][0]
    assert with_csv["named_files"][0]["label"] == "IV CSV File"
    assert with_csv["dca_logfiles"][0]["name"] == "iv-a.log"
    assert with_csv["dca_logfiles"][0]["url"].startswith(
        "/download_sensor_iv_dca_logs_file/"
    )
    assert with_csv["dca_logfiles"][1]["url"].endswith("iv-b.log")
    without = [r for r in rows if r["id"] == 2][0]
    assert without["named_files"] == []
    assert without["dca_logfiles"] is None


def test_get_sensor_hv_isolation_variants(seeds):
    """returns both HV rows, with [] named_files when hv_csv is unset."""

    rows = vt.get_sensor_hv_isolation_tests()
    assert rows, "both HV rows must be returned"
    without_csv = [r for r in rows if r["id"] == 2][0]
    assert without_csv["named_files"] == []


def test_get_hv_tail_pull_test_named_files(seeds):
    """builds an Excel File named-file entry for the HV tail pull test row."""

    rows = vt.get_sensor_hv_tail_pull_test()
    assert rows, "SensorHVTailPullTestTable row must be returned"
    row = rows[0]
    assert row["named_files"][0]["label"] == "Excel File"
    assert row["named_files"][0]["url"].endswith("pt-excel.xlsx")


def test_get_pull_test_data_variants(seeds):
    """labels pull-test Excel named files and dca urls; empty when unset."""

    rows = vt.get_pull_test_data()
    with_excel = [r for r in rows if r["test_id"] == 1][0]
    assert with_excel["named_files"][0]["label"] == "Excel File"
    assert with_excel["dca_logfiles"][0]["url"].startswith(
        "/download_pull_test_dca_logs_file/"
    )
    plain = [r for r in rows if r["test_id"] == 2][0]
    assert plain["named_files"] == []
    assert plain["dca_logfiles"] is None


def test_get_needle_metrology_files(seeds):
    """builds both csv named-file labels, all_files, and metrology dca urls."""

    rows = vt.get_needle_metrology()
    row = rows[0]
    # both top/bottom csv names present -> both named-file entries.
    labels = {f["label"] for f in row["named_files"]}
    assert labels == {"Top Csv File", "Bottom Csv File"}
    assert row["all_files"][0]["name"] == "nm-extra.png"
    assert row["dca_logfiles"][0]["url"].startswith(
        "/download_module_metrology_dca_logs_file/"
    )


def test_get_noise_test_variants(seeds):
    """builds noise-test dca urls; rows without dca logs stay falsy."""

    rows = vt.get_noise_test()
    with_dca = [r for r in rows if r["test_id"] == 1][0]
    assert with_dca["dca_logfiles"][0]["url"].startswith(
        "/download_noise_test_dca_logs_file/"
    )
    quick = [r for r in rows if r["test_id"] == 2][0]
    # No dca_logfiles on this row: the getter leaves the raw None as-is.
    assert not quick["dca_logfiles"]
    assert quick["run_type"] == "mod_quick"


def test_get_hybrid_gluing_dca_pulldown(seeds):
    """builds hybrid-gluing dca-logfile pulldown urls for the seeded row."""

    rows = vt.get_hybrid_gluing()
    row = [r for r in rows if r["test_id"] == seeds[1]["hybrid_gluing"]][0]
    assert row["dca_logfiles"][0]["url"].startswith(
        "/download_hybrid_gluing_dca_logs_file/"
    )


def test_get_skeleton_tests_fetch_only(seeds):
    """fetch_only_skeleton=True yields all skeletons, default free only."""

    rows = vt.get_skeleton_tests(fetch_only_skeleton=True)
    names = {r["skeleton_skeleton_id"] for r in rows}
    assert {"SKEL_FREE_1", "SKEL_FREE_2"} <= names
    test_rows = vt.get_skeleton_tests()
    assert {r["skeleton_skeleton_id"] for r in test_rows} == {"SKEL_FREE_1"}


# ------------------ material receivers / elog / summaries ------------------


def test_get_material_receiver_data_categories(seeds):
    """assigns Sensor/Unknown categories and builds material file urls."""

    rows = vt.get_material_receiver_data()
    # the seed_full_chain MRC carries sensors -> 'Sensor' category.
    assert any(r["category"] == "Sensor" for r in rows)
    # childless raw-material row -> 'Unknown', with file url built.
    mrc = [r for r in rows if r["material_name"] == "raw material"][0]
    assert mrc["category"] == "Unknown"
    assert mrc["all_files"][0]["url"].startswith("/download_material_file/")


def test_get_elog_data_groups(seeds):
    """groups elog rows into a list including a "1,2" table_rows entry."""

    rows = vt.get_elog_data()
    assert isinstance(rows, list)
    assert any(r.get("table_rows") == "1,2" for r in rows)


def test_get_sensor_process_summary_chain(seeds):
    """lists every seeded top-sensor process with workflow-viewer urls."""

    summary = vt.get_sensor_process_summary("S-TOP")
    processes = {s["process"] for s in summary}
    assert {
        "Kapton Gluing",
        "Sensor HV Tail Bonding",
        "Sensor HV Tail Encapsulation",
        "Sensor HV Tail Pull Test",
        "Sensor-Kapton HV Isolation Test",
        "Sensor IV Test",
        "Sensor Gluing",
    } <= processes
    kg = [s for s in summary if s["process"] == "Kapton Gluing"][0]
    assert kg["url"].startswith(
        "/workflow_viewer?workflow_name=Kapton+Gluing&sensor_id=S-TOP"
    )


def test_get_sensor_process_summary_early_returns(seeds):
    """returns [] for unknown/orphan sensors, records for chained ones."""

    # unknown sensor name -> early empty leg.
    assert vt.get_sensor_process_summary("NO-SUCH-SENSOR") == []
    # known sensor wired into the chain returns records for its steps.
    summary = vt.get_sensor_process_summary("S-BOT")
    assert isinstance(summary, list)
    assert "Sensor HV Tail Encapsulation" in {s["process"] for s in summary}
    # orphan sensor (no SensorGluing row): every workflow query finds
    # nothing while the None module_id skips the 'Sensor Gluing' entry.
    orphan = vt.get_sensor_process_summary("S-ORPHAN")
    assert orphan == []


def test_get_burnin_test_data_potato_slots(seeds):
    """ranks burnin slots to the newest grader; coercing flags/NULLs."""

    rows = vt.get_burnin_test_data()
    assert len(rows) == 1
    row = rows[0]
    # module1L slot matches the HybridGluingTable row; the potato rows
    # share workflow_row=1 so the RANK window (grader_version DESC)
    # keeps only the newest grader ('g2' -> grade B).
    assert row["module1L_id"] == "2S_18_5_NIS-11111"
    slots = row["module1L"]
    assert [p["grade"] for p in slots] == ["B"]
    assert slots[0]["dca_upload_flag"] is False
    # every other slot is -> [].
    assert row["module2L"] == []
    # flags are coerced to bool and NULL stop date renders empty.
    assert row["module1L_dca_upload_flag"] is False
    assert row["run_stop_date_time"] == ""
    assert row["run_stop_user"] == "Unknown User"


def test_get_module_comments_smoke(seeds):
    """module comments are lists; datetime strings parse or hit None."""
    out = vt.get_module_comments("2S_18_5_NIS-11111")
    assert isinstance(out, list)
    assert isinstance(vt.get_module_comments(), list)
    # _parse_datetime_safe: empty/N/A, unparseable garbage, and both
    # formats (second passes the %H:%M fallback via the except loop).
    assert vt._parse_datetime_safe("") is None
    assert vt._parse_datetime_safe("N/A") is None
    assert vt._parse_datetime_safe("garbage") is None
    assert vt._parse_datetime_safe("2025-01-01 10:00:00") is not None
    assert vt._parse_datetime_safe("2025-01-01 10:00") is not None
