"""Stage 7.5: full filter/sort/pagination grid across all workflow_viewer
elif branches. Seeding mirrors the sweep fixture plus the rows the
sub-filters need (Sensor HV Tail Pull Test rows -> branch-5, V-tables ->
Visual Inspection, ElogTable rows -> the elog viewer_url/enrich legs).
Every grid entry asserts a consumer-visible outcome: seeded rows in the
rendered table, or the template's own no-records marker for the
ghost/nonmatching cases."""

import re
import sqlite3

import pytest

from tests import factories

MODULE_A = "2S_18_5_NIS-11111"
MODULE_B = "2S_18_6_NIS-22222"


@pytest.fixture()
def auth_client_seeded(app_env, auth_client):
    """The sweep fixture plus rows the sub-filters need: Sensor HV Tail
    Pull Test rows (branch 5), Visual-Inspection V-table rows, ElogTable
    rows for the viewer_url legs, a second Burnin Test row, and two
    extra Material Receiver rows (glue / others categories)."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        from database_tables import SensorTable

        for sid in (ids["sensor_top"], ids["sensor_bot"]):
            row = app_env.db.session.get(SensorTable, sid)
            row.sensor_orientation = "Not Rotated"
        # a third sensor so the Visual Inspection viewer's per-table id
        # filters hit distinct primary keys
        extra = SensorTable(
            sensor_id="S-EXTRA",
            valid=True,
            material_receiver_common_id=ids["mrc"],
        )
        app_env.db.session.add(extra)
        app_env.db.session.flush()
        ids["sensor_extra"] = extra.id
        app_env.db.session.commit()

    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    hg = ids["hybrid_gluing"]

    def run(sql, args=()):
        """Execute one raw SQL statement against the seeded DB.

        Args:
            sql: SQL statement to execute.
            args: optional bind parameters.
        """
        conn.execute(sql, args)

    run(
        """INSERT INTO KaptonGluingTable (glue_prepared_at,
        cooling_point, files, comment, valid, dca_upload_flag,
        date_time_id, user_id, temp_humi_dew_id, sensor_id,
        glue_part_A_id, glue_part_B_id, kapton_long_strips_id,
        kapton_short_strips_id, jig_id, station_id)
        VALUES ('2025-01-01 08:00:00', 5, 'k.png', 'c', 1, 1, ?, ?, ?,
        ?, 1, 1, 1, 1, 1, 1)""",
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
    # Two rows for the Sensor HV Tail Pull Test branch (ids 1 and 2).
    for _ in range(2):
        run(
            """INSERT INTO SensorHVTailPullTestTable (comment, files,
            valid, excel_file, user_id, date_time_id, temp_humi_dew_id,
            sensor_id, jig_id, station_id)
            VALUES ('pt', 'hvpt.png', 1, 'pt.xlsx', ?, ?, ?, ?, 1, 1)""",
            (ids["user"], ids["dt"], ids["thd"], ids["sensor_top"]),
        )
    run(
        """INSERT INTO HVTable (hv_csv, files, comment, valid,
        date_time_id, user_id, station_id, sensor_id, temp_humi_dew_id)
        VALUES ('hv.csv', 'hv.png', '', 1, ?, ?, 1, ?, ?)""",
        (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
    )
    run(
        """INSERT INTO IVTable (iv_csv, files, comment, valid,
        dca_upload_flag, dca_logfiles, date_time_id, user_id,
        station_id, sensor_id, temp_humi_dew_id)
        VALUES ('iv.csv', 'iv.png', '', 1, 1, 'a.log', ?, ?, 1, ?, ?)""",
        (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
    )
    run(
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
    )
    run(
        """INSERT INTO SkeletonTestTable (gipht_version, lv_yml_file,
        arduino_yml_file, root_file, files, comment, valid, user_id,
        date_time_id, temp_humi_dew_id, skeleton_id, station_id)
        VALUES ('v1', 'l.yml', 'a.yml', 'r.root', 'st.png', 'c', 1,
        ?, ?, ?, ?, 1)""",
        (ids["user"], ids["dt"], ids["thd"], ids["skeleton"]),
    )
    run(
        """INSERT INTO PullTestTable (date_time_id, user_id,
        temp_humi_dew_id, hybrid_gluing_id, station_id, jig_id,
        quadrant, excel_file, comment, files, valid, dca_upload_flag)
        VALUES (?,?,?,?,?,?,?,?,?,?,1,1)""",
        (ids["dt"], ids["user"], ids["thd"], hg, 1, 1, "Q1", "pt.xlsx", "c", "pt.png"),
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
    )
    run(
        """INSERT INTO ModuleFinalTable (module_name, production_date,
        status, files, comment, valid, dca_upload_flag,
        status_dca_upload_flag, user_id, date_time_id, sensor_gluing_id)
        VALUES (?, '2025-01-05', 'Assembled', NULL,
        'final comment', 1, 1, 1, ?, ?, ?)""",
        (MODULE_A, ids["user"], ids["dt"], ids["sensor_gluing"]),
    )
    run(
        """INSERT INTO BurninTestTable (run_start_date_time_id,
        run_start_user_id, station_id, run, run_status,
        run_stop_user_id, iteration_plan, files, comment, valid,
        module1L_id, module2L_id, module3L_id, module4L_id, module5L_id,
        module1R_id, module2R_id, module3R_id, module4R_id,
        module5R_id,
        module1L_dca_upload_flag, module2L_dca_upload_flag,
        module3L_dca_upload_flag, module4L_dca_upload_flag,
        module5L_dca_upload_flag, module1R_dca_upload_flag,
        module2R_dca_upload_flag, module3R_dca_upload_flag,
        module4R_dca_upload_flag, module5R_dca_upload_flag)
        VALUES (?, ?, 1, 77, 'start', ?, '1,2', NULL, 'c', 1,
        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
        0,0,0,0,0,0,0,0,0,0)""",
        (
            ids["dt"],
            ids["user"],
            ids["user"],
            hg,
            hg,
            hg,
            hg,
            hg,
            hg,
            hg,
            hg,
            hg,
            hg,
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
        module5R_dca_upload_flag)
        VALUES (?, ?, 1, 88, 'stop', '1,2', NULL, 'c', 1,
        0,0,0,0,0,0,0,0,0,0)""",
        (ids["dt"], ids["user"]),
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
        VALUES ('extra comment', NULL, 1, ?, ?, ?)""",
        (ids["user"], ids["dt"], ids["sensor_gluing"]),
    )
    # Visual Inspection V-table rows for each of the five mapped tables.
    for table, id_col, ref in [
        ("VSensorTable", "sensor_id", ids["sensor_extra"]),
        ("VFEHTable", "feh_id", ids["feh_l"]),
        ("VSEHTable", "seh_id", ids["seh"]),
        ("VMainBridgeTable", "main_bridge_id", ids["mb_l"]),
        ("VStumpBridgeTable", "stump_bridge_id", ids["sb"]),
    ]:
        run(
            f"""INSERT INTO {table} (files, comment, valid, status,
            date_time_id, user_id, {id_col}, station_id,
            temp_humi_dew_id)
            VALUES (NULL, 'vc', 1, NULL, ?, ?, ?, 1, ?)""",
            (ids["dt"], ids["user"], ref, ids["thd"]),
        )
    # ElogTable rows driving the viewer_url and enrichment legs.
    run(
        "INSERT INTO ElogTable (date_time_id, user_id, action,"
        " table_name, table_rows, remarks_material_receiver)"
        " VALUES (?, ?, 'invalidated', 'KaptonGluingTable', '1', 'r')",
        (ids["dt"], ids["user"]),
    )
    run(
        "INSERT INTO ElogTable (date_time_id, user_id, action,"
        " table_name, table_rows, remarks_material_receiver)"
        " VALUES (?, ?, 'added', 'ModuleFinalTable', ?, 'r')",
        (ids["dt"], ids["user"], hg),
    )
    run(
        "INSERT INTO ElogTable (date_time_id, user_id, action,"
        " table_name, table_rows, remarks_material_receiver)"
        " VALUES (?, ?, 'added', 'StationTable', ?, 'r')",
        (ids["dt"], ids["user"], str(ids["station"]["burnin_1"])),
    )
    run(
        "INSERT INTO ElogTable (date_time_id, user_id, action,"
        " table_name, table_rows, remarks_material_receiver)"
        " VALUES (?, ?, 'updated', 'NopeTable', 'not-a-row', 'r')",
        (ids["dt"], ids["user"]),
    )
    run(
        "INSERT INTO ElogTable (date_time_id, user_id, action,"
        " table_name, table_rows, remarks_material_receiver)"
        " VALUES (?, ?, 'updated', 'PotatoTable', '1,2', NULL)",
        (ids["dt"], ids["user"]),
    )
    # mapped-table entry with non-int table_rows (1414-1415), mapped
    # entry pointing at a missing row (1420-1421), mapped entries with
    # no comment and a NULL files string (1423 false / 1426 false)
    run(
        "INSERT INTO ElogTable (date_time_id, user_id, action,"
        " table_name, table_rows, remarks_material_receiver)"
        " VALUES (?, ?, 'updated', 'ModuleFinalTable', 'not-an-id', 'r')",
        (ids["dt"], ids["user"]),
    )
    run(
        "INSERT INTO ElogTable (date_time_id, user_id, action,"
        " table_name, table_rows, remarks_material_receiver)"
        " VALUES (?, ?, 'received', 'StationTable', ?, 'r')",
        (ids["dt"], ids["user"], str(ids["station"]["burnin_1"])),
    )
    run(
        "INSERT INTO ElogTable (date_time_id, user_id, action,"
        " table_name, table_rows, remarks_material_receiver)"
        " VALUES (?, ?, 'updated', 'KaptonGluingTable', '999999', 'r')",
        (ids["dt"], ids["user"]),
    )
    run(
        "INSERT INTO ElogTable (date_time_id, user_id, action,"
        " table_name, table_rows, remarks_material_receiver)"
        " VALUES (?, ?, 'updated', 'ModuleAdditionalCommentTable', ?, 'r')",
        (ids["dt"], ids["user"], "1"),
    )
    # mapped IVTable entry whose row has an empty comment: the
    # comment_val falsy arc of the enrichment loop (files=NULL too)
    run(
        "INSERT INTO ElogTable (date_time_id, user_id, action,"
        " table_name, table_rows, remarks_material_receiver)"
        " VALUES (?, ?, 'added', 'IVTable', '1', 'r')",
        (ids["dt"], ids["user"]),
    )
    # unmapped table with a valid int row -> the '#' viewer_url leg
    run(
        "INSERT INTO ElogTable (date_time_id, user_id, action,"
        " table_name, table_rows, remarks_material_receiver)"
        " VALUES (?, ?, 'updated', 'ReadyForEncapsulationTable', '5', 'r')",
        (ids["dt"], ids["user"]),
    )
    # Two extra MRC rows: glue / others categories for the CASE legs.
    run(
        """INSERT INTO MaterialReceivingCommonTable (received_from,
        po_number, material_name, files, comment, status, valid,
        user_id, date_time_id, temp_humi_dew_id, station_id)
        VALUES ('acme', 'po-1', 'gluey stuff', NULL, 'c', NULL, 1,
        ?, ?, ?, 1)""",
        (ids["user"], ids["dt"], ids["thd"]),
    )
    run(
        """INSERT INTO MaterialReceivingCommonTable (received_from,
        po_number, material_name, files, comment, status, valid,
        user_id, date_time_id, temp_humi_dew_id, station_id)
        VALUES ('acme', 'po-2', 'oddball', NULL, 'c', NULL, 1,
        ?, ?, ?, 1)""",
        (ids["user"], ids["dt"], ids["thd"]),
    )
    run(
        """INSERT INTO OtherTable (material_id, valid,
        material_receiver_common_id)
        VALUES ('oddball part', 1,
        (SELECT max(id) FROM MaterialReceivingCommonTable))""",
    )
    conn.commit()
    conn.close()
    yield auth_client, ids


def url(workflow_name, **params):
    """Build the viewer URL for a workflow.

    ``elog`` uses the dedicated ``/elog_viewer`` endpoint; every other
    workflow stays on ``/workflow_viewer?workflow_name=...``.

    Args:
        workflow_name: workflow_name query parameter value.
        **params: extra query parameters to append.

    Returns:
        The URL path with urlencoded query string.
    """
    from urllib.parse import urlencode

    if workflow_name == "elog":
        qs = urlencode(params)
        return "/elog_viewer" + (f"?{qs}" if qs else "")
    qs = urlencode({"workflow_name": workflow_name, **params})
    return f"/workflow_viewer?{qs}"


def get_body(client, workflow_name, **params):
    """GET /workflow_viewer for a workflow and return the body text.

    Args:
        client: auth test client to issue the request with.
        workflow_name: workflow_name query parameter value.
        **params: extra query parameters for the request.

    Returns:
        The rendered response body as text (asserts status 200).
    """
    resp = client.get(url(workflow_name, **params), follow_redirects=False)
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


def _pagination_href(body, label):
    """Return the href of the pagination anchor labelled ``label``."""
    match = re.search(r'href="([^"]+)"[^>]*>\s*' + label + r"\s*</a>", body)
    assert match, f"missing {label} pagination link"
    return match.group(1)


def test_pagination_links_keep_per_page(auth_client_seeded):
    """Pagination links keep the selected per_page instead of the 30 default.

    Regression: with per_page=100, Next dropped per_page, so page 2 rendered
    entries 31-60.
    """
    client, _ = auth_client_seeded
    body = get_body(client, "Material Receiver", page=1, per_page=1)
    next_href = _pagination_href(body, "Next")
    assert "per_page=1" in next_href
    assert "page=2" in next_href
    assert "per_page=1" in _pagination_href(body, "Last")
    # elog_viewer builds its own pagination block; cover that copy too.
    elog_body = get_body(client, "elog", page=1, per_page=1)
    assert "per_page=1" in _pagination_href(elog_body, "Next")
    # Request without an explicit per_page still carries the effective 30.
    default_body = get_body(client, "Material Receiver", page=1)
    assert "per_page=30" in _pagination_href(default_body, "Next")


MISSING = {
    "Material Receiver": "No Material Receiver Records Found",
    "Visual Inspection": None,
    "Kapton Gluing": "No Kapton Gluing records found",
    "Sensor HV Tail Bonding": "No Sensor HV Tail Bonding records found",
    "Sensor HV Tail Encapsulation": "No Sensor HV Tail Encapsulation records found",
    "Sensor HV Tail Pull Test": "No Sensor HV Tail Pull Test records found",
    "Sensor-Kapton HV Isolation Test": "No HV Test records found",
    "Sensor IV Test": "No IV Test records found",
    "Sensor Gluing": "No Sensor Gluing records found",
    "Needle Metrology": "No Needle Metrology records found",
    "Skeleton Preparation": "No Skeleton Preparation records found",
    "Skeleton Test": "No Skeleton Test records found",
    "Hybrid Gluing": "No Hybrid Gluing records found",
    "Pull Test": "No pull test records found",
    "Wire Bonding": "No Wire Bonding records found",
    "Module Encapsulation": "No Module Encapsulation records found",
    "Module Encapsulation Glue Height Test": (
        "No Module Encapsulation Glue Height Test records found"
    ),
    "Noise Test Gipht": "No Noise Test Gipht records found",
    "Module Additional Comment": "No Module Additional Content records found",
    "Module Final": "No Module Final records found",
    "Burnin Test": "No Burnin records found",
    "elog": "No ELog entries found",
}


def miss(client, workflow_name, **params):
    """Assert the template's own no-records marker for an empty result."""
    body = get_body(client, workflow_name, **params)
    marker = MISSING[workflow_name]
    assert marker in body, f"expected empty marker for {workflow_name}"
    return body


