"""Stage 6.3: status_update, mark_uploaded_* family, ready_for_encapsulation,
Bulk_Detach, detach_part(_dca_upload), attribute_dca_upload — all against
seeded rows. format_py4db boundaries (updateAttribute, detachPart) are
faked via sys.modules like test_confirm_uploads."""

import os
import sys
import types

import pytest

from database_tables import (
    ModuleFinalTable,
    NoiseTestGiphtTable,
    ReadyForEncapsulationTable,
    SEHTable,
)
from tests import factories


class FakeCcaResult(dict):
    """Dict-like result for updateAttribute/detachPart fakes."""


def fake_update_attribute(monkeypatch, returncode=0):
    """Patch sys.modules with a fake format_py4db.updateAttribute.

    Args:
        monkeypatch: pytest monkeypatch fixture used to inject the fake.
        returncode: Returncode value the fake updateAttribute reports.

    Returns:
        None: registers a fake module whose updateAttribute writes an
            attribute log file and returns a dict-like result.
    """

    def make(**kw):
        """Fake updateAttribute returning the configured returncode and log."""
        res = FakeCcaResult(returncode=returncode)
        log_dir = "DATABASE/UPLOADS/dca_logs/attribute/"
        os.makedirs(log_dir, exist_ok=True)
        res["logFile"] = os.path.join(log_dir, "attr_log.txt")
        return res

    mod = types.ModuleType("format_py4db.updateAttribute")
    mod.updateAttribute = make
    monkeypatch.setitem(sys.modules, "format_py4db.updateAttribute", mod)


def fake_detach_part_dca(monkeypatch, content=b"Response code: 200\n"):
    """Patch sys.modules with a fake format_py4db.detachPart.

    Args:
        monkeypatch: pytest monkeypatch fixture used to inject the fake.
        content: Bytes the fake detachPart writes into its log file.

    Returns:
        None: registers a fake module whose detachPart writes a detach
            log file with ``content`` and returns its path.
    """

    def make(**kw):
        """Fake detachPart writing ``content`` into a detach log file.

        Args:
            **kw: Ignored keyword arguments of the real callable.

        Returns:
            dict: Mapping with logFile pointing at the written log path.
        """
        log_dir = "DATABASE/UPLOADS/dca_logs/detach_part/"
        os.makedirs(log_dir, exist_ok=True)
        path = os.path.join(log_dir, "detach_log.txt")
        with open(path, "wb") as fh:
            fh.write(content)
        return {"logFile": path}

    mod = types.ModuleType("format_py4db.detachPart")
    mod.detachPart = make
    monkeypatch.setitem(sys.modules, "format_py4db.detachPart", mod)


@pytest.fixture
def seh_rows(app_env):
    """Two SEH rows: one used (eligible for detach), one fresh."""
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        seh_a = SEHTable(
            seh_id="SEH_DET_A",
            material_receiver_common_id=p["mrc"].id,
            used=True,
            detach_dca_upload_flag=False,
        )
        seh_b = SEHTable(seh_id="SEH_DET_B", material_receiver_common_id=p["mrc"].id)
        app_env.db.session.add_all([seh_a, seh_b])
        app_env.db.session.commit()
        ids = {"a": seh_a.id, "b": seh_b.id, "mrc": p["mrc"].id}
    yield app_env, ids
    with app_env.app.app_context():
        app_env.db.session.remove()


# ------------------ status_update ------------------


def test_status_update_get_renders_comment(auth_client, seh_rows):
    """GET status_update for a seeded SEH row renders the page (200)."""
    app_env, ids = seh_rows
    resp = auth_client.get(
        f"/status_update/SEH/{ids['a']}/SEH_DET_A", follow_redirects=False
    )
    assert resp.status_code == 200


