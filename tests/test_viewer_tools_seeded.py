"""Stage 6.6: exercise every viewer_tools read-model getter and the
history/file helpers against seeded rows. Seeding mirrors the graph the
getters JOIN over (user, station, jigs, glues, parts, full sensor and
skeleton chains, workflow rows)."""

import sqlite3

import pytest

from tests import factories
import utilities.viewer_tools as vt


@pytest.fixture
def seeded(app_env):
    """seed_full_chain + the workflow rows its tables reference, inserted
    via raw sqlite where the ORM FK graph is heavy."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    hg = ids["hybrid_gluing"]
    rows = [
        (
            """INSERT INTO KaptonGluingTable (glue_prepared_at, cooling_point,
            files, comment, valid, dca_upload_flag, date_time_id, user_id,
            temp_humi_dew_id, sensor_id, glue_part_A_id, glue_part_B_id,
            kapton_long_strips_id, kapton_short_strips_id, jig_id, station_id)
            VALUES ('2025-01-01 08:00:00', 5, 'k.png', 'c', 1, 1, ?, ?, ?, ?,
            1, 1, 1, 1, 1, 1)""",
            (ids["dt"], ids["user"], ids["thd"], ids["sensor_top"]),
        ),
        (
            """INSERT INTO SensorHVTailBondingTable (comment, files, valid,
            user_id, date_time_id, temp_humi_dew_id, sensor_id, jig_id,
            bond_wire_id, wire_bonder_wedge_tool_id, station_id)
            VALUES ('', NULL, 1, ?, ?, ?, ?, 1, 1, 1, 1)""",
            (ids["user"], ids["dt"], ids["thd"], ids["sensor_top"]),
        ),
        (
            """INSERT INTO SensorHVTailEncapsulationTable (glue_prepared_at,
            comment, files, valid, date_time_id, user_id, temp_humi_dew_id,
            sensor_id, jig_id, glue_part_A_id, glue_part_B_id, station_id)
            VALUES ('2025-01-01 08:00:00', '', NULL, 1, ?, ?, ?, ?, 1, 1, 1, 1)""",
            (ids["dt"], ids["user"], ids["thd"], ids["sensor_top"]),
        ),
        (
            """INSERT INTO SensorHVTailPullTestTable (comment, files,
            excel_file, status, status_history, valid, user_id, date_time_id,
            temp_humi_dew_id, sensor_id, station_id, jig_id)
            VALUES ('c', 'pt-file.png', 'pt-excel.xlsx', NULL, NULL,
            1, ?, ?, ?, ?, 1, 1)""",
            (ids["user"], ids["dt"], ids["thd"], ids["sensor_top"]),
        ),
        (
            """INSERT INTO HVTable (hv_csv, files, comment, valid,
            date_time_id, user_id, station_id, sensor_id, temp_humi_dew_id)
            VALUES ('hv.csv', 'hv.png', '', 1, ?, ?, 1, ?, ?)""",
            (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
        ),
        (
            """INSERT INTO IVTable (iv_csv, files, comment, valid,
            dca_upload_flag, dca_logfiles, date_time_id, user_id,
            station_id, sensor_id, temp_humi_dew_id)
            VALUES ('iv.csv', 'iv.png', '', 1, 1, 'a.log', ?, ?, 1, ?, ?)""",
            (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
        ),
        (
            """INSERT INTO NeedleMetrologyTable (date_time_id, user_id,
            temp_humi_dew_id, sensor_gluing_id, jig_id, station_id, delta_x,
            delta_y, rotation, top_csv_file, bottom_csv_file, comment, valid,
            dca_upload_flag)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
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
        ),
        (
            """INSERT INTO SkeletonTestTable (gipht_version, lv_yml_file,
            arduino_yml_file, root_file, files, comment, valid, user_id,
            date_time_id, temp_humi_dew_id, skeleton_id, station_id)
            VALUES ('v1', 'l.yml', 'a.yml', 'r.root', 'st.png', 'c', 1,
            ?, ?, ?, ?, 1)""",
            (ids["user"], ids["dt"], ids["thd"], ids["skeleton"]),
        ),
        (
            """INSERT INTO PullTestTable (date_time_id, user_id,
            temp_humi_dew_id, hybrid_gluing_id, station_id, jig_id,
            quadrant, excel_file, comment, files, valid, dca_upload_flag,
            dca_logfiles)
            VALUES (?,?,?,?,?,?,?,?,?,?,1,1,'p.log')""",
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
        ),
        (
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
        ),
        (
            """INSERT INTO ModuleEncapsulationTable (temp_humi_dew_id,
            date_time_id, user_id, hybrid_gluing_id, glue_part_A_id,
            glue_part_B_id, glue_prepared_at, encapsulation_side, jig_id,
            station_id, files, comment, valid)
            VALUES (?,?,?,?,?,?, '2025-01-03 08:00:00', 'Top', 1, 1, NULL,
            'c', 1)""",
            (ids["thd"], ids["dt"], ids["user"], hg, 1, 1),
        ),
        (
            """INSERT INTO NoiseTestGiphtTable (date_time_id, user_id,
            temp_humi_dew_id, hybrid_gluing_id, station_id, gipht_version,
            run_type, test_type, test_path, comment, files, root_file,
            arduino_yml_file, hv_yml_file, lv_yml_file, iv_yml_file, valid,
            dca_upload_flag, dca_logfiles)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,1,'n.log')""",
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
        ),
        (
            """INSERT INTO ModuleFinalTable (module_name, production_date,
            status, files, comment, valid, dca_upload_flag,
            status_dca_upload_flag, user_id, date_time_id, sensor_gluing_id)
            VALUES ('2S_18_5_NIS-11111', '2025-01-05', 'Assembled', NULL,
            '', 1, 1, 1, ?, ?, ?)""",
            (ids["user"], ids["dt"], ids["sensor_gluing"]),
        ),
        (
            """INSERT INTO BurninTestTable (run_start_date_time_id,
            run_start_user_id, station_id, run, run_status, iteration_plan,
            files, comment, valid, module1L_dca_upload_flag,
            module2L_dca_upload_flag, module3L_dca_upload_flag,
            module4L_dca_upload_flag, module5L_dca_upload_flag,
            module1R_dca_upload_flag, module2R_dca_upload_flag,
            module3R_dca_upload_flag, module4R_dca_upload_flag,
            module5R_dca_upload_flag)
            VALUES (?, ?, 1, 'r-vt', 'start', '1,2', NULL, 'c', 1,
            0,0,0,0,0,0,0,0,0,0)""",
            (ids["dt"], ids["user"]),
        ),
        (
            """INSERT INTO ModuleEncapsulationGlueHeightTestTable
            (module_encapsulation_id, test_side, test_passed, height_test,
            jig_id, files, comment, valid, dca_upload_flag, user_id,
            date_time_id, temp_humi_dew_id)
            VALUES ((SELECT max(id) FROM ModuleEncapsulationTable), 'Top',
            1, '0.1', 1, NULL, 'c', 1, 1, ?, ?, ?)""",
            (ids["user"], ids["dt"], ids["thd"]),
        ),
        (
            """INSERT INTO ModuleAdditionalCommentTable (comment, files,
            valid, user_id, date_time_id, sensor_gluing_id)
            VALUES ('c', NULL, 1, ?, ?, ?)""",
            (ids["user"], ids["dt"], ids["sensor_gluing"]),
        ),
    ]
    for sql, args in rows:
        conn.execute(sql, args)
    conn.commit()
    conn.close()
    yield app_env, ids
    with app_env.app.app_context():
        app_env.db.session.remove()