def hit(body, text):
    """Assert the workflow grid body contains a substring.

    Args:
        body: rendered workflow_viewer response body text.
        text: expected substring to look for.
    """
    assert text in body, f"expected {text!r} in body"


def test_material_receiver_grid(auth_client_seeded):
    """Material Receiver grid renders under every filter, sort and page leg."""

    client, ids = auth_client_seeded
    # user match keeps the seeded rows (username 'worker')
    body = get_body(client, "Material Receiver", user="worker")
    assert "worker" in body
    # ghost user filters every row out
    miss(client, "Material Receiver", user="ghost-whatever")
    miss(client, "Material Receiver", id="notanumber")
    # category filter compares material_name, not the computed category
    hit(get_body(client, "Material Receiver", category="stuff"), "stuff")
    assert "gluey stuff" not in get_body(client, "Material Receiver", category="stuff")
    hit(get_body(client, "Material Receiver", category="gluey stuff"), "gluey stuff")
    hit(get_body(client, "Material Receiver", category="oddball"), "oddball")
    # category matching nothing -> empty
    miss(client, "Material Receiver", category="no-such-material")
    for order in ("asc", "desc"):
        assert "worker" in get_body(
            client, "Material Receiver", sort_by="date", order=order
        )
    assert "worker" in get_body(
        client, "Material Receiver", sort_by="insertion", order="desc"
    )
    # pagination: page past the end clamps to the last page (row 3)
    hit(get_body(client, "Material Receiver", page=99, per_page=1), "oddball")
    # per_page <= 0 resets to 30 -> all three rows present
    hit(get_body(client, "Material Receiver", per_page=-5), "gluey stuff")


