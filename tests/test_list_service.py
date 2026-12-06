"""list_service tests: build_filters, fetch_tuples, fetch_available_ids."""

import pytest

from datetime import datetime
from utilities.list_service import (
    build_filters,
    fetch_tuples,
    fetch_available_ids,
    DEFAULT_EMPTY_OPTION,
)
from database_tables import (
    SensorTable,
    MaterialReceivingCommonTable,
    UserTable,
    DateTimeTable,
    TempHumiDewTable,
    StationTable,
)


@pytest.fixture
def mrc_context(app_env):
    """Full FK chain: User, DateTime, TempHumiDew, Station -> MaterialReceivingCommon."""
    with app_env.app.app_context():
        u = UserTable(username="dbuser", password="pw", name="DB User", is_active=True)
        dt = DateTimeTable(working_datetime=datetime.now())
        thd = TempHumiDewTable(temperature=20.0, dew_point=10.0, humidity=50.0)
        app_env.db.session.add_all([u, dt, thd])
        app_env.db.session.flush()

        st = StationTable(
            station_name="Station A",
            station_location="Loc A",
            comment="",
            files="",
            user_id=u.id,
            date_time_id=dt.id,
        )
        app_env.db.session.add(st)
        app_env.db.session.flush()

        m = MaterialReceivingCommonTable(
            received_from="Test Supplier",
            material_name="Test Material",
            user_id=u.id,
            date_time_id=dt.id,
            temp_humi_dew_id=thd.id,
            station_id=st.id,
        )
        app_env.db.session.add(m)
        app_env.db.session.commit()
        return m.id


def test_build_filters():
    """builds eq/ne/in/not_in/like/gte/lte filters; unknown fields skipped."""
    # eq (default operator)
    f = build_filters(SensorTable, {"sensor_id": "S1"})
    s = str(f[0])
    assert "sensor_id = :sensor_id_1" in s

    # ne: includes NULL values
    f = build_filters(SensorTable, {"sensor_id__ne": "S1"})
    s = str(f[0])
    assert "sensor_id != :sensor_id_1" in s
    assert "sensor_id IS NULL" in s

    # in
    f = build_filters(SensorTable, {"sensor_id__in": ["S1", "S2"]})
    assert "sensor_id IN" in str(f[0])

    # not_in: includes NULL values
    f = build_filters(SensorTable, {"sensor_id__not_in": ["S1", "S2"]})
    s = str(f[0])
    assert "sensor_id NOT IN" in s
    assert "sensor_id IS NULL" in s

    # like
    f = build_filters(SensorTable, {"sensor_id__like": "S%"})
    assert "sensor_id LIKE" in str(f[0])

    # contains
    f = build_filters(SensorTable, {"sensor_id__contains": "1"})
    assert "sensor_id LIKE" in str(f[0])

    # gte / lte
    f = build_filters(SensorTable, {"id__gte": 10})
    assert "id >= :id_1" in str(f[0])
    f = build_filters(SensorTable, {"id__lte": 10})
    assert "id <= :id_1" in str(f[0])

    # Unknown field: skipped, no condition
    assert build_filters(SensorTable, {"nonexistent_column": "x"}) == []

    # Falsy filters -> []
    assert build_filters(SensorTable, None) == []
    assert build_filters(SensorTable, {}) == []


def test_fetch_tuples(app_env, mrc_context):
    """fetch_tuples: empty option, filters, custom sorter; bad field raises."""
    with app_env.app.app_context():
        s1 = SensorTable(
            sensor_id="S1",
            used=False,
            valid=True,
            material_receiver_common_id=mrc_context,
        )
        s2 = SensorTable(
            sensor_id="S2",
            used=False,
            valid=True,
            material_receiver_common_id=mrc_context,
        )
        app_env.db.session.add_all([s1, s2])
        app_env.db.session.commit()

        # Basic fetch: returns tuple (id, field) rows, includes empty option by default
        results = fetch_tuples(SensorTable, "sensor_id", filters={})
        assert results[0] == DEFAULT_EMPTY_OPTION[0]
        row_values = [r[1] for r in results[1:]]
        assert set(row_values) >= {"S1", "S2"}

        # Filtered
        results = fetch_tuples(SensorTable, "sensor_id", filters={"sensor_id": "S1"})
        assert [r[1] for r in results[1:]] == ["S1"]

        # include_empty=False drops the ("", "---") option
        results = fetch_tuples(
            SensorTable, "sensor_id", filters={}, include_empty=False
        )
        assert results[0][1] in ("S1", "S2")

        # Custom sorter: reverse
        results = fetch_tuples(
            SensorTable,
            "sensor_id",
            filters={},
            include_empty=False,
            sorter=lambda rows: sorted(rows, key=lambda r: r[1], reverse=True),
        )
        ids = [r[1] for r in results]
        assert ids[:2] == ["S2", "S1"]

        # Invalid field raises
        with pytest.raises(ValueError):
            fetch_tuples(SensorTable, "nonexistent_field", filters={})


def test_fetch_available_ids(app_env, mrc_context):
    """returns valid unused source ids, excluding those flagged used."""
    with app_env.app.app_context():
        s1 = SensorTable(
            sensor_id="AVAIL",
            used=False,
            valid=True,
            material_receiver_common_id=mrc_context,
        )
        s2 = SensorTable(
            sensor_id="USED",
            used=True,
            valid=True,
            material_receiver_common_id=mrc_context,
        )
        s3 = SensorTable(
            sensor_id="INVALID",
            used=False,
            valid=False,
            material_receiver_common_id=mrc_context,
        )
        app_env.db.session.add_all([s1, s2, s3])
        app_env.db.session.commit()

        # source: valid Sensor ids; used: Sensor "used" flag via same model
        ids = fetch_available_ids(
            SensorTable,
            "sensor_id",
            SensorTable,
            "sensor_id",
            source_filters={"used": False, "valid": True},
            used_filters={"used": True},
        )
        assert "AVAIL" in ids
        assert "USED" not in ids
        assert "INVALID" not in ids


def test_fetch_tuples_sort_false(app_env, mrc_context):
    """fetch_tuples with sort=False skips sorting and the empty option."""
    with app_env.app.app_context():
        s1 = SensorTable(
            sensor_id="SZ",
            used=False,
            valid=True,
            material_receiver_common_id=mrc_context,
        )
        app_env.db.session.add(s1)
        app_env.db.session.commit()
        results = fetch_tuples(
            SensorTable, "sensor_id", filters={}, sort=False, include_empty=False
        )
        assert [r[1] for r in results] == ["SZ"]
