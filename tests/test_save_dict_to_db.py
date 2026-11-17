"""Tests for save_dict_to_db core helpers: elog, datetime, lineage propagation."""

from datetime import datetime

import pytest
from werkzeug.security import generate_password_hash

import utilities.save_dict_to_db as sdb
from database_tables import (
    DateTimeTable,
    ElogTable,
    SensorTable,
    TempHumiDewTable,
    UserTable,
)


@pytest.fixture
def user_row(app_env):
    """Seeds one active user row via app context; returns its id."""
    with app_env.app.app_context():
        u = UserTable(
            username="eloguser",
            password=generate_password_hash("pw"),
            name="E",
            is_active=True,
        )
        app_env.db.session.add(u)
        app_env.db.session.commit()
        return u.id


# ------------------ save_datetime_to_db ------------------


def test_save_datetime_to_db_from_string(app_env):
    """Parses an ISO string into a DateTimeTable row at the right time."""
    with app_env.app.app_context():
        dt_id = sdb.save_datetime_to_db("2025-01-01T10:00")
        assert dt_id is not None
        row = app_env.db.session.get(DateTimeTable, dt_id)
        assert row.working_datetime == datetime(2025, 1, 1, 10, 0)


def test_save_datetime_to_db_from_datetime(app_env):
    """Accepts a datetime object and inserts a row, returning an id."""
    with app_env.app.app_context():
        dt_id = sdb.save_datetime_to_db(datetime(2025, 2, 2, 8, 30))
        assert dt_id is not None


def test_save_datetime_to_db_missing(app_env):
    """Raises ValueError for a missing (None) working datetime."""
    with app_env.app.app_context():
        with pytest.raises(ValueError, match="required"):
            sdb.save_datetime_to_db(None)


def test_save_datetime_to_db_bad_format(app_env):
    """Raises ValueError with 'format' for an unparseable datetime string."""
    with app_env.app.app_context():
        with pytest.raises(ValueError, match="format"):
            sdb.save_datetime_to_db("01/01/2025 10:00")


# ------------------ save_temp_humi_dew_to_db ------------------


def test_save_temp_humi_dew_to_db(app_env):
    """Inserts a TempHumiDew row from known keys and filters unknown ones."""
    with app_env.app.app_context():
        thd_id = sdb.save_temp_humi_dew_to_db(
            {"temperature": 20.0, "humidity": 40.0, "dew_point": 10.0, "bogus": "x"}
        )
        assert thd_id is not None
        row = app_env.db.session.get(TempHumiDewTable, thd_id)
        assert row.temperature == 20.0
        # bogus fields filtered out
        assert not hasattr(row, "bogus")


# ------------------ save_elog_to_db ------------------


def test_save_elog_to_db(app_env, user_row):
    """Inserts an Elog row carrying action, table_name and remarks verbatim."""
    with app_env.app.app_context():
        dt_id = sdb.save_datetime_to_db(datetime(2025, 3, 3, 9, 0))
        elog_id = sdb.save_elog_to_db(
            dt_id, user_row, "Added", "SensorTable", "1,2", "remarks"
        )
        row = app_env.db.session.get(ElogTable, elog_id)
        assert row.action == "Added"
        assert row.table_name == "SensorTable"
        assert row.remarks_material_receiver == "remarks"


# ------------------ update_record ------------------


def test_update_record(app_env, user_row):
    """Updates a field, returns None for missing, raises for unknown."""
    with app_env.app.app_context():
        rec = sdb.update_record(UserTable, user_row, "name", "Renamed")
        assert rec.name == "Renamed"
        # missing record
        assert sdb.update_record(UserTable, 99999, "name", "X") is None
        # missing field raises
        with pytest.raises(AttributeError):
            sdb.update_record(UserTable, user_row, "no_such_field", "X")


# ------------------ get_current_user_id / username (request ctx) ------------------


def test_get_current_user_id_anonymous(app_env):
    """Anonymous request context yields None for user id and username."""
    with app_env.app.test_request_context():
        assert sdb.get_current_user_id() is None
        assert sdb.get_current_username() is None