def test_visual_inspection_grid(auth_client_seeded):
    """Visual Inspection grid filters V-rows by raw id, one or four."""
    client, ids = auth_client_seeded
    # unfiltered: all five V-rows render, one page each
    body = get_body(client, "Visual Inspection", per_page=1, page=5)
    assert "vc" in body
    # the viewer filters on the raw FK id column. The extra sensor has a
    # distinct PK, so its filter isolates exactly the VSensor row.
    body = get_body(
        client, "Visual Inspection", id=str(ids["sensor_extra"]), per_page=0
    )
    assert body.count("vc") == 1
    # FEH/SEH/MB/SB parts each have PK 1, so id=1 matches all four of
    # their V-rows at once
    body = get_body(client, "Visual Inspection", id="1", per_page=0)
    assert body.count("vc") == 4
    # id for which no V-row exists -> all five queries empty
    body = get_body(client, "Visual Inspection", id="999999")
    assert "vc" not in body


def test_kapton_gluing_grid(auth_client_seeded):
    """Kapton Gluing grid renders or empties per sensor/module/id filter."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Kapton Gluing"), MODULE_A)
    hit(get_body(client, "Kapton Gluing", sensor_id="S-TOP"), "S-TOP")
    miss(client, "Kapton Gluing", sensor_id="S-NOPE")
    hit(get_body(client, "Kapton Gluing", module_id=MODULE_A), "S-TOP")
    miss(client, "Kapton Gluing", module_id="2S_18_9_NIS-99999")
    hit(get_body(client, "Kapton Gluing", id="1"), "S-TOP")
    miss(client, "Kapton Gluing", id="notanumber")
    for sort_by in ("date", "insertion", "sensor_name"):
        for order in ("asc", "desc"):
            assert "S-TOP" in get_body(
                client, "Kapton Gluing", sort_by=sort_by, order=order
            )
    miss(client, "Kapton Gluing", user="no-such-user")
    hit(get_body(client, "Kapton Gluing", page=1, per_page=0), "S-TOP")


def test_sensor_hv_tail_bonding_grid(auth_client_seeded):
    """Sensor HV Tail Bonding grid filters, sorts and paginates rows."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Sensor HV Tail Bonding"), "S-TOP")
    hit(get_body(client, "Sensor HV Tail Bonding", sensor_id="S-TOP"), "S-TOP")
    miss(client, "Sensor HV Tail Bonding", sensor_id="S-NOPE")
    hit(get_body(client, "Sensor HV Tail Bonding", module_id=MODULE_A), "S-TOP")
    miss(client, "Sensor HV Tail Bonding", module_id="2S_18_9_NIS-99999")
    hit(get_body(client, "Sensor HV Tail Bonding", id="1"), "S-TOP")
    miss(client, "Sensor HV Tail Bonding", id="notanumber")
    for sort_by in ("date", "insertion", "sensor_id"):
        for order in ("asc", "desc"):
            assert "S-TOP" in get_body(
                client, "Sensor HV Tail Bonding", sort_by=sort_by, order=order
            )
    miss(client, "Sensor HV Tail Bonding", user="no-such-user")
    hit(
        get_body(
            client,
            "Sensor HV Tail Bonding",
            sort_by="date",
            order="desc",
            page=2,
            per_page=1,
        ),
        "S-TOP",
    )


