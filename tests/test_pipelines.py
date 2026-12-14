"""Stage 6.4: burnin_test_stop route, module_enotes, cp_summary,
inventory, and the three pipelines against seeded rows. Pipeline rows are
inserted with direct ORM/sqlite seeding (factories + raw inserts)."""

import io
import re
import sqlite3

import pytest

from database_tables import BurninTestTable
from tests import factories


@pytest.fixture
def world(app_env):
    """Full chain + burnin start row, committed."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        app_env.db.session.commit()
    yield app_env, ids
    with app_env.app.app_context():
        app_env.db.session.remove()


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


def file_field(name="bb.root", content=b"root"):
    """Build a three-tuple upload field for a single binary ROOT file.

    Args:
        name: Filename to attach.
        content: Raw file bytes.

    Returns:
        (BytesIO, name, "application/octet-stream") test double.
    """
    return (io.BytesIO(content), name, "application/octet-stream")


# ------------------ burnin_test_stop ------------------


def make_started_burnin(app_env, run="42"):
    """Save a burnin run-start row and return its BurninTestTable id.

    Args:
        app_env: App harness providing app, db, and request contexts.
        run: Run number stored on the burned-in row.

    Returns:
        The id of the single BurninTestTable row this helper created.
    """
    import utilities.save_dict_to_db as sdb

    with app_env.app.test_request_context():
        sdb.save_burnin_test_start_data(
            {
                "run_start_date_time": "2025-01-01T08:00",
                "station_id": 1,
                "run": run,
                "run_status": "start",
                "iteration_plan": "1,2",
                "files": "bi.png",
                "comment": "start note",
            }
        )
        with app_env.app.app_context():
            return app_env.db.session.query(BurninTestTable).one().id


def test_burnin_test_stop_get_wtforms_int_choice_fixed(
    app_env, auth_client, monkeypatch
):
    """Regression check for the bare-int ``run`` choices crash (root
    AGENTS.md §12): rendering ``/burnin_test_stop/<id>/42`` now returns
    200 instead of crashing WTForms SelectField validation.
    """
    import utilities.save_dict_to_db as sdb

    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    with app_env.app.app_context():
        factories.seed_parents(app_env)
    bid = make_started_burnin(app_env)
    resp = auth_client.get(f"/burnin_test_stop/{bid}/42", follow_redirects=False)
    assert resp.status_code == 200


def test_burnin_test_stop_post_wtforms_int_choice_fixed(
    app_env, auth_client, monkeypatch
):
    """POST to ``/burnin_test_stop/<id>/42`` now validates and saves
    instead of crashing WTForms SelectField on bare-int choices."""
    import utilities.save_dict_to_db as sdb

    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    with app_env.app.app_context():
        factories.seed_parents(app_env)
    bid = make_started_burnin(app_env)
    resp = auth_client.post(
        f"/burnin_test_stop/{bid}/42",
        data={
            "run": "42",
            "run_stop_date_time": "2025-01-02T08:00",
            "cycle_count": 3,
            "burnin_box_root_file": file_field("bb.root"),
            "comment": "done",
            "submit": "Save",
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(BurninTestTable, bid)
        assert row.run_status == "Stopped"
        assert row.cycle_count == 3
        assert row.comment == "done"


def test_burnin_test_stop_run_mismatch(app_env, auth_client, monkeypatch):
    """burnin_test_stop with a URL run differing from the stored row re-checks
    the run exists and then raises ValueError (run not found for this id)."""
    import utilities.save_dict_to_db as sdb

    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    with app_env.app.app_context():
        factories.seed_parents(app_env)
    bid = make_started_burnin(app_env, run="99")
    with pytest.raises(ValueError):
        auth_client.get(f"/burnin_test_stop/{bid}/7", follow_redirects=False)


# ------------------ module_enotes ------------------


def test_module_enotes_selected(world, auth_client):
    """module_enotes with a selected module_id renders 200 and shows the
    module id in the page."""
    app_env, ids = world
    resp = auth_client.get(
        "/module_enotes?module_id=2S_18_5_NIS-11111", follow_redirects=False
    )
    assert resp.status_code == 200
    assert b"2S_18_5_NIS-11111" in resp.data


def test_module_enotes_no_selection(world, auth_client):
    """module_enotes without a module_id renders the default selection page
    with HTTP 200."""
    app_env, ids = world
    resp = auth_client.get("/module_enotes", follow_redirects=False)
    assert resp.status_code == 200


# ------------------ cp_summary ------------------


def test_cp_summary(world, auth_client):
    """cp_summary on the seeded full chain renders 200 and shows the module
    id."""
    app_env, ids = world
    resp = auth_client.get("/cp_summary", follow_redirects=False)
    assert resp.status_code == 200
    assert b"2S_18_5_NIS-11111" in resp.data


def test_cp_summary_with_cp_length_vtrx(app_env, auth_client):
    """HybridGluing module 2S_18_6 with a vtrx named vtrx_18_5 yields the
    CP-length parse branch (derive type from the vtrx name's second part,
    first two chars of 'vtrx_18_5' -> '18')."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        from database_tables import VTRxTable

        vtrx2 = VTRxTable(vtrx_id="vtrx_18_5", material_receiver_common_id=ids["mrc"])
        app_env.db.session.add(vtrx2)
        app_env.db.session.commit()
        # add a second skeleton attached to the same sensor gluing module
        import sqlite3

        conn = sqlite3.connect("DATABASE/DB/nisers.db")
        conn.execute(
            "INSERT INTO SkeletonTable (skeleton_id, feh_L_id, feh_R_id,"
            " seh_id, vtrx_id, ground_balancer_id, carrier_id,"
            " bending_tool_seh_id, bending_tool_gb_id, user_id, date_time_id,"
            " temp_humi_dew_id, valid, used)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,0)",
            (
                "SKEL_CP",
                1,
                1,
                1,
                vtrx2.id,
                1,
                1,
                1,
                1,
                ids["user"],
                ids["dt"],
                ids["thd"],
            ),
        )
        conn.execute(
            "INSERT INTO HybridGluingTable (module_id, sensor_gluing_id,"
            " skeleton_id, glue_part_A_id, glue_part_B_id, glue_prepared_at,"
            " station_id, jig_id, user_id, date_time_id, temp_humi_dew_id,"
            " valid, dca_upload_flag, used)"
            " VALUES ('2S_18_6_NIS-33333', ?,"
            " (SELECT id FROM SkeletonTable WHERE skeleton_id='SKEL_CP'),"
            " 1, 1, '2025-01-02 08:00:00', ?, ?, ?, ?, ?, 1, 0, 0)",
            (
                ids["sensor_gluing"],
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


# ------------------ inventory ------------------


def test_inventory_seeded(world, auth_client):
    """inventory with the seeded full chain renders 200."""
    app_env, ids = world
    resp = auth_client.get("/inventory", follow_redirects=False)
    assert resp.status_code == 200


def test_inventory_empty(app_env, auth_client):
    """inventory on an empty database still renders HTTP 200."""
    resp = auth_client.get("/inventory", follow_redirects=False)
    assert resp.status_code == 200


# ------------------ pipelines ------------------


def seed_sensor_chain(app_env, ids):
    """Kapton gluing, HV tail bonding + encapsulation, HV isolation, IV
    rows for the seeded sensor, via raw sqlite."""
    rows = [
        # (sql, args)
        (
            """INSERT INTO KaptonGluingTable (glue_prepared_at, cooling_point,
            files, comment, valid, dca_upload_flag, date_time_id, user_id,
            temp_humi_dew_id, sensor_id, glue_part_A_id, glue_part_B_id,
            kapton_long_strips_id, kapton_short_strips_id, jig_id, station_id)
            VALUES ('2025-01-01 08:00:00', 5, 'k.png', '', 1, 0, ?, ?, ?, ?,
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
            """INSERT INTO HVTable (hv_csv, files, comment, valid,
            date_time_id, user_id, station_id, sensor_id, temp_humi_dew_id)
            VALUES ('hv.csv', NULL, '', 1, ?, ?, 1, ?, ?)""",
            (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
        ),
        (
            """INSERT INTO IVTable (iv_csv, files, comment, valid, dca_upload_flag,
            date_time_id, user_id, station_id, sensor_id, temp_humi_dew_id)
            VALUES ('iv.csv', NULL, '', 1, 0, ?, ?, 1, ?, ?)""",
            (ids["dt"], ids["user"], ids["sensor_top"], ids["thd"]),
        ),
    ]
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    for sql, args in rows:
        conn.execute(sql, args)
    conn.commit()
    conn.close()


def test_sensor_pipeline_seeded(world, auth_client):
    """sensor_pipeline with the seeded sensor chain renders 200 and shows
    the S-TOP sensor."""
    app_env, ids = world
    seed_sensor_chain(app_env, ids)
    resp = auth_client.get("/sensor_pipeline", follow_redirects=False)
    assert resp.status_code == 200
    assert b"S-TOP" in resp.data


def test_sensor_pipeline_damaged(world, auth_client):
    """sensor_pipeline renders 200 when the S-TOP sensor row is flipped to
    the Damaged status."""
    app_env, ids = world
    seed_sensor_chain(app_env, ids)
    with app_env.app.app_context():
        from database_tables import SensorTable

        row = app_env.db.session.get(SensorTable, ids["sensor_top"])
        row.status = "Damaged"
        app_env.db.session.commit()
    resp = auth_client.get("/sensor_pipeline", follow_redirects=False)
    assert resp.status_code == 200


def test_skeleton_pipeline_seeded(world, auth_client):
    """skeleton_pipeline with a raw-inserted SkeletonTest row for
    SKEL_FREE_1 renders 200 and shows the skeleton id."""
    app_env, ids = world
    # SkeletonTest row for SKEL_FREE_1
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        """INSERT INTO SkeletonTestTable (gipht_version, lv_yml_file,
        arduino_yml_file, root_file, files, comment, valid, user_id,
        date_time_id, temp_humi_dew_id, skeleton_id, station_id)
        VALUES ('v1', 'l.yml', 'a.yml', 'r.root', NULL, 'Noisy hybrid 0',
        1, ?, ?, ?, ?, 1)""",
        (ids["user"], ids["dt"], ids["thd"], ids["skeleton"]),
    )
    conn.commit()
    conn.close()
    resp = auth_client.get("/skeleton_pipeline", follow_redirects=False)
    assert resp.status_code == 200
    assert b"SKEL_FREE_1" in resp.data
    assert b"<div>Noisy hybrid 0</div>" in resp.data


def test_skeleton_pipeline_filters_mark_rows_and_stats(world, auth_client):
    """skeleton_pipeline exposes filter controls and data for live stats.

    The module filter targets skeletons without Hybrid Gluing; Working and
    Disassembled split rows on the red-row is_flagged criterion.
    """
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        "UPDATE SkeletonTable SET used = 1 WHERE skeleton_id = ?",
        ("SKEL_FREE_1",),
    )
    conn.execute(
        "UPDATE SkeletonTable SET status = 'Disassemble', "
        "comment = 'Broken FEH tab' WHERE skeleton_id = 'SKEL_FREE_2'"
    )
    conn.commit()
    conn.close()

    resp = auth_client.get("/skeleton_pipeline", follow_redirects=False)
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert 'id="show-skeleton-not-in-module">' in body
    assert 'id="show-working-skeleton" checked>' in body
    assert 'id="show-disassembled-skeleton" checked>' in body

    assert "data-stat-total-value>2</span>" in body
    assert 'data-step="Skeleton Preparation">2<' in body
    assert 'data-step="Skeleton Test">0<' in body
    assert 'data-step="Hybrid Gluing">1<' in body
    assert "data-stat-module>1</th>" in body

    row_html = re.findall(r"<tr\b.*?</tr>", body, re.S)
    working = next(row for row in row_html if "SKEL_FREE_1" in row)
    assert 'data-disassembled="false"' in working
    assert 'data-in-module="true"' in working
    present = 'data-present-steps="Skeleton Preparation|Hybrid Gluing|"'
    assert present in working

    disassembled = next(row for row in row_html if "SKEL_FREE_2" in row)
    assert 'class="damaged-row"' in disassembled
    assert 'data-disassembled="true"' in disassembled
    assert 'data-in-module="false"' in disassembled
    assert 'data-present-steps="Skeleton Preparation|"' in disassembled

    assert "<th>Comment</th>" in body
    assert "Broken FEH tab" not in body


def test_module_pipeline_full_chain(world, auth_client):
    """Complete module: wire bonding, module encapsulation, glue height
    test, module final, burnin, needle metrology, plus sensor-side rows."""
    app_env, ids = world
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    hg = ids["hybrid_gluing"]
    for sql, args in [
        (
            """INSERT INTO NeedleMetrologyTable (date_time_id, user_id,
            temp_humi_dew_id, sensor_gluing_id, jig_id, station_id, delta_x,
            delta_y, rotation, top_csv_file, bottom_csv_file, comment, valid,
            dca_upload_flag) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,0)""",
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
                "",
                1,
            ),
        ),
        (
            """INSERT INTO WireBondingTable (hybrid_gluing_id, station_id,
            comment, files, valid, top_jig_id, bottom_jig_id,
            bond_wire_id, wire_bonder_wedge_tool_id, user_id, date_time_id,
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
            """INSERT INTO ModuleEncapsulationTable (temp_humi_dew_id,
            date_time_id, user_id, hybrid_gluing_id, glue_part_A_id,
            glue_part_B_id, glue_prepared_at, encapsulation_side, jig_id,
            station_id, files, comment, valid)
            VALUES (?,?,?,?,?,?, '2025-01-03 08:00:00', 'Top', 1, 1, NULL, '',
            1)""",
            (ids["thd"], ids["dt"], ids["user"], hg, 1, 1),
        ),
    ]:
        conn.execute(sql, args)
    conn.commit()
    me_id = conn.execute("SELECT max(id) FROM ModuleEncapsulationTable").fetchone()[0]
    conn.execute(
        """INSERT INTO ModuleEncapsulationGlueHeightTestTable
        (module_encapsulation_id, test_side, test_passed, height_test,
        jig_id, files, comment, valid, dca_upload_flag, user_id, date_time_id,
        temp_humi_dew_id)
        VALUES (?, 'Top', 1, '0.1', 1, NULL, '', 1, 0, ?, ?, ?)""",
        (me_id, ids["user"], ids["dt"], ids["thd"]),
    )
    conn.execute(
        """INSERT INTO ModuleFinalTable (module_name, production_date,
        status, files, comment, valid, dca_upload_flag,
        status_dca_upload_flag, user_id, date_time_id, sensor_gluing_id)
        VALUES ('2S_18_5_NIS-11111', '2025-01-05',
        'Assembled', NULL, '', 1, 0, 0, ?, ?, ?)""",
        (ids["user"], ids["dt"], ids["sensor_gluing"]),
    )
    conn.execute(
        """INSERT INTO BurninTestTable (run_start_date_time_id,
        run_start_user_id, station_id, run, run_status, iteration_plan,
        files, comment, valid, module1L_dca_upload_flag,
        module2L_dca_upload_flag, module3L_dca_upload_flag,
        module4L_dca_upload_flag, module5L_dca_upload_flag,
        module1R_dca_upload_flag, module2R_dca_upload_flag,
        module3R_dca_upload_flag, module4R_dca_upload_flag,
        module5R_dca_upload_flag)
        VALUES (?, ?, 1, 'r-pipe', 'start', '1,2', NULL, '', 1,
        0,0,0,0,0,0,0,0,0,0)""",
        (ids["dt"], ids["user"]),
    )
    conn.execute(
        """INSERT INTO ReadyForEncapsulationTable (valid, comment,
        hybrid_gluing_id, user_id, date_time_id) VALUES (1, '', ?, ?, ?)""",
        (hg, ids["user"], ids["dt"]),
    )
    conn.commit()
    conn.close()
    seed_sensor_chain(app_env, ids)
    # QuickTest/FullTest noise rows
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    for run_type, filesafe in [("mod_quick", "q"), ("mod_final", "f")]:
        conn.execute(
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
                run_type,
                "physics2s",
                "tp",
                "",
                None,
                f"{filesafe}.root",
                "a.yml",
                "hv.yml",
                "lv.yml",
                "iv.yml",
            ),
        )
    conn.commit()
    conn.close()
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200
    assert b"2S_18_5_NIS-11111" in resp.data


def test_module_pipeline_empty(app_env, auth_client):
    """module_pipeline on an empty database still renders HTTP 200."""
    resp = auth_client.get("/module_pipeline", follow_redirects=False)
    assert resp.status_code == 200
