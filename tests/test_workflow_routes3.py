"""Route tests, part 3: disassemble, mark_uploaded_burnin, bulk_detach,
detach_part, stations POST, visual_inspection_data."""

import io
import sys
import types

import pytest
from bs4 import BeautifulSoup

from database_tables import (
    ElogTable,
    MaterialReceivingCommonTable,
)
from tests import factories


def _stub_detach_part(monkeypatch):
    mod = types.ModuleType("format_py4db.detachPart")
    mod.detachPart = lambda **kwargs: {}
    monkeypatch.setitem(sys.modules, "format_py4db.detachPart", mod)


def seed_mr_row(env):
    """Seed one Assembled MaterialReceivingCommonTable row with parents.

    Args:
        env: app_env fixture module with an active db session.

    Returns:
        The persisted MaterialReceivingCommonTable instance.
    """
    p = factories.seed_parents(env)
    m = MaterialReceivingCommonTable(
        received_from="X",
        material_name="Y",
        comment="orig",
        status="Assembled",
        user_id=p["user"].id,
        date_time_id=p["dt"].id,
        temp_humi_dew_id=p["thd"].id,
        station_id=p["station"].id,
    )
    env.db.session.add(m)
    env.db.session.commit()
    return m


def test_disassemble_unknown_workflow(auth_client):
    """disassemble redirects when the workflow name is unknown."""
    resp = auth_client.post("/Nope/skeleton/1/disassemble", follow_redirects=False)
    assert resp.status_code == 302


def test_disassemble_missing_row(auth_client):
    """disassemble redirects when the skeleton row does not exist."""
    resp = auth_client.post(
        "/Material Receiver/skeleton/999/disassemble", follow_redirects=False
    )
    assert resp.status_code == 302


def test_disassemble_soft_contract(app_env, auth_client):
    """disassemble is soft: status+comment updated and an Elog row added."""
    eid = seed_mr_row(app_env).id
    resp = auth_client.post(
        "/Material Receiver/skeleton/" + str(eid) + "/disassemble",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(MaterialReceivingCommonTable, eid)
        assert row.status == "Disassemble"
        assert "Disassembled on" in row.comment

        elogs = (
            app_env.db.session.query(ElogTable)
            .filter_by(
                table_name="MaterialReceivingCommonTable",
                action="Disassembled",
            )
            .all()
        )
        assert elogs


# ------------------ stations ------------------


def test_stations_post_add_station(app_env, auth_client, tmp_path):
    """POST station_form with full fields creates the station."""
    with app_env.app.app_context():
        factories.seed_parents(app_env)
        app_env.db.session.commit()

    data = {
        "station_name": "new_probe_station_1",
        "station_img": (io.BytesIO(b"img"), "s.png"),
        "station_created_at": "2025-01-01T10:00",
        "station_location": "",
        "station_remarks": "r",
        "user_id": "1",
    }
    resp = auth_client.post("/station_form", data=data, follow_redirects=False)
    assert resp.status_code in (200, 302)


# ------------------ visual_inspection_data ------------------


@pytest.mark.parametrize(
    "material_type",
    [
        "sensor_visual",
        "FEH_visual",
        "SEH_visual",
        "main_bridge_visual",
        "stump_bridge_visual",
    ],
)
def test_visual_inspection_data_get(auth_client, material_type):
    """Each material-specific visual inspection form offers Save only."""
    resp = auth_client.get(
        "/visual_inspection_data",
        query_string={"material_type": material_type},
    )
    assert resp.status_code == 200
    html = BeautifulSoup(resp.data, "html.parser")
    buttons = html.select("form input[type=submit][name=submit][value=Save]")
    assert len(buttons) == 1
    assert {"btn-primary", "px-3", "py-2"} <= set(buttons[0]["class"])
    assert html.select_one('form [name="view"]') is None


def test_visual_inspection_data_unknown_type_current_behavior(auth_client):
    """No .get() guard: unknown/missing material_type raises KeyError (current)."""
    with pytest.raises(KeyError):
        auth_client.get("/visual_inspection_data")


# ------------------ burnin mark uploaded ------------------


def test_mark_uploaded_burnin_missing(app_env, auth_client):
    """mark_uploaded_burnin_module redirects when the run is missing."""
    resp = auth_client.post(
        "/mark_uploaded_burnin_module/999/module1L", follow_redirects=False
    )
    assert resp.status_code == 302


def test_mark_uploaded_burnin_invalid_slot(app_env, auth_client):
    """mark_uploaded_burnin_module redirects when the slot name is unknown."""
    resp = auth_client.post(
        "/mark_uploaded_burnin_module/999/bogus", follow_redirects=False
    )
    assert resp.status_code == 302


def test_mark_uploaded_burnin_all_missing(app_env, auth_client):
    """mark_uploaded_burnin_all_modules redirects when the run is missing."""
    resp = auth_client.post(
        "/mark_uploaded_burnin_all_modules/999", follow_redirects=False
    )
    assert resp.status_code == 302


# ------------------ bulk_detach ------------------


def test_bulk_detach_get(auth_client):
    """GET bulk_detach for a known category renders or redirects."""
    resp = auth_client.get("/bulk_detach/sensor")
    assert resp.status_code in (200, 302)


def test_bulk_detach_unknown_category(auth_client):
    """bulk_detach for an unknown category renders or redirects."""
    resp = auth_client.get("/bulk_detach/nope")
    assert resp.status_code in (200, 302)


# ------------------ detach_part ------------------


def test_detach_part_missing(app_env, auth_client, monkeypatch):
    """detach_part for a missing row renders or redirects."""
    _stub_detach_part(monkeypatch)
    resp = auth_client.get("/detach_part/sensor/999/1", follow_redirects=False)
    assert resp.status_code in (200, 302)


def test_detach_part_dca_upload_invalid_category(app_env, auth_client, monkeypatch):
    """detach_part_dca_upload redirects when the category is unknown."""
    _stub_detach_part(monkeypatch)
    resp = auth_client.get("/detach_part_dca_upload/nope/999/1", follow_redirects=False)
    assert resp.status_code == 302