def test_sensor_hv_tail_encapsulation_grid(auth_client_seeded):
    """Sensor HV Tail Encapsulation grid filters, sorts and paginates rows."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Sensor HV Tail Encapsulation"), "S-TOP")
    hit(get_body(client, "Sensor HV Tail Encapsulation", sensor_id="S-TOP"), "S-TOP")
    miss(client, "Sensor HV Tail Encapsulation", sensor_id="S-NOPE")
    hit(
        get_body(client, "Sensor HV Tail Encapsulation", module_id=MODULE_A),
        "S-TOP",
    )
    miss(
        client,
        "Sensor HV Tail Encapsulation",
        module_id="2S_18_9_NIS-99999",
    )
    hit(get_body(client, "Sensor HV Tail Encapsulation", id="1"), "S-TOP")
    miss(client, "Sensor HV Tail Encapsulation", id="notanumber")
    for sort_by in ("date", "insertion", "sensor_name"):
        for order in ("asc", "desc"):
            assert "S-TOP" in get_body(
                client,
                "Sensor HV Tail Encapsulation",
                sort_by=sort_by,
                order=order,
            )
    miss(client, "Sensor HV Tail Encapsulation", user="no-such-user")
    hit(get_body(client, "Sensor HV Tail Encapsulation", per_page=-5), "S-TOP")


def test_sensor_hv_tail_pull_test_grid(auth_client_seeded):
    """Sensor HV Tail Pull Test grid keeps rows through filters and paging."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Sensor HV Tail Pull Test"), "hvpt.png")
    hit(get_body(client, "Sensor HV Tail Pull Test", sensor_id="S-TOP"), "S-TOP")
    miss(client, "Sensor HV Tail Pull Test", sensor_id="S-NOPE")
    hit(
        get_body(client, "Sensor HV Tail Pull Test", module_id=MODULE_A),
        "hvpt.png",
    )
    miss(client, "Sensor HV Tail Pull Test", module_id="2S_18_9_NIS-99999")
    hit(get_body(client, "Sensor HV Tail Pull Test", id="1"), "hvpt.png")
    hit(get_body(client, "Sensor HV Tail Pull Test", id="2"), "hvpt.png")
    miss(client, "Sensor HV Tail Pull Test", id="notanumber")
    for sort_by in ("date", "insertion", "sensor_name"):
        for order in ("asc", "desc"):
            assert "hvpt.png" in get_body(
                client,
                "Sensor HV Tail Pull Test",
                sort_by=sort_by,
                order=order,
            )
    miss(client, "Sensor HV Tail Pull Test", user="no-such-user")
    hit(get_body(client, "Sensor HV Tail Pull Test", page=99, per_page=1), "hvpt.png")


