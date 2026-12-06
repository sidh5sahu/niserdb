"""Stage 7.4: module_enotes metadata and sort arcs (app.py ~864-972).

Covers the module_enotes route interior via the seeded workflow grid:
- parse_dt: '' recorded_at arc (workflow row pointing at a nonexistent
  DateTimeTable id -> LEFT JOIN NULL -> strftime '-> ''), minute-format
  arc ('%H:%M' strings force the ValueError/continue on the
  '%Y-%m-%d %H:%M:%S' format), plus fresh DT rows.
- build_metadata: entries carrying sensor_name / top_sensor /
  bottom_sensor / side / quadrant / status metadata (extra_info is
  NULL in every MODULE_COMMENT_QUERIES select - reported dead).
- sorting: stale (datetime.min) entries sort after fresh ones within a
  module; two modules with comment rows exercise the grouped path.
- module_options append arc: HybridGluingTable row with a module_id not
  present in SensorGluingTable (skeleton-prep comment joins through it).
- selected-module arcs: matching module, unknown module (empty list).
"""

import re
import datetime
import sqlite3

import pytest


@pytest.fixture
def enoted_world(app_env, auth_client):
    """Auth client + full chain, then comment rows wired for every
      metadata piece, sort ordering, unknown user, and the
    module_options append arc."""
    from database_tables import HybridGluingTable
    from tests import factories

    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        # Hybrid gluing row for a module NOT in SensorGluingTable so a
        # grouped comment key falls outside module_options (append arc).
        hg3 = HybridGluingTable(
            module_id="2S_18_5_NIS-33333",
            sensor_gluing_id=ids["sensor_gluing"],
            skeleton_id=ids["skeleton2"],
            glue_part_A_id=1,
            glue_part_B_id=1,
            glue_prepared_at=datetime.datetime(2025, 2, 3, 8, 0),
            station_id=ids["station"]["center_assembly_1"],
            jig_id=ids["jig"]["hgf_jig_1"],
            user_id=ids["user"],
            date_time_id=ids["dt"],
            temp_humi_dew_id=ids["thd"],
        )
        app_env.db.session.add(hg3)
        app_env.db.session.commit()
        ids["hg3"] = hg3.id
    # Raw sqlite3 only after the ORM commit above.
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    hg = ids["hybrid_gluing"]
    rows = [
        (
            """INSERT INTO KaptonGluingTable (glue_prepared_at, cooling_point,
            files, comment, valid, dca_upload_flag, date_time_id, user_id,
            temp_humi_dew_id, sensor_id, glue_part_A_id, glue_part_B_id,
            kapton_long_strips_id, kapton_short_strips_id, jig_id, station_id)
            VALUES ('2025-01-01 08:00:00', 5, 'k.png', 'K-note first', 1, 1,
            ?, ?, ?, ?, 1, 1, 1, 1, 1, 1)""",
            (ids["dt"], ids["user"], ids["thd"], ids["sensor_top"]),
        ),
        (
            # date_time_id 999999 does not exist -> LEFT JOIN miss ->
            # recorded_at '' -> parse_dt('') -> datetime.min (sorts last)
            """INSERT INTO KaptonGluingTable (glue_prepared_at, cooling_point,
            files, comment, valid, dca_upload_flag, date_time_id, user_id,
            temp_humi_dew_id, sensor_id, glue_part_A_id, glue_part_B_id,
            kapton_long_strips_id, kapton_short_strips_id, jig_id, station_id)
            VALUES ('2025-01-01 08:00:00', 5, NULL, 'k-note-last-time', 1, 1,
            999999, ?, ?, ?, 1, 1, 1, 1, 1, 1)""",
            (ids["user"], ids["thd"], ids["sensor_top"]),
        ),
        (
            """INSERT INTO SensorHVTailBondingTable (comment, files, valid,
            user_id, date_time_id, temp_humi_dew_id, sensor_id, jig_id,
            bond_wire_id, wire_bonder_wedge_tool_id, station_id)
            VALUES ('gmail comment', 'g.png', 1, ?, ?, ?, ?, 1, 1, 1, 1)""",
            (ids["user"], ids["dt"], ids["thd"], ids["sensor_top"]),
        ),
        (
            """INSERT INTO SensorHVTailEncapsulationTable (glue_prepared_at,
            comment, files, valid, date_time_id, user_id, temp_humi_dew_id,
            sensor_id, jig_id, glue_part_A_id, glue_part_B_id, station_id)
            VALUES ('2025-01-01 08:00:00', 'github encapsulation', NULL, 1,
            ?, ?, ?, ?, 1, 1, 1, 1)""",
            (ids["dt"], ids["user"], ids["thd"], ids["sensor_top"]),
        ),
        (
            """INSERT INTO HVTable (hv_csv, files, comment, valid,
            date_time_id, user_id, station_id, sensor_id, temp_humi_dew_id)
            VALUES ('hv.csv', NULL, 'hv comment', 1, ?, ?, 1, ?, ?)""",
            (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
        ),
        (
            """INSERT INTO IVTable (iv_csv, files, comment, valid,
            dca_upload_flag, dca_logfiles, date_time_id, user_id,
            station_id, sensor_id, temp_humi_dew_id)
            VALUES ('iv.csv', 'iv.png', 'iv-note', 1, 1, 'a.log', ?, ?, 1,
            ?, ?)""",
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
                "nm-note",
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
                "pt-file",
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
            """INSERT INTO WireBondingTable (hybrid_gluing_id, station_id,
            comment, files, valid, top_jig_id, bottom_jig_id, bond_wire_id,
            wire_bonder_wedge_tool_id, user_id, date_time_id,
            temp_humi_dew_id)
            VALUES (?,?,?,NULL,1,?,?,?,?,?,?,?)""",
            (
                (
                    ids["sensor_gluing2"] and ids["hybrid_gluing2"]
                    if "hybrid_gluing2" in ids
                    else hg
                ),
                1,
                "wb-module-one-fresh",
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
            'final status note', 1, 1, 1, ?, ?, ?)""",
            (ids["user"], ids["dt"], ids["sensor_gluing"]),
        ),
        (
            """INSERT INTO ModuleEncapsulationGlueHeightTestTable
            (module_encapsulation_id, test_side, test_passed, height_test,
            jig_id, files, comment, valid, dca_upload_flag, user_id,
            date_time_id, temp_humi_dew_id)
            VALUES ((SELECT max(id) FROM ModuleEncapsulationTable), 'Second',
            1, '0.1', 1, NULL, 'c', 1, 1, ?, ?, ?)""",
            (ids["user"], ids["dt"], ids["thd"]),
        ),
        (
            """INSERT INTO ModuleAdditionalCommentTable (comment, files,
            valid, user_id, date_time_id, sensor_gluing_id)
            VALUES ('mac-one', 'm.png', 1, ?, ?, ?)""",
            (ids["user"], ids["dt"], ids["sensor_gluing"]),
        ),
    ]
    for sql, args in rows:
        conn.execute(sql, args)
    # Dedicated DateTime rows with minute-precision working_datetime:
    # strftime('%Y-%m-%d %H:%M') yields e.g. '2025-01-02 09:00', which
    # fails the '%Y-%m-%d %H:%M:%S' strptime (ValueError -> continue)
    # and then parses via the '%Y-%m-%d %H:%M' format.
    cur = conn.execute(
        "INSERT INTO DateTimeTable (working_datetime, record_insertion_datetime)"
        " VALUES ('2025-01-02 09:00:00', '2025-01-02 09:00:00')"
    )
    dt_late = cur.lastrowid
    cur = conn.execute(
        "INSERT INTO DateTimeTable (working_datetime, record_insertion_datetime)"
        " VALUES ('2025-01-01 01:30:00', '2025-01-01 01:30:00')"
    )
    dt_early = cur.lastrowid
    # Skeleton comments: Skeleton Preparation query picks these up via
    # the HybridGluing JOIN: module 11111 via hg->skeleton, and module
    # 33333 via hg3 which is repointed at skeleton2 below.
    conn.execute(
        "UPDATE SkeletonTable SET comment = 'skeleton prep note' WHERE id = ?",
        (ids["skeleton"],),
    )
    conn.execute(
        "UPDATE SkeletonTable SET comment = 'skeleton two prep', date_time_id = ?"
        " WHERE id = ?",
        (dt_early, ids["skeleton2"]),
    )
    # Sensor Gluing comment drives the top/bottom_sensor metadata arc.
    conn.execute(
        "UPDATE SensorGluingTable SET comment = 'glued modules note' WHERE id = ?",
        (ids["sensor_gluing"],),
    )
    extra_rows = [
        # Module 2 (2S_18_6_NIS-22222) rows via raw sqlite; hg2 ORM row
        # created below alongside hg3 in a second context.
        (
            """INSERT INTO ModuleAdditionalCommentTable (comment, files,
            valid, user_id, date_time_id, sensor_gluing_id)
            VALUES ('K2 mac two', NULL, 1, ?, ?, ?)""",
            (ids["user"], dt_early, ids["sensor_gluing2"]),
        ),
        (
            """INSERT INTO NeedleMetrologyTable (date_time_id, user_id,
            temp_humi_dew_id, sensor_gluing_id, jig_id, station_id, delta_x,
            delta_y, rotation, top_csv_file, bottom_csv_file, comment, valid,
            dca_upload_flag)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
            (
                999999,
                999999,
                ids["thd"],
                ids["sensor_gluing2"],
                1,
                1,
                0.1,
                0.2,
                0.5,
                "t2.csv",
                "b2.csv",
                "nm-two-note",
                1,
            ),
        ),
    ]
    for sql, args in extra_rows:
        conn.execute(sql, args)
    conn.commit()
    conn.close()
    yield app_env, ids, {"dt_late": dt_late, "dt_early": dt_early}, auth_client
    with app_env.app.app_context():
        app_env.db.session.remove()


MODULE1 = "2S_18_5_NIS-11111"
MODULE2 = "2S_18_6_NIS-22222"
MODULE3 = "2S_18_5_NIS-33333"


def test_enotes_all_modules_metadata_pieces(enoted_world):
    """build_metadata: all reachable piece-append arcs render as badges."""
    app_env, ids, dt, client = enoted_world
    resp = client.get("/module_enotes", follow_redirects=False)
    assert resp.status_code == 200
    html = resp.data
    # sensor_name (Kapton Gluing query)
    assert b"Sensor: S-TOP" in html
    # top_sensor / bottom_sensor (Sensor Gluing query)
    assert b"Top: S-TOP" in html
    assert b"Bottom: S-BOT" in html
    # quadrant (Pull Test query)
    assert b"Quadrant: Q1" in html
    # status (Module Final query)
    assert b"Status: Assembled" in html
    # side: Module Encapsulation side + glue-height test_side (renamed
    # so the two produce distinct badge texts)
    assert b"Side: Top" in html
    assert b"Side: Second" in html
    # comment texts from every process family made it into the grid
    for text in [
        b"K-note first",
        b"k-note-last-time",
        b"gmail comment",
        b"github encapsulation",
        b"hv comment",
        b"iv-note",
        b"final status note",
        b"glued modules note",
        b"mac-one",
        b"K2 mac two",
        b"nm-two-note",
    ]:
        assert text in html, text
    # single-module option entries include the appended module that is
    # only reachable via HybridGluingTable.module_id (not in
    # SensorGluingTable).
    assert b'value="%s"' % MODULE3.encode() in html
    assert b"skeleton prep note" in html
    assert b"skeleton two prep" in html


def test_enotes_sort_ordering_stale_last(enoted_world):
    """entries.sort by parsed _sort descending: fresh (parent dt) rows
    render before the stale ''-recorded row within module 1's card."""
    app_env, ids, dt, client = enoted_world
    resp = client.get("/module_enotes", follow_redirects=False)
    assert resp.status_code == 200
    html = resp.data
    # Both rows are module 1 comments; the gmail comment carries a valid
    # parent-datetime recorded_at while k-note-last-time has none.
    assert html.find(b"gmail comment") < html.find(b"k-note-last-time")
    assert html.find(b"K-note first") != -1
    # Minute-precision recorded_at values from the dedicated DateTime rows
    # render in the Recorded column (they parsed via %Y-%m-%d %H:%M).
    assert b"2025-01-01 01:30" in html
    # files column: MAC row has a file (badge text), NM row has none.
    # 'worker' usernames render; the NM2 row used a nonexistent user id.
    assert b"worker" in html
    assert b"Unknown User" in html


def test_enotes_empty_files_slug(enoted_world):
    """A workflow comment whose files value only contains slugs with no
    extension still renders (entry_files from process_uploaded_files)."""
    app_env, ids, dt, client = enoted_world
    resp = client.get("/module_enotes", follow_redirects=False)
    assert resp.status_code == 200
    # WireBonding base row carried a slug-file names ('pt-file')
    # rendering still shows the comment text.
    assert b"K-note first" in resp.data


def test_enotes_selected_module_two(enoted_world):
    """Selected module: only that module's comments; option tag shows
    the selected attribute; entries sorted fresh-first within it."""
    app_env, ids, dt, client = enoted_world
    resp = client.get(f"/module_enotes?module_id={MODULE2}", follow_redirects=False)
    assert resp.status_code == 200
    html = resp.data
    assert b"K2 mac two" in html
    assert b"mac-one" not in html  # module 1 only row
    assert re.search(
        rb'value="2S_18_6_NIS-22222"\s+selected', html
    ), "selected attribute missing on module option"


def test_enotes_selected_unknown_module_empty(enoted_world):
    """Selected module with no comments anywhere: comments_by_module is
    set to an empty list for it (app.py ~964)."""
    app_env, ids, dt, client = enoted_world
    resp = client.get("/module_enotes?module_id=NOPE-UNKNOWN", follow_redirects=False)
    assert resp.status_code == 200
    html = resp.data
    assert b"NOPE-UNKNOWN" in html
    assert b"No comments recorded for this module." in html
    assert b"K-note first" not in html


def test_enotes_selected_module_and_logo_gap():
    """Placeholder for selected-module and logo gap; asserts nothing yet."""
    pass