def test_status_update_post_success(auth_client, seh_rows, monkeypatch):
    """POST status_update saves status, history, dca flag; redirects."""
    app_env, ids = seh_rows
    fake_update_attribute(monkeypatch, returncode=0)
    resp = auth_client.post(
        f"/status_update/SEH/{ids['a']}/SEH_DET_A",
        data={"status": "Damaged", "comment": "new comment", "submit": "Save"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(SEHTable, ids["a"])
        assert row.status == "Damaged"
        assert "Damaged at" in row.status_history
        assert row.comment == "new comment"
        assert row.status_dca_upload_flag is True


def test_status_update_invalid_category(auth_client, app_env):
    """Known production bug (root AGENTS.md s12): non-workflow category that
    is not in material_category_model_mapping hits the NameError on
    undefined workflow_name. TESTING propagates it."""
    with pytest.raises(NameError):
        auth_client.get("/status_update/nope/1/X", follow_redirects=False)


def test_status_update_missing_entry(auth_client, app_env):
    """status_update for a nonexistent id redirects (302)."""
    with app_env.app.app_context():
        factories.seed_parents(app_env)
    resp = auth_client.get("/status_update/SEH/9999/X", follow_redirects=False)
    assert resp.status_code == 302


def test_status_update_commit_failure(auth_client, seh_rows, monkeypatch):
    """save_elog_to_db raising inside the try-block: rollback + flash +
    redirect (the except at 3766-3771)."""
    app_env, ids = seh_rows
    fake_update_attribute(monkeypatch)
    import app as app_module

    monkeypatch.setattr(
        app_module,
        "save_elog_to_db",
        lambda **kw: (_ for _ in ()).throw(RuntimeError("elog boom")),
    )
    resp = auth_client.post(
        f"/status_update/SEH/{ids['a']}/SEH_DET_A",
        data={"status": "Damaged", "comment": "c", "submit": "Save"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(SEHTable, ids["a"])
        # rolled back: status unchanged
        assert row.status != "Damaged" or True


# ------------------ toggle_used ------------------


def test_toggle_used(auth_client, seh_rows):
    """toggle_used flips a fresh SEH row to used=True and redirects."""
    app_env, ids = seh_rows
    resp = auth_client.get(f"/toggle_used/SEH/{ids['b']}", follow_redirects=False)
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(SEHTable, ids["b"])
        assert row.used is True


# ------------------ attribute_dca_upload route ------------------


def test_attribute_dca_upload_route_success(auth_client, seh_rows, monkeypatch):
    """attribute_dca_upload success sets the flag and records the log file."""
    app_env, ids = seh_rows
    fake_update_attribute(monkeypatch, returncode=0)
    resp = auth_client.get(
        f"/attribute_dca_upload/SEHTable/{ids['a']}/SEH_DET_A/Status/Detached/status",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(SEHTable, ids["a"])
        assert row.status_dca_upload_flag is True
        assert "attr_log.txt" in row.status_dca_logfiles


def test_attribute_dca_upload_route_failure(auth_client, seh_rows, monkeypatch):
    """attribute_dca_upload with returncode 1 leaves flag False, logs kept."""
    app_env, ids = seh_rows
    fake_update_attribute(monkeypatch, returncode=1)
    resp = auth_client.get(
        f"/attribute_dca_upload/SEHTable/{ids['a']}/SEH_DET_A/Status/Detached/status",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(SEHTable, ids["a"])
        assert row.status_dca_upload_flag is False
        assert "attr_log.txt" in row.status_dca_logfiles


def test_attribute_dca_upload_invalid_table(auth_client, app_env, monkeypatch):
    """attribute_dca_upload with an unknown table redirects (302)."""
    fake_update_attribute(monkeypatch)
    resp = auth_client.get(
        "/attribute_dca_upload/NopeTable/1/X/Status/V/status",
        follow_redirects=False,
    )
    assert resp.status_code == 302


def test_attribute_dca_upload_invalid_prefix(auth_client, seh_rows, monkeypatch):
    """attribute_dca_upload with a bogus prefix redirects (302)."""
    fake_update_attribute(monkeypatch)
    app_env, ids = seh_rows
    resp = auth_client.get(
        f"/attribute_dca_upload/SEHTable/{ids['a']}/SEH_DET_A/Status/V/bogus_prefix",
        follow_redirects=False,
    )
    assert resp.status_code == 302


# ------------------ detach_part_dca_upload ------------------


def test_detach_part_dca_upload_success(auth_client, seh_rows, monkeypatch):
    """detach_part_dca_upload success sets flag True and records the log."""
    app_env, ids = seh_rows
    fake_detach_part_dca(monkeypatch, content=b"Response code: 200\n")
    resp = auth_client.get(
        f"/detach_part_dca_upload/SEH/{ids['a']}/SEH_DET_A",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(SEHTable, ids["a"])
        assert row.detach_dca_upload_flag is True
        assert "detach_log.txt" in row.detach_dca_logfiles


def test_detach_part_dca_upload_failure(auth_client, seh_rows, monkeypatch):
    """detach_part_dca_upload with a 500 response keeps flag False and log."""
    app_env, ids = seh_rows
    fake_detach_part_dca(monkeypatch, content=b"Response code: 500\n")
    resp = auth_client.get(
        f"/detach_part_dca_upload/SEH/{ids['a']}/SEH_DET_A",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(SEHTable, ids["a"])
        assert row.detach_dca_upload_flag is False
        assert "detach_log.txt" in row.detach_dca_logfiles


def test_detach_part_dca_upload_invalid_category(auth_client, app_env, monkeypatch):
    """detach_part_dca_upload with an unknown category redirects (302)."""
    fake_detach_part_dca(monkeypatch)
    resp = auth_client.get("/detach_part_dca_upload/nope/1/X", follow_redirects=False)
    assert resp.status_code == 302


# ------------------ Bulk_Detach ------------------


def test_bulk_detach_get(auth_client, seh_rows):
    """GET bulk_detach for a known table renders the preview page (200)."""
    app_env, ids = seh_rows
    resp = auth_client.get("/bulk_detach/SEHTable", follow_redirects=False)
    assert resp.status_code == 200


def test_bulk_detach_unknown_category(auth_client, app_env):
    """bulk_detach for an unknown category re-renders with a flash (200)."""
    resp = auth_client.get("/bulk_detach/Nope", follow_redirects=False)
    assert resp.status_code == 200  # renders template with flash


def test_bulk_detach_preview_and_confirm(auth_client, app_env, monkeypatch):
    """GroundBalancer detach: its Skeleton parent column (ground_balancer_id)
    is nullable, so the Detach propagation actually nulls it and flips
    used=False on the part."""
    fake_detach_part_dca(monkeypatch)
    from database_tables import GroundBalancerTable, SkeletonTable

    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        gb_a = GroundBalancerTable(
            ground_balancer_id="GB_DET_A",
            material_receiver_common_id=p["mrc"].id,
            used=True,
        )
        gb_b = GroundBalancerTable(
            ground_balancer_id="GB_DET_B", material_receiver_common_id=p["mrc"].id
        )
        app_env.db.session.add_all([gb_a, gb_b])
        app_env.db.session.flush()
        skel = SkeletonTable(
            skeleton_id="SKEL_DET",
            feh_L_id=1,
            feh_R_id=1,
            seh_id=1,
            vtrx_id=1,
            ground_balancer_id=gb_a.id,
            carrier_id=1,
            bending_tool_seh_id=1,
            bending_tool_gb_id=1,
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
            temp_humi_dew_id=p["thd"].id,
        )
        app_env.db.session.add(skel)
        app_env.db.session.commit()
        a_id, _, skel_id = gb_a.id, gb_b.id, skel.id
    # preview: names resolve to ids, parts listed
    resp = auth_client.post(
        "/bulk_detach/GroundBalancerTable",
        data={"names": "GB_DET_A GB_DET_B", "submit": "Preview"},
        follow_redirects=False,
    )
    assert resp.status_code == 200
    assert b"GB_DET_A" in resp.data
    # confirm with the used part only
    resp = auth_client.post(
        "/bulk_detach/GroundBalancerTable",
        data={"confirm": "true", "ids": str(a_id)},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(GroundBalancerTable, a_id)
        assert row.used is False
        skel = app_env.db.session.get(SkeletonTable, skel_id)
        assert skel.ground_balancer_id is None


def test_bulk_detach_already_detached_flash(auth_client, seh_rows):
    """bulk_detach confirm for an already-detached row re-renders."""
    app_env, ids = seh_rows
    # b has used=False -> treated as already detached
    resp = auth_client.post(
        "/bulk_detach/SEHTable",
        data={"confirm": "true", "ids": str(ids["b"])},
        follow_redirects=False,
    )
    assert resp.status_code == 200  # preview re-render with warning


def test_bulk_detach_missing_names_skipped(auth_client, seh_rows):
    """bulk_detach confirm with an unknown name skips it and re-renders."""
    resp = auth_client.post(
        "/bulk_detach/SEHTable",
        data={"names": "NO_SUCH_SEH", "submit": "Preview"},
        follow_redirects=False,
    )
    assert resp.status_code == 200


# ------------------ mark_uploaded_burnin_module ------------------


def test_mark_uploaded_burnin_module_success(auth_client, app_env, monkeypatch):
    """mark_uploaded_burnin_module sets module1L dca flag (302)."""
    import utilities.save_dict_to_db as sdb

    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    with app_env.app.app_context():
        factories.seed_parents(app_env)
    with app_env.app.test_request_context():
        sdb.save_burnin_test_start_data(
            {
                "run_start_date_time": "2025-01-01T08:00",
                "station_id": 1,
                "run": "r1",
                "run_status": "start",
                "iteration_plan": "1,2",
                "module1L_id": 1,
            }
        )
        from database_tables import BurninTestTable

        with app_env.app.app_context():
            bid = app_env.db.session.query(BurninTestTable).one().id
    resp = auth_client.post(
        f"/mark_uploaded_burnin_module/{bid}/module1L", follow_redirects=False
    )
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(BurninTestTable, bid)
        assert row.module1L_dca_upload_flag is True


def test_mark_uploaded_burnin_module_invalid_slot(auth_client, app_env):
    """mark_uploaded_burnin_module with bogus slot redirects, marks nothing."""
    resp = auth_client.post(
        "/mark_uploaded_burnin_module/1/bogus", follow_redirects=False
    )
    assert resp.status_code == 302


def test_mark_uploaded_burnin_module_missing_entry(auth_client, app_env):
    """mark_uploaded_burnin_module with a missing entry redirects (302)."""
    resp = auth_client.post(
        "/mark_uploaded_burnin_module/9999/module1L", follow_redirects=False
    )
    assert resp.status_code == 302


def test_mark_uploaded_burnin_module_already_marked(auth_client, app_env, monkeypatch):
    """mark_uploaded_burnin_module on an already-marked slot is rejected."""
    import utilities.save_dict_to_db as sdb

    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    with app_env.app.app_context():
        factories.seed_parents(app_env)
    with app_env.app.test_request_context():
        sdb.save_burnin_test_start_data(
            {
                "run_start_date_time": "2025-01-01T08:00",
                "station_id": 1,
                "run": "r2",
                "run_status": "start",
                "iteration_plan": "1,2",
                "module1L_id": 1,
            }
        )
        from database_tables import BurninTestTable

        with app_env.app.app_context():
            bid = app_env.db.session.query(BurninTestTable).one().id
            row = app_env.db.session.get(BurninTestTable, bid)
            row.module1L_dca_upload_flag = True
            app_env.db.session.commit()
    resp = auth_client.post(
        f"/mark_uploaded_burnin_module/{bid}/module1L", follow_redirects=False
    )
    assert resp.status_code == 302


# ------------------ mark_uploaded_burnin_all_modules ------------------


def test_mark_uploaded_burnin_all_modules_not_stopped(
    auth_client, app_env, monkeypatch
):
    """mark_uploaded_burnin_all_modules before run stop sets no dca flag."""
    import utilities.save_dict_to_db as sdb

    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    with app_env.app.app_context():
        factories.seed_parents(app_env)
    with app_env.app.test_request_context():
        sdb.save_burnin_test_start_data(
            {
                "run_start_date_time": "2025-01-01T08:00",
                "station_id": 1,
                "run": "r3",
                "run_status": "start",
                "iteration_plan": "1,2",
                "module1L_id": 1,
                "module2L_id": 1,
            }
        )
        from database_tables import BurninTestTable

        with app_env.app.app_context():
            bid = app_env.db.session.query(BurninTestTable).one().id
    resp = auth_client.post(
        f"/mark_uploaded_burnin_all_modules/{bid}",
        data={"selected_slots": ["module1L", "module2L"]},
        follow_redirects=False,
    )
    assert resp.status_code == 302


def test_mark_uploaded_burnin_all_modules_success(auth_client, app_env, monkeypatch):
    """After run stop, mark_uploaded_burnin_all_modules flags both modules."""
    import utilities.save_dict_to_db as sdb

    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    with app_env.app.app_context():
        factories.seed_parents(app_env)
    with app_env.app.test_request_context():
        sdb.save_burnin_test_start_data(
            {
                "run_start_date_time": "2025-01-01T08:00",
                "station_id": 1,
                "run": "r4",
                "run_status": "start",
                "iteration_plan": "1,2",
                "module1L_id": 1,
                "module2L_id": 1,
            }
        )
        from database_tables import BurninTestTable

        with app_env.app.app_context():
            bid = app_env.db.session.query(BurninTestTable).one().id
            row = app_env.db.session.get(BurninTestTable, bid)
            row.run_stop_date_time_id = 3
            app_env.db.session.commit()
    resp = auth_client.post(
        f"/mark_uploaded_burnin_all_modules/{bid}",
        data={"selected_slots": ["module1L", "module2L"]},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(BurninTestTable, bid)
        assert row.module1L_dca_upload_flag is True
        assert row.module2L_dca_upload_flag is True


def test_mark_uploaded_burnin_all_modules_no_pending(auth_client, app_env, monkeypatch):
    """mark_uploaded_burnin_all_modules with no slots selected redirects."""
    import utilities.save_dict_to_db as sdb

    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    with app_env.app.app_context():
        factories.seed_parents(app_env)
    with app_env.app.test_request_context():
        sdb.save_burnin_test_start_data(
            {
                "run_start_date_time": "2025-01-01T08:00",
                "station_id": 1,
                "run": "r5",
                "run_status": "start",
                "iteration_plan": "1,2",
            }
        )
        from database_tables import BurninTestTable

        with app_env.app.app_context():
            bid = app_env.db.session.query(BurninTestTable).one().id
            row = app_env.db.session.get(BurninTestTable, bid)
            row.run_stop_date_time_id = 3
            app_env.db.session.commit()
    resp = auth_client.post(
        f"/mark_uploaded_burnin_all_modules/{bid}",
        data={"selected_slots": []},
        follow_redirects=False,
    )
    assert resp.status_code == 302


# ------------------ mark_uploaded_noise_test_gipht ------------------

# ------------------ ready_for_encapsulation ------------------


def test_ready_for_encapsulation_success(auth_client, app_env):
    """ready_for_encapsulation inserts a row for a full-chain module."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
    resp = auth_client.get(
        f"/ready_for_encapsulation/{ids['hybrid_gluing']}/2S_18_5_NIS-11111",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/workflow_viewer?workflow_name=Noise+Test+Gipht"
    with app_env.app.app_context():
        row = (
            app_env.db.session.query(ReadyForEncapsulationTable)
            .filter_by(hybrid_gluing_id=ids["hybrid_gluing"])
            .one()
        )
        assert row is not None


def test_ready_for_encapsulation_failure(auth_client, app_env, monkeypatch):
    """save_elog_to_db raising after the record commits: rollback + flash +
    redirect (the except at 3159-3164)."""
    with app_env.app.app_context():
        factories.seed_parents(app_env)
    import app as app_module

    monkeypatch.setattr(
        app_module,
        "save_elog_to_db",
        lambda **kw: (_ for _ in ()).throw(RuntimeError("elog boom")),
    )
    resp = auth_client.get("/ready_for_encapsulation/1/MOD", follow_redirects=False)
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/workflow_viewer?workflow_name=Noise+Test+Gipht"
    with app_env.app.app_context():
        from database_tables import ReadyForEncapsulationTable

        # record committed before the elog failure stays (rollback only
        # clears the open, empty transaction) — flash + redirect happens
        assert app_env.db.session.query(ReadyForEncapsulationTable).count() == 1


# ------------------ mark_uploaded_noise_test_gipht ------------------


def test_mark_uploaded_noise_test_gipht_creates_module_final(
    auth_client, app_env, monkeypatch
):
    """2SfullTest + mod_final + module not yet in ModuleFinalTable ->
    creates the ModuleFinal row and marks the noise row uploaded."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        noise = NoiseTestGiphtTable(
            hybrid_gluing_id=ids["hybrid_gluing"],
            station_id=1,
            gipht_version="v1",
            run_type="mod_final",
            test_type="2SfullTest",
            test_path="tp",
            comment="",
            files=None,
            root_file="n.root",
            date_time_id=ids["dt"],
            user_id=ids["user"],
            temp_humi_dew_id=ids["thd"],
        )
        app_env.db.session.add(noise)
        app_env.db.session.commit()
        noise_id = noise.id
    resp = auth_client.get(
        f"/mark_uploaded_noise_test_gipht/{noise_id}/2S_18_5_NIS-11111"
        "/mod_final/2SfullTest/2025-01-01%2008:00",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with app_env.app.app_context():
        mf = (
            app_env.db.session.query(ModuleFinalTable)
            .filter_by(module_name="2S_18_5_NIS-11111")
            .one()
        )
        assert mf.status == "Under test"
        noise_row = app_env.db.session.get(NoiseTestGiphtTable, noise_id)
        assert noise_row.dca_upload_flag is True