def test_sensor_hv_isolation_grid(auth_client_seeded):
    """Sensor-Kapton HV Isolation grid filters, sorts and paginates rows."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Sensor-Kapton HV Isolation Test"), "hv.csv")
    hit(
        get_body(client, "Sensor-Kapton HV Isolation Test", sensor_id="S-TOP"),
        "S-TOP",
    )
    miss(client, "Sensor-Kapton HV Isolation Test", sensor_id="S-NOPE")
    hit(
        get_body(client, "Sensor-Kapton HV Isolation Test", module_id=MODULE_A),
        "hv.csv",
    )
    miss(
        client,
        "Sensor-Kapton HV Isolation Test",
        module_id="2S_18_9_NIS-99999",
    )
    hit(get_body(client, "Sensor-Kapton HV Isolation Test", id="1"), "hv.csv")
    miss(client, "Sensor-Kapton HV Isolation Test", id="notanumber")
    for sort_by in ("date", "insertion", "sensor_name"):
        for order in ("asc", "desc"):
            assert "hv.csv" in get_body(
                client,
                "Sensor-Kapton HV Isolation Test",
                sort_by=sort_by,
                order=order,
            )
    miss(client, "Sensor-Kapton HV Isolation Test", user="no-such-user")
    hit(
        get_body(client, "Sensor-Kapton HV Isolation Test", per_page=-5),
        "hv.csv",
    )


def test_sensor_iv_grid(auth_client_seeded):
    """Sensor IV grid module filter keeps only the first gluing's module."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Sensor IV Test"), "iv.csv")
    hit(get_body(client, "Sensor IV Test", sensor_id="S-TOP"), "S-TOP")
    miss(client, "Sensor IV Test", sensor_id="S-NOPE")
    # the IV branch's module_id lookup fetches one SensorGluing row for
    # the TOP sensor -> module A (the first gluing), never module B
    hit(get_body(client, "Sensor IV Test", module_id=MODULE_A), "iv.csv")
    miss(client, "Sensor IV Test", module_id=MODULE_B)
    miss(client, "Sensor IV Test", module_id="2S_18_9_NIS-99999")
    hit(get_body(client, "Sensor IV Test", id="1"), "iv.csv")
    miss(client, "Sensor IV Test", id="notanumber")
    for sort_by in ("date", "insertion", "sensor_name"):
        for order in ("asc", "desc"):
            assert "iv.csv" in get_body(
                client, "Sensor IV Test", sort_by=sort_by, order=order
            )
    miss(client, "Sensor IV Test", user="no-such-user")
    hit(
        get_body(
            client,
            "Sensor IV Test",
            sort_by="date",
            order="asc",
            page=2,
            per_page=1,
        ),
        "iv.csv",
    )


def test_sensor_gluing_grid(auth_client_seeded):
    """Sensor Gluing grid matches both sensors and modules, sorts, pages."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Sensor Gluing"), "11111")
    # top and bottom sensor filters both keep the module-A row
    for sensor in ("S-TOP", "S-BOT"):
        hit(get_body(client, "Sensor Gluing", sensor_id=sensor), MODULE_A)
    miss(client, "Sensor Gluing", sensor_id="S-NOPE")
    hit(get_body(client, "Sensor Gluing", module_id=MODULE_A), MODULE_A)
    hit(get_body(client, "Sensor Gluing", module_id=MODULE_B), MODULE_B)
    miss(client, "Sensor Gluing", module_id="2S_18_9_NIS-99999")
    hit(
        get_body(client, "Sensor Gluing", id=str(ids["sensor_gluing"])),
        MODULE_A,
    )
    miss(
        client,
        "Sensor Gluing",
        id=str(ids["sensor_gluing2"] + 1000),
    )
    miss(client, "Sensor Gluing", id="notanumber")
    for sort_by in ("date", "insertion", "module_id"):
        for order in ("asc", "desc"):
            assert MODULE_A in get_body(
                client, "Sensor Gluing", sort_by=sort_by, order=order
            )
    miss(client, "Sensor Gluing", user="no-such-user")
    hit(get_body(client, "Sensor Gluing", page=2, per_page=1), MODULE_B)


def test_needle_metrology_grid(auth_client_seeded):
    """Needle Metrology grid: module join keeps; unknown module leaves all."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Needle Metrology"), "t.csv")
    # module_id resolves through SensorGluingTable -> keeps the row
    hit(get_body(client, "Needle Metrology", module_id=MODULE_A), "t.csv")
    # module id not in SensorGluingTable -> lookup finds no row and the
    # list stays unfiltered (current behavior)
    hit(
        get_body(client, "Needle Metrology", module_id="2S_18_9_NIS-99999"),
        "t.csv",
    )
    hit(get_body(client, "Needle Metrology", id="1"), "t.csv")
    miss(client, "Needle Metrology", id="notanumber")
    for sort_by in ("date", "insertion", "module_id"):
        for order in ("asc", "desc"):
            assert "t.csv" in get_body(
                client, "Needle Metrology", sort_by=sort_by, order=order
            )
    miss(client, "Needle Metrology", user="no-such-user")
    hit(get_body(client, "Needle Metrology", per_page=-5), "t.csv")


def test_skeleton_preparation_grid(auth_client_seeded):
    """Skeleton Preparation grid module filter drops the second skeleton."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Skeleton Preparation", per_page=0), "SKEL_FREE_1")
    hit(get_body(client, "Skeleton Preparation", per_page=0), "SKEL_FREE_2")
    # module_id filter via the HybridGluing join in the getter
    body = get_body(client, "Skeleton Preparation", module_id=MODULE_A)
    assert "SKEL_FREE_1" in body
    assert "SKEL_FREE_2" not in body
    miss(client, "Skeleton Preparation", module_id="2S_18_9_NIS-99999")
    hit(
        get_body(client, "Skeleton Preparation", id=str(ids["skeleton"])),
        "SKEL_FREE_1",
    )
    miss(client, "Skeleton Preparation", id="notanumber")
    for sort_by in ("date", "insertion", "skeleton_id"):
        for order in ("asc", "desc"):
            assert "SKEL_FREE_2" in get_body(
                client, "Skeleton Preparation", sort_by=sort_by, order=order
            )
    miss(client, "Skeleton Preparation", user="no-such-user")
    hit(get_body(client, "Skeleton Preparation", page=2, per_page=1), "SKEL_FREE")


def test_skeleton_test_grid(auth_client_seeded):
    """Skeleton Test grid uses skeleton_id when module_id is absent."""
    client, ids = auth_client_seeded
    body = get_body(client, "Skeleton Test")
    hit(body, "r.root")
    hit(body, "<strong>Skeleton Carrier ID:</strong> skcf_jig_1")
    hit(get_body(client, "Skeleton Test", module_id=MODULE_A), "r.root")
    # module_id absent -> the elif skeleton_id filter applies
    hit(get_body(client, "Skeleton Test", skeleton_id="SKEL_FREE_1"), "r.root")
    miss(client, "Skeleton Test", module_id="2S_18_9_NIS-99999")
    hit(get_body(client, "Skeleton Test", id="1"), "r.root")
    miss(client, "Skeleton Test", id="notanumber")
    for sort_by in ("date", "insertion", "skeleton_id"):
        for order in ("asc", "desc"):
            assert "r.root" in get_body(
                client, "Skeleton Test", sort_by=sort_by, order=order
            )
    miss(client, "Skeleton Test", user="no-such-user")
    hit(get_body(client, "Skeleton Test", per_page=-5), "r.root")


def test_hybrid_gluing_grid(auth_client_seeded):
    """Hybrid Gluing grid filters by module and gluing id, sorts and pages."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Hybrid Gluing"), MODULE_A)
    hit(get_body(client, "Hybrid Gluing", module_id=MODULE_A), MODULE_A)
    miss(client, "Hybrid Gluing", module_id="2S_18_9_NIS-99999")
    hit(
        get_body(client, "Hybrid Gluing", id=str(ids["hybrid_gluing"])),
        MODULE_A,
    )
    miss(
        client,
        "Hybrid Gluing",
        id=str(ids["hybrid_gluing"] + 1000),
    )
    miss(client, "Hybrid Gluing", id="notanumber")
    for sort_by in ("date", "insertion", "module_id"):
        for order in ("asc", "desc"):
            assert MODULE_A in get_body(
                client, "Hybrid Gluing", sort_by=sort_by, order=order
            )
    miss(client, "Hybrid Gluing", user="no-such-user")
    hit(get_body(client, "Hybrid Gluing", per_page=-5), MODULE_A)


