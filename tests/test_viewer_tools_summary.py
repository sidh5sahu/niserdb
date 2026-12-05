"""Stage 7.7: viewer_tools process-summary/elogs residuals and loop-back arcs.

Extends the Wave-1 seeding grid (tests/test_viewer_tools_files.py, recipes
copied verbatim) with the rows the remaining arcs need:

- a hybrid-gluing-friendly second chain (Skeleton-HybridGluing on the same
  SensorGluingTable row) plus bare symmetric-parents parts, covering the
  symmetric-parents legs of get_elog_data's BurninTestTable/HVTable/
  IVTable/... builders and the 1063->1062 needle-metrology loop-back;
- a second SensorHVTailPullTestTable row with a NULL excel_file closing the
  746->756 NULL-excel loop-back arc;
- a comment-bearing row in every MODULE_COMMENT_QUERIES table plus rows with
  empty/whitespace comments and unparseable datetimes for the
  get_module_comments skip/dedupe/continue legs (2726, 2740);
- ElogTable rows for get_elog_data: builder-mapped tables, an unknown
  table_name (mapping-None legs), integer and non-integer table_rows
  (3271-3280 int/str lookup arcs), a NULL-remarks unmapped-table row,
  the BurninTestTable dict-chain (3282-3288: plain slot-labeled names vs
  dca actions rewritten by format_burnin_dca_action); a corrupt-DB test
  drives the outer sqlite3.Error handler and the finally block's
  None-cursor guards (3296->3298, 3298->3300) of get_elog_data.
"""

import sqlite3

import pytest

from tests import factories
import utilities.viewer_tools as vt

MODULE = "2S_18_5_NIS-11111"
DB = "DATABASE/DB/nisers.db"