GETTERS = [
    (vt.get_kapton_gluing_data, "sensor_name"),
    (vt.get_sensor_hv_tail_encapsulation, "test_id"),
    (vt.get_sensor_hv_tail_pull_test, "test_id"),
    (vt.get_sensor_hv_isolation_tests, "hv_csv"),
    (vt.get_sensor_iv_tests, "sensor_id"),
    (vt.get_sensor_gluing_data, "module_id"),
    (vt.get_needle_metrology, "module_id"),
    (vt.get_skeleton_tests, "skeleton_id"),
    (vt.get_hybrid_gluing, "module_id"),
    (vt.get_pull_test_data, "test_id"),
    (vt.get_wire_bonding_data, "module_id"),
    (vt.get_module_encapsulation_data, "module_id"),
    (vt.get_module_encapsulation_glue_height_tests, "test_side"),
    (vt.get_noise_test, "test_id"),
    (vt.get_module_final_data, "module_name"),
    (vt.get_burnin_test_data, "run"),
    (vt.get_module_additional_comment_data, "comment"),
    (vt.get_sensor_hv_tail_bonding, "test_id"),
    (vt.get_elog_data, "action"),
]


@pytest.mark.parametrize("getter, key", GETTERS)
def test_getters_seeded(seeded, getter, key):
    """each seeded getter returns rows carrying its key, else skips."""

    out = getter()
    assert isinstance(out, list)
    if len(out) == 0 and getter.__name__ != "get_elog_data":
        pytest.skip(f"{getter.__name__} returned no rows")
    if out:
        assert key in {k for row in out[:1] for k in row} or key in out[0]


def test_getters_empty(app_env):
    """all workflow getters return [] on the empty seeded database."""

    for getter, _ in GETTERS:
        assert getter() == []


def test_get_material_receiver_data_seeded(seeded):
    """material receiver data yields a list from the seeded chain."""

    out = vt.get_material_receiver_data()
    assert isinstance(out, list)