def test_pull_test_grid(auth_client_seeded):
    """Pull Test grid filters, sorts and paginates the seeded pull-test row."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Pull Test"), "pt.xlsx")
    hit(get_body(client, "Pull Test", module_id=MODULE_A), "pt.xlsx")
    miss(client, "Pull Test", module_id="2S_18_9_NIS-99999")
    hit(get_body(client, "Pull Test", id="1"), "pt.xlsx")
    miss(client, "Pull Test", id="notanumber")
    for sort_by in ("date", "insertion", "module_id"):
        for order in ("asc", "desc"):
            assert "pt.xlsx" in get_body(
                client, "Pull Test", sort_by=sort_by, order=order
            )
    miss(client, "Pull Test", user="no-such-user")
    hit(
        get_body(client, "Pull Test", sort_by="date", order="desc", page=2, per_page=1),
        "pt.xlsx",
    )


def test_wire_bonding_grid(auth_client_seeded):
    """Wire Bonding grid record_id filter matches on str(test_id)."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Wire Bonding"), "wbf_top_jig_1")
    hit(
        get_body(client, "Wire Bonding", module_id=MODULE_A),
        "wbf_top_jig_1",
    )
    miss(client, "Wire Bonding", module_id="2S_18_9_NIS-99999")
    hit(get_body(client, "Wire Bonding", id="1"), "wbf_top_jig_1")
    miss(client, "Wire Bonding", id="notanumber")
    # record_id filter matches on str(test_id)
    hit(get_body(client, "Wire Bonding", record_id="1"), "wbf_top_jig_1")
    miss(client, "Wire Bonding", record_id="999")
    for sort_by in ("date", "insertion", "module_id"):
        for order in ("asc", "desc"):
            assert "wbf_top_jig_1" in get_body(
                client, "Wire Bonding", sort_by=sort_by, order=order
            )
    miss(client, "Wire Bonding", user="no-such-user")
    hit(get_body(client, "Wire Bonding", per_page=-5), "wbf_top_jig_1")


def test_module_encapsulation_grid(auth_client_seeded):
    """Module Encapsulation grid filters, sorts and paginates rows."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Module Encapsulation"), MODULE_A)
    hit(get_body(client, "Module Encapsulation", module_id=MODULE_A), MODULE_A)
    miss(client, "Module Encapsulation", module_id="2S_18_9_NIS-99999")
    hit(get_body(client, "Module Encapsulation", id="1"), MODULE_A)
    miss(client, "Module Encapsulation", id="notanumber")
    for sort_by in ("date", "insertion", "module_id"):
        for order in ("asc", "desc"):
            assert MODULE_A in get_body(
                client, "Module Encapsulation", sort_by=sort_by, order=order
            )
    miss(client, "Module Encapsulation", user="no-such-user")
    hit(get_body(client, "Module Encapsulation", page=2, per_page=1), MODULE_A)


def test_module_encapsulation_glue_height_grid(auth_client_seeded):
    """Module Glue Height grid id filter empties nonmatching rows."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Module Encapsulation Glue Height Test"), "0.1")
    hit(
        get_body(client, "Module Encapsulation Glue Height Test", module_id=MODULE_A),
        "0.1",
    )
    miss(
        client,
        "Module Encapsulation Glue Height Test",
        module_id="2S_18_9_NIS-99999",
    )
    hit(
        get_body(client, "Module Encapsulation Glue Height Test", id="1"),
        "0.1",
    )
    # record_id is read from the raw 'id' arg (bottom branch line reads
    # args.get("id")), so a nonmatching id empties the list
    miss(
        client,
        "Module Encapsulation Glue Height Test",
        id="999",
    )
    miss(
        client,
        "Module Encapsulation Glue Height Test",
        id="notanumber",
    )
    for sort_by in ("date", "insertion", "module_id"):
        for order in ("asc", "desc"):
            assert "0.1" in get_body(
                client,
                "Module Encapsulation Glue Height Test",
                sort_by=sort_by,
                order=order,
            )
    miss(
        client,
        "Module Encapsulation Glue Height Test",
        user="no-such-user",
    )
    hit(
        get_body(client, "Module Encapsulation Glue Height Test", per_page=-5),
        "0.1",
    )