@pytest.fixture
def summary_seeds(app_env):
    """seed_full_chain + the Wave-1 grid + rows for the residual arcs."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        from database_tables import SensorTable

        # get_sensor_process_summary only matches sensors with a
        # non-NULL orientation (recipe from test_workflow_viewer_sweep).
        for sid in (ids["sensor_top"], ids["sensor_bot"]):
            row = app_env.db.session.get(SensorTable, sid)
            row.sensor_orientation = "Not Rotated"
        app_env.db.session.commit()
    conn = sqlite3.connect(DB)
    hg = ids["hybrid_gluing"]
    sg1 = ids["sensor_gluing"]
    sk1 = ids["skeleton"]

    def run(sql, args=()):
        """Execute one raw-sqlite insert against the seeded nisers.db.

        Args:
            sql: SQL statement with ``?`` placeholders.
            args: Tuple of values bound to the placeholders.

        Returns:
            None
        """
        conn.execute(sql, args)

    # --- verbatim recipes from tests/test_viewer_tools_files.py ---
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
    run(
        """INSERT INTO IVTable (iv_csv, files, comment, valid,
        dca_upload_flag, dca_logfiles, date_time_id, user_id,
        station_id, sensor_id, temp_humi_dew_id)
        VALUES ('iv.csv', 'iv.png', '', 1, 1, 'iv-a.log,iv-b.log', ?, ?, 1, ?, ?)""",
        (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
    )
    # Needle metrology rows: one fully populated, one with NULL csv files
    # (both 1063 loop legs continue) and NULL dca_logfiles.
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
            sg1,
            1,
            1,
            0.1,
            0.2,
            0.5,
            "t.csv",
            "b.csv",
            "nm comment",
            1,
        ),
    )
    run(
        """INSERT INTO NeedleMetrologyTable (date_time_id, user_id,
        temp_humi_dew_id, sensor_gluing_id, jig_id, station_id, delta_x,
        delta_y, rotation, top_csv_file, bottom_csv_file, comment, valid,
        dca_upload_flag, files, dca_logfiles)
        VALUES (?,?,?,?,?,?,0.1,0.2,0.5,NULL,NULL,NULL,1,0,NULL,NULL)""",
        (ids["dt"], ids["user"], ids["thd"], sg1, 1, 1),
    )
    run(
        """INSERT INTO SkeletonTestTable (gipht_version, lv_yml_file,
        arduino_yml_file, root_file, files, comment, valid, user_id,
        date_time_id, temp_humi_dew_id, skeleton_id, station_id)
        VALUES ('v1', 'l.yml', 'a.yml', 'r.root', 'st.png', 'c', 1,
        ?, ?, ?, ?, 1)""",
        (ids["user"], ids["dt"], ids["thd"], sk1),
    )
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
        """INSERT INTO ModuleEncapsulationGlueHeightTestTable
        (module_encapsulation_id, test_side, test_passed, height_test,
        jig_id, files, comment, valid, dca_upload_flag, user_id,
        date_time_id, temp_humi_dew_id)
        VALUES ((SELECT max(id) FROM ModuleEncapsulationTable), 'Top',
        1, '0.1', 1, NULL, 'c', 1, 1, ?, ?, ?)""",
        (ids["user"], ids["dt"], ids["thd"]),
    )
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
            "noise comment with words",
            "ng.png",
            "n.root",
            "a.yml",
            "hv.yml",
            "lv.yml",
            "iv.yml",
        ),
    )
    # --- end verbatim block ---

    # A second HybridGluing chain on skeleton2/sensor_gluing2: the SAME
    # DateTimeTable row is reused, so d.working_datetime is non-NULL and
    # get_module_process_summary's per-process loops iterate second rows
    # (loop-back arcs after the first append across all 22 queries).
    run(
        """INSERT INTO HybridGluingTable (module_id, sensor_gluing_id,
        skeleton_id, glue_part_A_id, glue_part_B_id, glue_prepared_at,
        station_id, jig_id, user_id, date_time_id, temp_humi_dew_id,
        valid, dca_upload_flag, used)
        VALUES (?, ?, ?, ?, ?, '2025-01-02 08:00:00', ?, ?, ?, ?, ?, 1, 0, 0)""",
        (
            MODULE,
            ids["sensor_gluing2"],
            ids["skeleton2"],
            1,
            1,
            1,
            ids["jig"]["hgf_jig_1"],
            ids["user"],
            ids["dt"],
            ids["thd"],
        ),
    )
    # Bare parts used in NO gluing rows (hybrid-gluing-friendly): the
    # burnin symmetrical-parents SQL joins parent-histories and produces
    # NULL-key (falsy value) rows hitting the filter legs at 3051/3064.
    run(
        """INSERT INTO MainBridgeTable (main_bridge_id, valid, used,
        material_receiver_common_id) VALUES ('MBL-ORPHAN', 1, 0, ?)""",
        (ids["mrc"],),
    )
    run(
        """INSERT INTO SEHTable (seh_id, valid, used, soldered,
        soldered_upload_flag, dca_upload_flag, detach_dca_upload_flag,
        status_dca_upload_flag, material_receiver_common_id)
        VALUES ('SEH-ORPHAN', 1, 0, 0, 0, 0, 0, 0, ?)""",
        (ids["mrc"],),
    )

    # Comment-bearing rows for get_module_comments' MODULE_COMMENT_QUERIES,
    # plus whitespace/unparseable variants for the skip and seen_entries
    # arcs. KaptonGluingTable gets two rows: one real comment and one
    # blank (2725-2726 continue), giving both inner-loop legs.
    run(
        """INSERT INTO KaptonGluingTable (glue_prepared_at, cooling_point,
        files, comment, valid, dca_upload_flag, date_time_id, user_id,
        temp_humi_dew_id, sensor_id, glue_part_A_id, glue_part_B_id,
        kapton_long_strips_id, kapton_short_strips_id, jig_id, station_id)
        VALUES ('2025-01-01 09:00:00', 5, 'k2.png', '   ', 1, 0, ?, ?, ?, ?,
        1, 1, 1, 1, 1, 1)""",
        (ids["dt"], ids["user"], ids["thd"], ids["sensor_top"]),
    )
    run(
        """UPDATE SkeletonTable SET comment='skeleton prep comment'
        WHERE id = ?""",
        (sk1,),
    )
    run(
        """INSERT INTO SkeletonTestTable (gipht_version, lv_yml_file,
        arduino_yml_file, root_file, files, comment, valid, user_id,
        date_time_id, temp_humi_dew_id, skeleton_id, station_id)
        VALUES ('v1', 'l2.yml', NULL, 'r2.root', NULL, 'skeleton test
        comment', 1, ?, ?, ?, ?, 1)""",
        (ids["user"], ids["dt"], ids["thd"], sk1),
    )
    # Fresh sensors for the 'other' module row so its sensor-keyed
    # workflow rows don't multiply the MODULE joins.
    for nm in ("S-OTHA", "S-OTHB"):
        run(
            """INSERT INTO SensorTable (sensor_id, sensor_position,
            sensor_orientation, valid, used, dca_upload_flag,
            status_dca_upload_flag, material_receiver_common_id)
            VALUES (?, NULL, 'Not Rotated', 1, 0, 0, 0, ?)""",
            (nm, ids["mrc"]),
        )
    oth_a = conn.execute(
        "SELECT id FROM SensorTable WHERE sensor_id='S-OTHA'"
    ).fetchone()[0]
    oth_b = conn.execute(
        "SELECT id FROM SensorTable WHERE sensor_id='S-OTHB'"
    ).fetchone()[0]
    # SensorGluing comment rows: one on the chain's own module (MODULE)
    # and one on a separate module id ('other').
    run(
        """UPDATE SensorGluingTable SET comment='sensor gluing comment'
        WHERE id = ?""",
        (sg1,),
    )
    run(
        """INSERT INTO SensorGluingTable (comment, valid, date_time_id,
        user_id, temp_humi_dew_id, top_sensor_id, bottom_sensor_id,
        main_bridge_L_id, main_bridge_R_id, stump_bridge_seh_id,
        stump_bridge_gb_id, jig_id, station_id, module_carrier_id,
        module_id, module_spacing, cooling_point, glue_prepared_at,
        glue_part_A_id, glue_part_B_id, dca_upload_flag, used)
        VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'other',
        1, 5, '2025-01-01 08:00:00', 1, 1, 0, 0)""",
        (
            "sensor gluing other comment",
            ids["dt"],
            ids["user"],
            ids["thd"],
            oth_a,
            oth_b,
            ids["mb_l"],
            ids["mb_r"],
            ids["sb"],
            ids["sb"],
            ids["jig"]["sgf_jig_1"],
            ids["station"]["center_assembly_1"],
            ids["mc"],
        ),
    )
    run(
        """INSERT INTO NeedleMetrologyTable (date_time_id, user_id,
        temp_humi_dew_id, sensor_gluing_id, jig_id, station_id, delta_x,
        delta_y, rotation, top_csv_file, bottom_csv_file, comment, valid,
        dca_upload_flag, files, dca_logfiles)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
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
            "t2.csv",
            "b2.csv",
            "needle comment two",
            1,
            0,
            None,
            None,
        ),
    )
    # HybridGluingTable comment for comments queries: reuse the second HG
    # chain plus one more comment carrier.
    run(
        """INSERT INTO HybridGluingTable (module_id, comment,
        sensor_gluing_id, skeleton_id, glue_part_A_id, glue_part_B_id,
        glue_prepared_at, station_id, jig_id, user_id, date_time_id,
        temp_humi_dew_id, valid, dca_upload_flag, used)
        VALUES (?, ?, ?, ?, ?, ?, '2025-01-03 08:00:00', ?, ?, ?, ?, ?,
        1, 0, 0)""",
        (
            MODULE,
            "hybrid gluing comment",
            ids["sensor_gluing2"],
            ids["skeleton2"],
            1,
            1,
            ids["station"]["center_assembly_1"],
            ids["jig"]["hgf_jig_1"],
            ids["user"],
            ids["dt"],
            ids["thd"],
        ),
    )
    # The HybridGluingTable comment row's id feeds PullTest/WireBond/
    # ModuleEncapsulation/Noise/GlueHeightTest comment rows through
    # hybrid_gluing_id=secondRow.
    run(
        """INSERT INTO PullTestTable (date_time_id, user_id,
        temp_humi_dew_id, hybrid_gluing_id, station_id, jig_id,
        quadrant, excel_file, comment, files, valid, dca_upload_flag,
        dca_logfiles)
        VALUES (?, ?, ?, (SELECT max(id) FROM HybridGluingTable), 1, 1,
        'Q1', NULL, 'pull test comment', NULL, 1, 0, NULL)""",
        (ids["dt"], ids["user"], ids["thd"]),
    )
    run(
        """INSERT INTO WireBondingTable (hybrid_gluing_id, station_id,
        comment, files, valid, top_jig_id, bottom_jig_id, bond_wire_id,
        wire_bonder_wedge_tool_id, user_id, date_time_id,
        temp_humi_dew_id)
        VALUES ((SELECT max(id) FROM HybridGluingTable), 1,
        'wire bonding comment', NULL, 1, ?, ?, ?, ?, ?, ?, ?)""",
        (
            ids["jig"]["wbf_top_jig_1"],
            ids["jig"]["wbf_bot_jig_1"],
            ids["bw"],
            ids["wwt"],
            ids["user"],
            ids["dt"],
            ids["thd"],
        ),
    )
    run(
        """INSERT INTO ModuleEncapsulationTable (temp_humi_dew_id,
        date_time_id, user_id, hybrid_gluing_id, glue_part_A_id,
        glue_part_B_id, glue_prepared_at, encapsulation_side, jig_id,
        station_id, files, comment, valid)
        VALUES (?, ?, ?, (SELECT max(id) FROM HybridGluingTable), ?,
        ?, '2025-01-04 08:00:00', 'Bottom', 1, 1, NULL,
        'module encapsulation comment', 1)""",
        (ids["thd"], ids["dt"], ids["user"], 1, 1),
    )
    run(
        """INSERT INTO ModuleEncapsulationGlueHeightTestTable
        (module_encapsulation_id, test_side, test_passed, height_test,
        jig_id, files, comment, valid, dca_upload_flag, user_id,
        date_time_id, temp_humi_dew_id)
        VALUES ((SELECT max(id) FROM ModuleEncapsulationTable), 'Top',
        1, '0.1', 1, NULL, 'glue height comment', 1, 1, ?, ?, ?)""",
        (ids["user"], ids["dt"], ids["thd"]),
    )
    run(
        """INSERT INTO NoiseTestGiphtTable (date_time_id, user_id,
        temp_humi_dew_id, hybrid_gluing_id, station_id, gipht_version,
        run_type, test_type, test_path, comment, files, root_file,
        arduino_yml_file, hv_yml_file, lv_yml_file, iv_yml_file, valid,
        dca_upload_flag, dca_logfiles)
        VALUES (?, ?, ?, (SELECT max(id) FROM HybridGluingTable), 1,
        'v1', 'mod_quick', 'physics2s', 'tp', 'noise comment', NULL,
        NULL, NULL, NULL, NULL, NULL, 1, 0, NULL)""",
        (ids["dt"], ids["user"], ids["thd"]),
    )
    run(
        """INSERT INTO SensorHVTailEncapsulationTable (glue_prepared_at,
        comment, files, valid, date_time_id, user_id, temp_humi_dew_id,
        sensor_id, jig_id, glue_part_A_id, glue_part_B_id, station_id)
        VALUES ('2025-01-02 08:00:00', 'hv tail encapsulation
        comment', NULL, 1, ?, ?, ?, ?, 1, 1, 1, 1)""",
        (ids["dt"], ids["user"], ids["thd"], ids["sensor_top"]),
    )
    run(
        """INSERT INTO SensorHVTailBondingTable (comment, files, valid,
        user_id, date_time_id, temp_humi_dew_id, sensor_id, jig_id,
        bond_wire_id, wire_bonder_wedge_tool_id, station_id)
        VALUES ('hv tail bonding comment', NULL, 1, ?, ?, ?, ?, 1, 1, 1, 1)""",
        (ids["user"], ids["dt"], ids["thd"], ids["sensor_top"]),
    )
    run(
        """INSERT INTO HVTable (hv_csv, files, comment, valid,
        date_time_id, user_id, station_id, sensor_id, temp_humi_dew_id)
        VALUES (NULL, NULL, 'hv isolation comment', 1, ?, ?, 1, ?, ?)""",
        (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
    )
    run(
        """INSERT INTO IVTable (iv_csv, files, comment, valid,
        dca_upload_flag, dca_logfiles, date_time_id, user_id,
        station_id, sensor_id, temp_humi_dew_id)
        VALUES (NULL, NULL, 'iv comment', 1, 0, NULL, ?, ?, 1, ?, ?)""",
        (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
    )
    run(
        """INSERT INTO ModuleFinalTable (module_name, production_date,
        status, files, comment, valid, dca_upload_flag,
        status_dca_upload_flag, user_id, date_time_id, sensor_gluing_id)
        VALUES (?, '2025-01-05', 'Assembled', NULL, 'module final
        comment', 1, 1, 1, ?, ?, ?)""",
        (MODULE, ids["user"], ids["dt"], ids["sensor_gluing"]),
    )
    run(
        """INSERT INTO ModuleAdditionalCommentTable (comment, files,
        valid, user_id, date_time_id, sensor_gluing_id)
        VALUES ('module additional comment', NULL, 1, ?, ?, ?)""",
        (ids["user"], ids["dt"], ids["sensor_gluing"]),
    )

    # Populated excel_file pull-test row, then a NULL excel_file row:
    # the getter loop walks the named-file arc then the 746->756 arc.
    run(
        """INSERT INTO SensorHVTailPullTestTable (comment, files,
        excel_file, status, status_history, valid, user_id, date_time_id,
        temp_humi_dew_id, sensor_id, station_id, jig_id)
        VALUES ('c', 'pt-file.png', 'pt-excel.xlsx', NULL, NULL,
        1, ?, ?, ?, ?, 1, 1)""",
        (ids["user"], ids["dt"], ids["thd"], ids["sensor_top"]),
    )
    # NULL excel_file pull-test row: the 746->756 loop-back arc.
    run(
        """INSERT INTO SensorHVTailPullTestTable (comment, files,
        excel_file, status, status_history, valid, user_id, date_time_id,
        temp_humi_dew_id, sensor_id, station_id, jig_id)
        VALUES ('c2', NULL, NULL, NULL, NULL, 1, ?, ?, ?, ?, 1, 1)""",
        (ids["user"], ids["dt"], ids["thd"], ids["sensor_top"]),
    )

    # Files-only additional comment row: the Module Additional Comment
    # query matches it (comment NULL -> 2725 guard leg).
    run(
        """INSERT INTO ModuleAdditionalCommentTable (comment, files,
        valid, user_id, date_time_id, sensor_gluing_id)
        VALUES (NULL, 'mac-notes.txt', 1, ?, ?, ?)""",
        (ids["user"], ids["dt"], sg1),
    )

    # "Module1L" (title case, mixed sides) exercises the 3227 regex and
    # filter_burnin_modules_for_action; run_stop fields NULL -> the
    # empty-name legs of shorten_burnin_module_names.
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

    # Odd-module HybridGluing row: the module_id carries a comma-joined
    # slot chain with an empty slot, so shorten/filter walk their empty
    # label (3212/3238) and keep-whole-name (3218) branches; the burnin
    # builder keys this HG row's chain for those arcs.
    odd_hg_id = conn.execute(
        """INSERT INTO HybridGluingTable (module_id, comment,
        sensor_gluing_id, skeleton_id, glue_part_A_id, glue_part_B_id,
        glue_prepared_at, station_id, jig_id, user_id, date_time_id,
        temp_humi_dew_id, valid, dca_upload_flag, used)
        VALUES ('module1L=weird HG5 module, , module3R=', 'a comment',
        ?, ?, ?, ?,
        '2025-01-05 08:00:00', ?, ?, ?, ?, ?, 1, 0, 0)""",
        (
            ids["sensor_gluing2"],
            ids["skeleton2"],
            1,
            1,
            1,
            ids["jig"]["hgf_jig_1"],
            ids["user"],
            ids["dt"],
            ids["thd"],
        ),
    ).lastrowid
    # Empty-string module_id HG row: build_map_from_helper drops it via
    # the falsy-value arc (3064->3061), leaving the map smaller without
    # another builder exit.
    conn.execute(
        """INSERT INTO HybridGluingTable (module_id, comment,
        sensor_gluing_id, skeleton_id, glue_part_A_id, glue_part_B_id,
        glue_prepared_at, station_id, jig_id, user_id, date_time_id,
        temp_humi_dew_id, valid, dca_upload_flag, used)
        VALUES ('', 'empty module row', ?, ?, ?, ?,
        '2025-01-06 08:00:00', ?, ?, ?, ?, ?, 1, 0, 1)""",
        (
            ids["sensor_gluing2"],
            ids["skeleton2"],
            1,
            1,
            1,
            ids["jig"]["hgf_jig_1"],
            ids["user"],
            ids["dt"],
            ids["thd"],
        ),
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
        VALUES (?, ?, 1, 'r-vt2', 'start', '1,2', NULL, 'c', 1,
        0,0,0,0,0,0,0,0,0,0, ?)""",
        (ids["dt"], ids["user"], odd_hg_id),
    )
    # A second SG row with the SAME module ('other') and comment: the
    # 'Sensor Gluing' comment query yields two identical entries, and
    # the second survives only the 2740 dedupe-continue arc.
    run(
        """INSERT INTO SensorGluingTable (comment, valid, date_time_id,
        user_id, temp_humi_dew_id, top_sensor_id, bottom_sensor_id,
        main_bridge_L_id, main_bridge_R_id, stump_bridge_seh_id,
        stump_bridge_gb_id, jig_id, station_id, module_carrier_id,
        module_id, module_spacing, cooling_point, glue_prepared_at,
        glue_part_A_id, glue_part_B_id, dca_upload_flag, used)
        VALUES ('sensor gluing other comment', 1, ?, ?, ?, ?, ?, ?, ?, ?,
        ?, ?, ?, ?, 'other', 1, 5, '2025-01-01 09:00:00', 1, 1, 0, 0)""",
        (
            ids["dt"],
            ids["user"],
            ids["thd"],
            oth_a,
            oth_b,
            ids["mb_l"],
            ids["mb_r"],
            ids["sb"],
            ids["sb"],
            ids["jig"]["sgf_jig_1"],
            ids["station"]["center_assembly_1"],
            ids["mc"],
        ),
    )

    # ElogTable rows exercising every get_elog_data leg.
    def elog(table, rows, action="added", remarks="r"):
        """Insert one ElogTable row for get_elog_data coverage.

        Args:
            table: table_name value for the elog row.
            rows: table_rows value (id list as a string).
            action: action value for the elog row.
            remarks: remarks_material_receiver value.

        Returns:
            None
        """
        run(
            "INSERT INTO ElogTable (date_time_id, user_id, action,"
            " table_name, table_rows, remarks_material_receiver)"
            f" VALUES (?, ?, '{action}', '{table}', '{rows}', '{remarks}')",
            (ids["dt"], ids["user"]),
        )

    # Rows whose ids map through the builders to module names.
    elog("ModuleAdditionalCommentTable", "1")
    elog("HybridGluingTable", "1")
    elog("ModuleEncapsulationTable", "1")
    elog("ModuleEncapsulationGlueHeightTestTable", "1")
    elog("NoiseTestGiphtTable", "1", action="module2R DCA uploaded")
    elog("PullTestTable", "3")
    elog("WireBondingTable", "2")
    elog("NeedleMetrologyTable", "1")
    elog("SensorGluingTable", "1")
    elog("SkeletonTable", "1")
    elog("SkeletonTestTable", "1")
    elog("KaptonGluingTable", "1")
    elog("SensorHVTailBondingTable", "2")
    elog("SensorHVTailEncapsulationTable", "1")
    elog("HVTable", "1")
    elog("IVTable", "2")
    elog("ModuleFinalTable", "1")
    # Burnin: both elog rows reference burnin row 1; the dca action
    # triggers slot filtering + action rewriting, the plain one doesn't.
    elog("BurninTestTable", "1", action="Started")
    elog("BurninTestTable", "1", action="Marked DCA Uploaded Module1L Module1L")
    # Burnin row 2 (odd comma-chain): the dca action mentions a slot, so
    # the filter walks the chain, skips the empty label (3238), and maps
    # the mentioned slot to its empty shortened name.
    elog("BurninTestTable", "2", action="marked dca uploaded module3R today")
    # Map-hit burnin row with dca but NO slot mention: filter and
    # format keep the chain/action untouched (3232/3261 legs).
    elog("BurninTestTable", "1", action="dca without slot mention")
    # Plain action on a burnin row mentioning no slots: name chain passes
    # through filter untouched and shortens per slot.
    elog("BurninTestTable", "2", action="Updated")
    # Burnin id absent from the map (no such row): module_name None, so
    # the shorten/filter early-returns fire (3206/3224).
    elog("BurninTestTable", "999", action="Marked DCA uploaded Module1L Module1L")
    # Repeated slot mention: the dedupe guards (3229->3227, 3255->3251)
    # keep one entry per slot.
    # Unknown table -> mapping None -> module_name None (3099-3201 legs).
    elog("NopeTable", "1")
    # Non-integer table_rows -> int() raises -> module_name stays None.
    elog("KaptonGluingTable", "not-a-row")
    # table_rows negative int (int() succeeds, mapping lookup returns
    # None) -> module_name None via the 3280 string-key fall-through.
    elog("IVTable", "-42")
    # NULL remarks on an unmapped table (remarks column is nullable).
    elog("PotatoTable", "1,2", remarks=None)
    conn.commit()
    conn.close()
    yield app_env, ids
    with app_env.app.app_context():
        app_env.db.session.remove()


def test_get_elog_data_snapshot(summary_seeds):
    """Consumer-visible: rows keyed by table_name and table_rows."""
    rows = vt.get_elog_data()
    by_key = {(r["table_name"], r["table_rows"]): r["module_name"] for r in rows}
    assert by_key[("SkeletonTestTable", "1")] == MODULE
    # unknown table: mapping is None -> module_name None.
    assert by_key[("NopeTable", "1")] is None
    # non-integer table_rows -> int() raises -> module_name None
    # (3271-3273 TypeError arc).
    assert by_key[("KaptonGluingTable", "not-a-row")] is None
    # integer table_rows not present in the map -> module_name None via
    # the 3280 string-key fall-through leg.
    assert by_key[("IVTable", "-42")] is None
    # Burnin plain action: the shortener reduces the slot-labeled chain
    # to a bare suffix (the '=' branch keeps only the suffix part).
    burnin_plain = [
        r
        for r in rows
        if r["table_name"] == "BurninTestTable" and r["action"] == "Started"
    ][0]
    assert burnin_plain["module_name"] == "11111"
    # dca action with repeated slot mentions -> filtered to one slot and
    # the action rewritten by format_burnin_dca_action.
    burnin_dca = [
        r
        for r in rows
        if r["table_name"] == "BurninTestTable"
        and r["action"].startswith("Marked DCA uploaded:")
    ][0]
    assert "module1l" in burnin_dca["action"].lower()
    assert burnin_dca["module_name"] == "11111"
    # burnin row 1 with 'dca' in the action but no slot mention: filter
    # and format return their inputs untouched (3232/3261 legs).
    noslot = [
        r
        for r in rows
        if r["table_name"] == "BurninTestTable" and "dca without slot" in r["action"]
    ][0]
    assert noslot["action"] == "dca without slot mention"
    assert noslot["module_name"] == "11111"
    # non-burnin tables resolve their row ids directly to module names.
    assert by_key[("ModuleFinalTable", "1")] == MODULE
    assert by_key[("ModuleAdditionalCommentTable", "1")] == MODULE
    # every row carries the denormalized lookup fields.
    assert all("module_name" in r for r in rows)
    assert len(rows) >= 20


def test_get_elog_data_module_maps(summary_seeds):
    """Every build_map_sql/build_map_from_helper builder resolves row
    ids to the module through its own key fields."""
    rows = vt.get_elog_data()
    by_key = {(r["table_name"], r["table_rows"]): r["module_name"] for r in rows}
    assert by_key[("HybridGluingTable", "1")] == MODULE
    assert by_key[("ModuleEncapsulationTable", "1")] == MODULE
    assert by_key[("ModuleEncapsulationGlueHeightTestTable", "1")] == MODULE
    assert by_key[("NoiseTestGiphtTable", "1")] == MODULE
    assert by_key[("PullTestTable", "3")] == MODULE
    assert by_key[("WireBondingTable", "2")] == MODULE
    assert by_key[("NeedleMetrologyTable", "1")] == MODULE
    assert by_key[("SensorGluingTable", "1")] == MODULE
    assert by_key[("SkeletonTable", "1")] == MODULE
    assert by_key[("KaptonGluingTable", "1")] in {
        MODULE,
        "2S_18_6_NIS-22222",
    }
    # The sensor-keyed builders join by top/bottom sensor, and the seed
    # chain's second SensorGluing row (module 2S_18_6) reuses those
    # sensors; SQLite may surface either join row first, so accept both.
    either = {MODULE, "2S_18_6_NIS-22222"}
    assert by_key[("SensorHVTailBondingTable", "2")] in either
    assert by_key[("SensorHVTailEncapsulationTable", "1")] in either
    assert by_key[("HVTable", "1")] in either
    assert by_key[("IVTable", "2")] in either


def test_get_module_comments_full_grid(summary_seeds):
    """module_id/comment-text/dedupe arcs with data on both sides."""
    out = vt.get_module_comments(MODULE)
    processes = {r["process"] for r in out}
    assert {
        "Kapton Gluing",
        "Sensor HV Tail Bonding",
        "Sensor HV Tail Encapsulation",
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
        "Noise Test Gipht",
        "Module Additional Comment",
        "Module Final",
    } <= processes
    # blank/whitespace comments are skipped (2725-2726).
    assert "   " not in {r["comment"] for r in out}
    # module_id filter: the sensor-gluing 'other' module row is excluded.
    other = vt.get_module_comments("other")
    assert {r["process"] for r in other} == {"Sensor Gluing"}
    # unfiltered call sees both modules.
    allem = vt.get_module_comments()
    assert {"other", MODULE} <= {r["module_id"] for r in allem}
    # no duplicate (module, process, comment) pairs survive dedupe (2739-2740).
    keys = {(r["module_id"], r["process"], r["comment"]) for r in allem}
    assert len(keys) == len(allem)


def test_get_module_process_summary_all_processes(summary_seeds):
    """module summary covers all 19 process steps; unknown module -> []."""

    summary = vt.get_module_process_summary(MODULE)
    processes = {s["process"] for s in summary}
    # every one of the 22 query blocks finds at least one row, and the
    # loop iterates 2+ rows for the multi-row step tables (loop-backs).
    assert {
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
        "Noise Test Gipht",
        "Burnin Test",
        "Module Final",
        "Module Additional Comment",
    } <= processes
    hg = [s for s in summary if s["process"] == "Hybrid Gluing"]
    assert len(hg) >= 2  # two HG rows on the same module
    for s in summary:
        assert "workflow_viewer" in s["url"]
    skeleton_prep = [s for s in summary if s["process"] == "Skeleton Preparation"][0]
    assert "&id=" in skeleton_prep["url"]
    other_module = vt.get_module_process_summary("other")
    assert "Sensor Gluing" in {s["process"] for s in other_module}
    assert vt.get_module_process_summary("no-such-module") == []


def test_get_sensor_hv_tail_pull_test_null_excel(summary_seeds):
    """Rows with a NULL excel_file leave named_files empty and walk the
    746->756 loop-back arc after the populated row."""
    rows = vt.get_sensor_hv_tail_pull_test()
    excel_rows = [r for r in rows if r["excel_file"] == "pt-excel.xlsx"]
    plain_rows = [r for r in rows if r["excel_file"] is None]
    assert excel_rows and plain_rows
    # every plain row leaves named_files empty (the 746->756 arc).
    assert all(r["named_files"] == [] for r in plain_rows)
    assert excel_rows[0]["named_files"][0]["url"].endswith("pt-excel.xlsx")


def test_get_needle_metrology_null_legs(summary_seeds):
    """NULL-csv row walks both 1062-1070 legs (skip-if-falsy on both
    keys); NULL dca_logfiles pass through process_uploaded_logfiles
    unprocessed (3275 leg)."""
    rows = vt.get_needle_metrology()
    assert len(rows) >= 3
    plain = [r for r in rows if r["top_csv_file"] is None][0]
    assert plain["named_files"] == []
    assert plain["all_files"] == []
    full = [r for r in rows if r["top_csv_file"] == "t.csv"][0]
    assert {f["label"] for f in full["named_files"]} == {
        "Top Csv File",
        "Bottom Csv File",
    }
    # NULL dca_logfiles: process_uploaded_logfiles(None) returns [].
    no_dca = [r for r in rows if r["top_csv_file"] == "t2.csv"][0]
    assert no_dca["dca_logfiles"] == []


def test_get_elog_data_burnin_odd_module(summary_seeds):
    """Burnin elog rows on the odd comma-chain burnin row: the dca
    action mentioning module3R filters to that slot (whose value is
    empty after the '=' split), walks the empty-label continue (3238),
    and rewrites the action; the plain action keeps the chain, whose
    shortening skips the empty label (3212) and falls back to whole
    names (3219)."""
    rows = vt.get_elog_data()
    burnin2 = [
        r
        for r in rows
        if r["table_name"] == "BurninTestTable" and r["table_rows"] == "2"
    ]
    assert len(burnin2) == 2
    dca_row = [r for r in burnin2 if "dca" in r["action"].lower()][0]
    plain_row = [r for r in burnin2 if "dca" not in r["action"].lower()][0]
    assert dca_row["module_name"] == ""
    assert plain_row["module_name"] == "module1L=weird HG5 module, "


def test_get_elog_data_helper_exception(summary_seeds, monkeypatch):
    """A helper raising inside build_map_from_helper (3057-3058) makes
    the module map None and every row of that table carries no module
    name (3099/3200 builder-is-None and 3300 mapping-None legs)."""

    def boom():
        """Raises RuntimeError to drive the helper-exception leg."""

        raise RuntimeError("helper exploded")

    monkeypatch.setattr(vt, "get_hybrid_gluing", boom)
    rows = vt.get_elog_data()
    hgl = [r for r in rows if r["table_name"] == "HybridGluingTable"]
    assert hgl and all(r["module_name"] is None for r in hgl)
    # other tables are unaffected.
    skel = [r for r in rows if r["table_name"] == "SkeletonTestTable"][0]
    assert skel["module_name"] == MODULE


# ------------------ get_elog_data sqlite3.Error and finally arcs ------------------


def test_get_elog_data_database_error(app_env, monkeypatch):
    """Garbage DB file: the first execute raises sqlite3.DatabaseError, so
    module_lookup_conn/module_lookup_cursor are still None when the
    finally block runs -- its None-guards (3296->3298, 3298->3300) fire,
    the handler prints, and get_elog_data returns []."""
    broken = app_env.db_dir + "/DB/broken.db"
    with open(broken, "wb") as f:
        f.write(b"garbage not a sqlite db")
    monkeypatch.setattr(vt, "DB_PATH", broken, raising=True)
    assert vt.get_elog_data() == []