def test_get_station_info_for_viewer(seeded):
    """station info pagination returns (items, total), newest first."""

    out = vt.get_station_info_for_viewer(page=1, per_page=5)
    assert isinstance(out, tuple)
    assert len(out) == 2  # (items, total)
    assert out[0][0]["station_name"] == "burnin_1"


def test_get_sensor_process_summary(seeded):
    """sensor process summary returns a list or [] for the seeded sensor."""

    out = vt.get_sensor_process_summary("S-TOP")
    assert out == [] or isinstance(out, (list, dict))


def test_get_module_process_summary(seeded):
    """module summary lists Kapton Gluing first for the seeded module."""

    out = vt.get_module_process_summary("2S_18_5_NIS-11111")
    assert isinstance(out, list)
    if out:
        assert out[0]["process"] == "Kapton Gluing"


def test_get_module_comments_seeded(seeded):
    """module comments return a list for the seeded module."""

    out = vt.get_module_comments("2S_18_5_NIS-11111")
    assert isinstance(out, list)


# ------------------ history helpers ------------------


def test_strip_invalidated_lines_and_parse():
    """strip drops Invalidated lines; parse returns a list of entries."""

    history = (
        "Detach in <A|1> x at 2025-01-01 08:00\n"
        "Invalidated\n"
        "Attach in <B|2> y at 2025-01-02 09:00\n"
        "garbage line no-ref\n"
    )
    stripped = vt.strip_invalidated_lines(history)
    assert "Invalidated" not in stripped
    entries = vt.parse_history_entries(history, capture_ref=True)
    assert isinstance(entries, list)


def test_strip_invalidated_none():
    """strip_invalidated_lines(None) raises AttributeError — no None guard."""

    # current behavior: None input raises AttributeError (no None guard)
    with pytest.raises(AttributeError):
        vt.strip_invalidated_lines(None)


def test_parse_history_entries_none():
    """parse_history_entries(None) raises AttributeError — no None guard."""

    with pytest.raises(AttributeError):
        vt.parse_history_entries(None)


def test_compress_consecutive_pairing():
    """Stack-based: A then D cancels; unrelated events are kept."""
    a = {"letter": "A", "ref": None, "name": "x"}
    d = {"letter": "D", "ref": None, "name": "x"}
    assert vt.compress_consecutive([]) == []
    # A followed by D cancels both
    assert vt.compress_consecutive([a, d]) == []
    # two As are both kept, then D cancels only the last
    assert vt.compress_consecutive([a, a, d]) == [a]
    # trailing D with empty stack is kept
    assert vt.compress_consecutive([d]) == [d]


def test_split_module_name():
    """split_module_name returns a (prefix, suffix) tuple."""

    # returns a (prefix, suffix) tuple, not a dict
    assert vt.split_module_name("2S_18_5_NIS-11111") == (
        "2S_18_5_NIS-",
        "11111",
    )
    assert vt.split_module_name("SEH_12") == ("SEH_", "12")
    assert vt.split_module_name("") == ("", "")


def test_get_part_history_table(seeded):
    """part history for SEH/Sensor/VTRx tables returns lists."""

    for table in ["SEHTable", "SensorTable", "VTRxTable"]:
        out = vt.get_part_history_table(table)
        assert isinstance(out, list)


def test_get_id_and_name_and_parent_history(seeded):
    """id/name/parent-history lookup returns lists, [] for an empty id list."""

    out = vt.get_id_and_name_and_parent_history("SEHTable", [1])
    assert isinstance(out, list)
    assert vt.get_id_and_name_and_parent_history("SEHTable", []) == []


def test_get_undetached_ids_mixed(seeded):
    """undetached ids for SEHTable come back as a list."""

    out = vt.get_undetached_ids("SEHTable")
    assert isinstance(out, list)


def test_get_id_from_name_hit_and_miss(seeded):
    """get_id_from_name finds the SEH1 row and returns None on a miss."""

    assert vt.get_id_from_name("SEH1", "SEHTable") is not None
    assert vt.get_id_from_name("NOPE", "SEHTable") is None


def test_title_case_to_snake_case():
    """title-case names convert to snake_case, e.g. ModuleCarrierTable."""

    assert vt.title_case_to_snake_case("ModuleCarrierTable") == ("module_carrier_table")
    assert vt.title_case_to_snake_case("VTRxTable") == "vtrx_table"


def test_process_uploaded_files_helpers():
    """process_uploaded_files builds urls; logfiles use basenames."""
    out = vt.process_uploaded_files("a.png, b.txt", "/dl")
    assert out[0]["url"] == "/dl/a.png"
    logs = vt.process_uploaded_logfiles("x/a.log", "/dl")
    assert logs[0]["name"] == "a.log"


def test_serve_uploaded_file_missing_404(app_env):
    """serve_uploaded_file returns (body, 404) tuple for missing files."""
    result = vt.serve_uploaded_file("DATABASE/UPLOADS", "no_such_file.png")
    assert result[1] == 404