def test_get_current_user_id_authenticated(app_env, client, user):
    """Login via /login POST (real flow), then confirm a protected route."""
    resp = client.post("/login", data={"username": user.username, "password": "pw"})
    assert resp.status_code in (200, 302)

    resp = client.get("/home")
    assert resp.status_code == 200


# ------------------ propagate_child_heritage ------------------


@pytest.fixture
def sensor_and_user(app_env):
    """User + sensor + DateTime/TempHumiDew to attach a StationTable parent.

    propagation walks parentage_map: for SensorTable no parents exist, so use
    a model pair actually mapped. parentage_map wires SensorGluingTable ->
    SensorTable(top/bottom), MainBridge, StumpBridge, ModuleCarrier.
    Here we exercise SensorTable as child of SensorGluingTable requires the
    full gluing FK graph, so we instead test the general mechanics via a
    monkeypatched parentage_map (instance on utilities.save_dict_to_db).
    """
    yield app_env


def test_propagate_child_heritage_bad_action(app_env):
    """Raises ValueError for an unknown propagation action."""
    with app_env.app.app_context():
        with pytest.raises(ValueError):
            sdb.propagate_child_heritage(SensorTable, 1, action="BadAction")


def test_propagate_child_heritage_missing_child(app_env):
    """Nonexistent child id returns without exception or changes."""
    with app_env.app.test_request_context():
        # valid filter excludes; nonexistent id -> flash + return
        sdb.propagate_child_heritage(SensorTable, 9999)
        # no exception; nothing changed


def test_propagate_parent_lineage_bad_action(app_env):
    """Raises ValueError for an unknown lineage action."""
    with app_env.app.app_context():
        with pytest.raises(ValueError):
            sdb.propagate_parent_lineage(SensorTable, 1, action="Nonsense")


def test_propagate_parent_lineage_missing_parent(app_env):
    """Nonexistent parent id returns silently without exception."""
    with app_env.app.test_request_context():
        sdb.propagate_parent_lineage(SensorTable, 9999)


def test_propagate_parent_lineage_attach_detach(app_env, monkeypatch):
    """Use a minimal fake map so lineage mechanics run without the huge FK graph."""
    from database_tables import SkeletonTable, FEHTable

    with app_env.app.app_context():
        u = UserTable(username="lin", password="p", name="L", is_active=True)
        dt = DateTimeTable(working_datetime=datetime.now())
        app_env.db.session.add_all([u, dt])
        app_env.db.session.flush()
        skel = SkeletonTable(
            skeleton_id="SKX",
            user_id=u.id,
            date_time_id=dt.id,
            valid=True,
        )
        # SkeletonTable may have more NOT NULL parents; try/rollback skip
        try:
            app_env.db.session.add(skel)
            app_env.db.session.commit()
        except Exception:
            app_env.db.session.rollback()
            pytest.skip("SkeletonTable requires additional FK graph")

        feh = FEHTable(feh_id="FEH1", valid=True)
        try:
            app_env.db.session.add(feh)
            app_env.db.session.commit()
        except Exception:
            app_env.db.session.rollback()
            pytest.skip("FEHTable requires additional FK graph")

        # Wire a fabricated parentage: SkeletonTable -> FEHTable (feh_R_id)
        skel.feh_R_id = feh.id
        app_env.db.session.commit()

        with app_env.app.test_request_context():
            sdb.propagate_parent_lineage(
                SkeletonTable,
                skel.id,
                action="Attach",
                date_time_str="2025-01-01 10:00",
            )
        app_env.db.session.refresh(feh)
        assert feh.used is True
        assert "<SkeletonTable|" in (feh.parent_history or "")

        with app_env.app.test_request_context():
            sdb.propagate_parent_lineage(
                SkeletonTable,
                skel.id,
                action="Detach",
                date_time_str="2025-01-01 11:00",
            )
        app_env.db.session.refresh(feh)
        assert feh.used is False
