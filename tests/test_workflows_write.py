"""Write-route tests: edit_entry, invalidate_entry (soft delete), toggle_used,
add_data routing. Models chosen so the FK graph fits an isolated test DB."""

import pytest

from tests import factories
from database_tables import ElogTable, MaterialReceivingCommonTable


def seed_row(env, comment="orig"):
    """A workflow_model_map row with valid+comment columns: Material Receiver."""
    p = factories.seed_parents(env)
    m = MaterialReceivingCommonTable(
        received_from="X",
        material_name="Y",
        comment=comment,
        user_id=p["user"].id,
        date_time_id=p["dt"].id,
        temp_humi_dew_id=p["thd"].id,
        station_id=p["station"].id,
    )
    env.db.session.add(m)
    env.db.session.commit()
    return m.id


# ------------------ edit_entry ------------------


def test_edit_entry_unknown_workflow(auth_client):
    """edit_entry redirects when the workflow name is unknown."""
    resp = auth_client.get("/edit_entry/Nope/1", follow_redirects=False)
    assert resp.status_code == 302


def test_edit_entry_missing_row(auth_client):
    """edit_entry redirects when the target row does not exist."""
    resp = auth_client.get("/edit_entry/Material Receiver/999", follow_redirects=False)
    assert resp.status_code == 302


def test_edit_entry_get_and_post(app_env, auth_client):
    """edit_entry GET renders 200; POST updates the comment and logs Elog."""
    eid = seed_row(app_env)

    resp = auth_client.get("/edit_entry/Material Receiver/" + str(eid))
    assert resp.status_code == 200

    resp = auth_client.post(
        f"/edit_entry/Material Receiver/{eid}",
        data={"comment": "edited"},
        follow_redirects=False,
    )
    assert resp.status_code == 302

    with app_env.app.app_context():
        row = app_env.db.session.get(MaterialReceivingCommonTable, eid)
        assert row.comment == "edited"
        elogs = (
            app_env.db.session.query(ElogTable)
            .filter_by(table_name="MaterialReceivingCommonTable", table_rows=str(eid))
            .all()
        )
        assert elogs


# ------------------ invalidate_entry ------------------


def test_invalidate_entry_soft_delete(app_env, auth_client):
    """invalidation is soft: row kept with valid=False plus an Elog row."""
    eid = seed_row(app_env)
    resp = auth_client.post(
        "/invalidate_entry/Material Receiver/" + str(eid), follow_redirects=False
    )
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(MaterialReceivingCommonTable, eid)
        # Soft delete contract: valid=False, elog row, row retained
        assert row is not None
        assert row.valid is False
        elogs = (
            app_env.db.session.query(ElogTable)
            .filter_by(
                table_name="MaterialReceivingCommonTable",
                table_rows=str(eid),
                action="Invalidated",
            )
            .all()
        )
        assert elogs


def test_invalidate_entry_unknown_workflow(auth_client):
    """invalidate_entry redirects when the workflow name is unknown."""
    resp = auth_client.post("/invalidate_entry/Nope/1", follow_redirects=False)
    assert resp.status_code == 302


def test_invalidate_entry_missing_row(auth_client):
    """invalidate_entry redirects when the entry does not exist."""
    resp = auth_client.post(
        "/invalidate_entry/Material Receiver/999", follow_redirects=False
    )
    assert resp.status_code == 302


def test_invalidate_entry_next_param(app_env, auth_client):
    """missing-row path ignores the next param and redirects to the viewer."""
    resp = auth_client.post(
        "/invalidate_entry/Material Receiver/999",
        data={"next": "/stations"},
        follow_redirects=False,
    )
    # Missing-row path ignores `next` (current behavior)
    assert "/workflow_viewer" in resp.headers["Location"]


# ------------------ toggle_used ------------------


def test_toggle_used_flips_used(app_env, auth_client):
    """toggle_used flips a sensor's used flag on each request."""
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        from database_tables import SensorTable

        s = SensorTable(
            sensor_id="S-TOG",
            used=False,
            valid=True,
            material_receiver_common_id=p["mrc"].id,
        )
        app_env.db.session.add(s)
        app_env.db.session.commit()
        sid = s.id

    resp = auth_client.get(f"/toggle_used/sensor/{sid}", follow_redirects=False)
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(SensorTable, sid)
        assert row.used is True

    auth_client.get(f"/toggle_used/sensor/{sid}", follow_redirects=False)
    with app_env.app.app_context():
        row = app_env.db.session.get(SensorTable, sid)
        assert row.used is False


def test_toggle_used_invalid_category(auth_client):
    """toggle_used redirects when the category is not a known model."""
    resp = auth_client.get("/toggle_used/nope/1", follow_redirects=False)
    assert resp.status_code == 302


def test_toggle_used_missing_row_current_behavior(app_env, auth_client):
    """Known gotcha (AGENTS.md 12): no None-check after query.get.
    Current behavior with TESTING: AttributeError propagates as 500."""
    with pytest.raises(AttributeError):
        auth_client.get("/toggle_used/sensor/99999")


# ------------------ add_data routing ------------------


def test_add_data_unknown_workflow_current_behavior(app_env, auth_client):
    """add_data has no else-branch: unknown workflow leaves `form` unbound
    (known UnboundLocalError gotcha). With TESTING=True it propagates."""
    with pytest.raises(UnboundLocalError):
        auth_client.get("/add_data?workflow_name=Nope")


def test_add_data_burnin_get(app_env, auth_client):
    """GET /add_data for Burnin Test renders 200."""
    resp = auth_client.get("/add_data?workflow_name=Burnin Test")
    assert resp.status_code == 200


# ------------------ workflow_viewer ------------------


def test_workflow_viewer_elog(app_env, auth_client):
    """GET /workflow_viewer for Elog renders 200."""
    resp = auth_client.get("/workflow_viewer?workflow_name=Elog")
    assert resp.status_code == 200
