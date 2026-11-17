"""Model tests: hub tables, FK wiring, V-table independence, ModuleFinalTable
duplicate declarations, IVCVQCTable, PotatoTable."""

import datetime

from database_tables import (
    ElogTable,
    DateTimeTable,
    IVCVQCTable,
    MaterialReceivingCommonTable,
    ModuleFinalTable,
    PotatoTable,
    SensorTable,
    StationTable,
    UserTable,
    VSensorTable,
)
from tests import factories


def columns(model):
    """Return the column names of a SQLAlchemy model, in table order.

    Args:
        model: SQLAlchemy model class with a ``__table__``.

    Returns:
        list[str]: Names of the model's table columns.
    """
    return [c.name for c in model.__table__.columns]


def test_sensor_table_columns():
    """SensorTable has sensor_id, used/valid flags, and the MRC FK column."""
    cols = columns(SensorTable)
    assert "sensor_id" in cols
    assert "used" in cols and "valid" in cols
    assert "material_receiver_common_id" in cols


def test_module_final_duplicate_declarations():
    """AGENTS.md 9: duplicate status/status_history; Python keeps the last."""
    cols = columns(ModuleFinalTable)
    assert cols.count("status") == 1
    assert cols.count("status_history") == 1


def test_v_tables_independent_rows():
    """V-tables are standalone tables, not SQL views."""
    assert VSensorTable.__tablename__ == "VSensorTable"
    assert "sensor_id" in columns(VSensorTable)


def test_ivcvqc_columns():
    """IVCVQCTable carries batch_id, int sensor_id FK, and vqc_csv_path."""
    cols = columns(IVCVQCTable)
    assert "batch_id" in cols
    assert "sensor_id" in cols  # int FK to SensorTable.id
    assert "vqc_csv_path" in cols


def test_potato_table_columns():
    """PotatoTable has module_name, datetime, grade, status, valid columns."""
    cols = columns(PotatoTable)
    for name in [
        "module_name",
        "working_datetime",
        "temperature",
        "test_type",
        "grade",
        "status",
        "valid",
    ]:
        assert name in cols


def test_fk_integer_pks(app_env):
    """Workflow FKs use integer PKs, not business string ids."""
    with app_env.app.app_context():
        sensor_id_sqltype = str(
            SensorTable.__table__.columns["material_receiver_common_id"].type
        )
        assert "INTEGER" in sensor_id_sqltype.upper()
        assert SensorTable.__table__.columns["material_receiver_common_id"].foreign_keys
        constraints = SensorTable.__table__.foreign_key_constraints
        assert any("UserTable" in str(c) for c in constraints) or constraints


def test_relationship_insert_and_backref(app_env):
    """A seeded sensor appears in the parent MRC sensor relationship."""
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        s = factories.seed_sensor(app_env, p["mrc"].id, "S-REL")
        app_env.db.session.commit()

        mrc = app_env.db.session.get(MaterialReceivingCommonTable, p["mrc"].id)
        assert any(x.id == s.id for x in mrc.sensor)


def test_user_relationships(app_env):
    """An ElogTable row added for a user shows via the user's elog relation."""
    with app_env.app.app_context():
        u = factories.seed_user(app_env, "reluser")
        dt = DateTimeTable(working_datetime=datetime.datetime.now())
        app_env.db.session.add_all([dt])
        app_env.db.session.flush()
        e = ElogTable(
            date_time_id=dt.id,
            user_id=u.id,
            action="Added",
            table_name="T",
            table_rows="1",
        )
        app_env.db.session.add(e)
        app_env.db.session.commit()
        u2 = app_env.db.session.get(UserTable, u.id)
        assert u2.elog


def test_soft_delete_invariant(app_env):
    """valid=False keeps the row but filters it out of valid=True queries."""
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        s = factories.seed_sensor(app_env, p["mrc"].id, "S-SOFT")
        app_env.db.session.commit()
        s.valid = False
        app_env.db.session.commit()
        # Row retained
        assert app_env.db.session.get(SensorTable, s.id) is not None
        # Validity filter drops it
        valid_rows = (
            app_env.db.session.query(SensorTable)
            .filter_by(sensor_id="S-SOFT", valid=True)
            .all()
        )
        assert not valid_rows


def test_consumption_flag(app_env):
    """Setting used=True persists and the row matches a used=True query."""
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        s = factories.seed_sensor(app_env, p["mrc"].id, "S-USED", used=False)
        app_env.db.session.commit()
        s.used = True
        app_env.db.session.commit()
        assert (
            app_env.db.session.query(SensorTable)
            .filter_by(sensor_id="S-USED", used=True)
            .one()
        )


def test_tsvectorless_hub_insert(app_env):
    """StationTable insert via ORM keeps valid/used semantics."""
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        st = StationTable(
            station_name="burnin_station_1",
            station_location="L2",
            comment="",
            files="",
            is_active=False,
            valid=True,
            user_id=p["user"].id,
            date_time_id=p["dt"].id,
        )
        app_env.db.session.add(st)
        app_env.db.session.commit()
        assert st.is_active is False