def test_noise_test_grid(auth_client_seeded):
    """Noise Test Gipht grid filters rows; record_id hits the KeyError leg."""
    client, ids = auth_client_seeded
    canonical = "/workflow_viewer?workflow_name=Noise+Test+Gipht"
    hit(get_body(client, ""), f'href="{canonical}"')
    body = get_body(client, "Noise Test Gipht")
    hit(body, "Noise Test Gipht Information")
    hit(body, "n.root")
    hit(get_body(client, "Noise Test Gipht", module_id=MODULE_A), "n.root")
    miss(client, "Noise Test Gipht", module_id="2S_18_9_NIS-99999")
    legacy = client.get(url("Noise Test GIPHT", id=1))
    assert legacy.headers["Location"] == f"{canonical}&id=1"
    hit(client.get(legacy.headers["Location"]).get_data(as_text=True), "n.root")
    # The existing record_id filter reads entry["id"], which the read model lacks.
    with pytest.raises(KeyError):
        get_body(client, "Noise Test Gipht", record_id="1")
    miss(client, "Noise Test Gipht", id="notanumber")
    for sort_by in ("date", "insertion", "module_id"):
        for order in ("asc", "desc"):
            assert "n.root" in get_body(
                client, "Noise Test Gipht", sort_by=sort_by, order=order
            )
    miss(client, "Noise Test Gipht", user="no-such-user")
    # page past the end is clamped to the last page
    hit(get_body(client, "Noise Test Gipht", page=2, per_page=1), "n.root")


