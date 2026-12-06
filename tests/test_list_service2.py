"""list_service part 2: FK helpers, array helpers, dca_upload."""

import pytest
from database_tables import SensorTable, MaterialReceivingCommonTable
from tests import factories
from utilities import dca_upload
from utilities.list_service import (
    fetch_foreign_key_tuples,
    fetch_array,
    get_related_model,
    get_table_data_dict_with_parent,
    tuples_to_array,
    filter_tuple_list,
    sort_alphabetically,
)


def seed_full(app_env):
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        s = factories.seed_sensor(app_env, p["mrc"].id, "S-FK")
        app_env.db.session.commit()
        return p, s


def test_get_related_model(app_env):
    with app_env.app.app_context():
        model = get_related_model(SensorTable, "material_receiver_common_id")
        assert model is MaterialReceivingCommonTable
        with pytest.raises(ValueError):
            get_related_model(SensorTable, "not_a_fk")


def test_fetch_foreign_key_tuples(app_env):
    seed_full(app_env)
    with app_env.app.app_context():
        results = fetch_foreign_key_tuples(
            SensorTable,
            "material_receiver_common_id",
            "received_from",
        )
        # default: [("", "---"), (fk, label)]
        assert results[0] == ("", "---")
        assert any(r[1] == "CERN" for r in results)


def test_fetch_foreign_key_tuples_no_sort_no_empty(app_env):
    seed_full(app_env)
    with app_env.app.app_context():
        results = fetch_foreign_key_tuples(
            SensorTable,
            "material_receiver_common_id",
            "received_from",
            sort=False,
            include_empty=False,
        )
        assert results and results[0][0] != ""


def test_fetch_foreign_key_tuples_bad_related_field(app_env):
    with app_env.app.app_context():
        with pytest.raises(ValueError):
            fetch_foreign_key_tuples(
                SensorTable,
                "material_receiver_common_id",
                "not_there",
            )


def test_fetch_array(app_env):
    seed_full(app_env)
    with app_env.app.app_context():
        arr = fetch_array(SensorTable, "sensor_id")
        assert "S-FK" in arr
        with pytest.raises(ValueError):
            fetch_array(SensorTable, "not_a_column")


def test_get_table_data_dict_with_parent(app_env):
    seed_full(app_env)
    with app_env.app.app_context():
        d = get_table_data_dict_with_parent(SensorTable, app_env.db.session)
        assert "material_receiver_common_id" in d
        col_data = d["material_receiver_common_id"]
        assert "received_from" in col_data
        assert any(v == "CERN" for v in col_data["received_from"])


def test_tuples_to_array():
    assert tuples_to_array([("", "---"), (1, "a"), (2, "b")]) == ["a", "b"]


def test_sort_alphabetically_numeric():
    out = sort_alphabetically([(1, "b"), (2, "A"), (3, "a")])
    assert [x[1].lower() for x in out] == ["a", "a", "b"]


def test_filter_tuple_list():
    tuples = [(1, "probe_station_1"), (2, "mitutoyo_X")]
    assert filter_tuple_list(tuples, "probe") == [(1, "probe_station_1")]
    assert filter_tuple_list(tuples, "no-match") == []


# ------------------ dca_upload ------------------


def test_is_success_true(tmp_path):
    log = tmp_path / "l.txt"
    log.write_text("before\nResponse code: 200\nafter\n")
    assert dca_upload.is_success(str(log)) is True


def test_is_success_false_content(tmp_path):
    log = tmp_path / "l2.txt"
    log.write_text("Response code: 500\n")
    assert dca_upload.is_success(str(log)) is False


def test_is_success_missing_file():
    assert dca_upload.is_success("/nonexistent/l.txt") is False