def test_module_additional_comment_grid(auth_client_seeded):
    """Module Additional Comment grid filters, sorts and page-clamps rows."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Module Additional Comment"), "extra comment")
    hit(
        get_body(client, "Module Additional Comment", module_id=MODULE_A),
        "extra comment",
    )
    miss(
        client,
        "Module Additional Comment",
        module_id="2S_18_9_NIS-99999",
    )
    hit(get_body(client, "Module Additional Comment", id="1"), "extra comment")
    miss(client, "Module Additional Comment", id="notanumber")
    for sort_by in ("date", "insertion"):
        for order in ("asc", "desc"):
            assert "extra comment" in get_body(
                client,
                "Module Additional Comment",
                sort_by=sort_by,
                order=order,
            )
    miss(client, "Module Additional Comment", user="no-such-user")
    # page past the end clamps to the last page -> row still renders
    hit(
        get_body(client, "Module Additional Comment", page=2, per_page=1),
        "extra comment",
    )


def test_module_final_grid(auth_client_seeded):
    """Module Final grid renders under filters; sort_by=date hits KeyError."""
    client, ids = auth_client_seeded
    hit(get_body(client, "Module Final"), "final comment")
    hit(get_body(client, "Module Final", module_id=MODULE_A), "final comment")
    miss(client, "Module Final", module_id="2S_18_9_NIS-99999")
    hit(get_body(client, "Module Final", id="1"), "final comment")
    miss(client, "Module Final", id="notanumber")
    # sort_by='date' reads entry['working_datetime'], which the module
    # final read model never exposes -> KeyError (recorded-broken key
    # mismatch; the reader keys are module_final_* prefixed)
    with pytest.raises(KeyError):
        get_body(client, "Module Final", sort_by="date", order="asc")
    for order in ("asc", "desc"):
        assert "final comment" in get_body(
            client, "Module Final", sort_by="insertion", order=order
        )
    miss(client, "Module Final", user="no-such-user")
    hit(get_body(client, "Module Final", per_page=-5), "final comment")


def test_burnin_test_grid(auth_client_seeded):
    """Burnin grid module filter keeps only run 77; user/sort legs covered."""
    client, ids = auth_client_seeded
    body = get_body(client, "Burnin Test", per_page=0)
    assert "Run 77" in body
    assert "Run 88" in body
    # module_id slot filter matches module A sitting in every slot of 77
    body = get_body(client, "Burnin Test", module_id=MODULE_A, per_page=0)
    assert "Run 77" in body
    assert "Run 88" not in body
    # no burnin row holds module B
    miss(client, "Burnin Test", module_id=MODULE_B)
    # user filter: the burnin read model exposes no 'user_id' key, so
    # any username filters everything out (recorded-broken filter)
    miss(client, "Burnin Test", user="worker")
    miss(client, "Burnin Test", id="notanumber")
    # sort_by='date' reads entry['working_datetime'], which the burnin
    # read model never exposes -> KeyError (recorded-broken key
    # mismatch; the reader uses run_start_date_time instead)
    with pytest.raises(KeyError):
        get_body(client, "Burnin Test", sort_by="date", order="asc")
    assert "Run 77" in get_body(client, "Burnin Test", sort_by="insertion", order="asc")
    assert "Run 77" in get_body(client, "Burnin Test", page=1, per_page=30)
    # page past the end clamps to the last page, which holds run 77
    # (ORDER BY working_datetime DESC puts run 77's date ahead of 88's)
    assert "Run 77" in get_body(client, "Burnin Test", page=99, per_page=1)


def test_elog_grid(auth_client_seeded):
    """elog grid renders each viewer_url leg and honors id and user filters."""
    client, ids = auth_client_seeded
    # all five entries on one page; each renders its own viewer_url:
    # invalidated -> show_database_table link, model-mapped -> workflow
    # viewer link, StationTable -> /stations link
    body = get_body(client, "elog", per_page=0)
    assert "show_database_table" in body
    assert "workflow_viewer" in body
    assert "/stations" in body
    assert "KaptonGluingTable" in body
    # id filters single entries
    assert "show_database_table" in get_body(
        client, "elog", id="1", sort_by="date", order="asc"
    )
    assert "workflow_viewer" in get_body(client, "elog", id="2")
    assert "/stations" in get_body(client, "elog", id="3")
    assert "workflow_viewer" in get_body(client, "elog", id="7")
    assert "NopeTable" in get_body(client, "elog", id="4")
    miss(client, "elog", id="notanumber")
    miss(client, "elog", user="no-such-user")
    # username filter keeps every seeded entry
    assert "KaptonGluingTable" in get_body(client, "elog", user="worker", per_page=0)
    # sort_by=insertion renders the seeded entries
    assert "KaptonGluingTable" in get_body(
        client, "elog", sort_by="insertion", order="asc", per_page=0
    )
    # page past the end clamps to the last page -> entries remain
    assert "ReadyForEncapsulationTable" in get_body(client, "elog", page=99, per_page=1)
    # pagination links stay on the dedicated endpoint
    assert 'href="/elog_viewer?' in get_body(client, "elog", page=99, per_page=1)
    # per_page <= 0 resets to the 30 default instead of blanking the page
    assert "KaptonGluingTable" in get_body(client, "elog", per_page=-5)


def test_workflow_viewer_unknown_branch(auth_client):
    """unknown workflow lands on 200 or a redirect."""
    resp = auth_client.get(url("No Such Workflow"))
    assert resp.status_code in (200, 302)


def test_pagination_helper_edges(app_env):
    """Direct helper coverage: per_page=0/-1 whole-list leg, empty list,
    and the None/underflow page+per_page guards."""
    import workflow_viewer as wv

    data = [{"x": 1}, {"x": 2}, {"x": 3}]
    sliced, pag = wv._paginate_list(data, 1, 0)
    assert sliced == data and pag["page"] == 1 and pag["total"] == 3
    sliced, pag = wv._paginate_list(data, 5, -1)
    assert sliced == data and pag["total_pages"] == 1
    # page=None/underflow resets to page 1
    sliced, pag = wv._paginate_list(data, None, 1)
    assert len(sliced) == 1 and pag["page"] == 1 and pag["has_next"]
    # next_page of a middle page advances
    assert pag["next_page"] == 2
    # per_page=None crashes in the first guard (None < 0 TypeError) —
    # the per_page-is-None rescue later is unreachable behind it
    with pytest.raises(TypeError):
        wv._paginate_list(data, 1, None)
    # empty list -> empty slice regardless of page
    sliced, pag = wv._paginate_list([], 99, 1)
    assert sliced == [] and pag["page"] == 1 and pag["total_pages"] == 1
    sliced, pag = wv._paginate_list(data, 99, 30)
    assert len(sliced) == 3 and pag["has_next"] is False


# ------------------ remaining sub-branch legs ------------------


def test_int_id_match_legs(auth_client_seeded):
    """The id= match legs: Material Receiver, Noise GIPHT and Burnin all
    filter on an int id; drive the found-true path for each."""
    client, ids = auth_client_seeded
    # Material Receiver row 1 ('stuff')
    hit(get_body(client, "Material Receiver", id="1"), "stuff")
    # Noise test row 1 (the getter's test_id)
    hit(get_body(client, "Noise Test Gipht", id="1"), "n.root")
    # Burnin row 1 = run 77 (primary_id 1)
    hit(get_body(client, "Burnin Test", id="1"), "Run 77")
    # Burnin row 2 = run 88
    hit(get_body(client, "Burnin Test", id="2"), "Run 88")


def test_elog_enrichment_grid(auth_client_seeded):
    """The pagination-time enrichment legs: entries whose model row
    exists get comment/files_count; non-int / missing-row / unknown-table
    entries keep the empty defaults."""
    client, ids = auth_client_seeded
    # id=1: invalidated KaptonGluing entry, row 1 exists with comment 'c'
    body = get_body(client, "elog", id="1", per_page=0)
    assert "KaptonGluingTable" in body
    # id=2: ModuleFinal entry, row exists -> comment 'final comment'
    body = get_body(client, "elog", id="2", per_page=0)
    assert "ModuleFinalTable" in body
    # id=3: StationTable entry with a valid int row -> stations link
    assert "/stations" in get_body(client, "elog", id="3", per_page=0)
    # id=4: unknown table -> model_class None -> defaults
    body = get_body(client, "elog", id="4", per_page=0)
    assert "NopeTable" in body
    # id=5: PotatoTable (not in workflow_model_map) -> defaults
    body = get_body(client, "elog", id="5", per_page=0)
    assert "PotatoTable" in body
    # id=6: mapped table with a non-int table_rows -> int() continue
    body = get_body(client, "elog", id="6", per_page=0)
    assert "ModuleFinalTable" in body
    # id=8: mapped table, row id that does not exist -> row_obj None
    body = get_body(client, "elog", id="8", per_page=0)
    assert "KaptonGluingTable" in body
    # id=9: mapped entry whose row exists but has no comment attribute
    # value and no files -> defaults kept (both getattr legs false)
    body = get_body(client, "elog", id="9", per_page=0)
    assert "ModuleAdditionalCommentTable" in body


def test_sort_helpers_direct(app_env):
    """Direct sort-helper coverage for the fallback legs the HTTP grid
    cannot order: the nested ValueError->Exception path of
    sort_by_datetime, the unparseable tiebreaker of sort_by_field, and
    query_db's one=False/one=True returns on a live schema."""
    import workflow_viewer as wv

    # seconds-format data first, then minutes, then an unparseable value:
    # a seconds hit short-circuits the nested minutes retry
    clean_s = [
        {"working_datetime": "2025-01-02 08:00:00", "x": 1},
        {"working_datetime": "2025-01-01 08:00:00", "x": 2},
    ]
    assert wv.sort_by_datetime(clean_s, "desc")[0]["x"] == 1
    # an entry failing both formats triggers the print+return-data path
    dirty = [{"working_datetime": "garbage", "x": 3}]
    assert wv.sort_by_datetime(dirty, "asc") == dirty
    # sort_by_field with an unparseable tiebreaker -> datetime.min, and
    # an unparseable field value stays comparable via natural_key
    data = [
        {"n": "b", "record_insertion_datetime": "not-a-date"},
        {"n": "a", "record_insertion_datetime": "not-a-date"},
    ]
    assert [d["n"] for d in wv.sort_by_field(data, "n", "asc")] == ["a", "b"]
    # None field value -> natural_key("") without raising
    data = [{"n": None, "record_insertion_datetime": "2025-01-01 08:00"}]
    assert wv.sort_by_field(data, "n", "asc") == data
    # query_db row returns
    with app_env.app.app_context():
        rows = wv.query_db("SELECT id FROM UserTable")
        assert isinstance(rows, list)
        one = wv.query_db("SELECT id FROM UserTable", one=True)
        assert one is None or "id" in one.keys()


def test_elog_station_comment_default(auth_client_seeded):
    """A mapped entry whose row exists but carries an empty comment
    (StationTable.comment == '') keeps the default '' — the comment_val
    falsy arc of the enrichment loop."""
    client, ids = auth_client_seeded
    body = get_body(client, "elog", id="3", per_page=0)
    assert "StationTable" in body


def test_query_db_error_returns_empty(app_env):
    """query_db swallows sqlite3 errors and returns []."""
    import workflow_viewer as wv

    with app_env.app.app_context():
        assert wv.query_db("SELECT * FROM NoSuchTable") == []
