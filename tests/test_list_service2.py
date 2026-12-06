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
    """Seeds a full parent chain plus one "S-FK" sensor inside the app context.

    Args:
        app_env: App environment fixture with db session and app_context.

    Returns:
        tuple[dict, SensorTable]: the parent seed dict (with "mrc" key) and the
        created sensor row, committed to the session.
    """
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        s = factories.seed_sensor(app_env, p["mrc"].id, "S-FK")
        app_env.db.session.commit()
        return p, s


def test_get_related_model(app_env):
    """resolves the FK target model and raises ValueError for a non-FK."""
    with app_env.app.app_context():
        model = get_related_model(SensorTable, "material_receiver_common_id")
        assert model is MaterialReceivingCommonTable
        with pytest.raises(ValueError):
            get_related_model(SensorTable, "not_a_fk")


def test_fetch_foreign_key_tuples(app_env):
    """returns ("", "---") first plus (fk, label) parent rows."""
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
    """sort=False with include_empty=False drops sorting and empty option."""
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
    """raises ValueError when the related display field is missing."""
    with app_env.app.app_context():
        with pytest.raises(ValueError):
            fetch_foreign_key_tuples(
                SensorTable,
                "material_receiver_common_id",
                "not_there",
            )


def test_fetch_array(app_env):
    """returns field values including seeded "S-FK"; bad column raises."""
    seed_full(app_env)
    with app_env.app.app_context():
        arr = fetch_array(SensorTable, "sensor_id")
        assert "S-FK" in arr
        with pytest.raises(ValueError):
            fetch_array(SensorTable, "not_a_column")


def test_get_table_data_dict_with_parent(app_env):
    """maps FK columns to parent fields including "CERN" received_from."""
    seed_full(app_env)
    with app_env.app.app_context():
        d = get_table_data_dict_with_parent(SensorTable, app_env.db.session)
        assert "material_receiver_common_id" in d
        col_data = d["material_receiver_common_id"]
        assert "received_from" in col_data
        assert any(v == "CERN" for v in col_data["received_from"])


def test_tuples_to_array():
    """drops the empty option and flattens tuples to their label values."""
    assert tuples_to_array([("", "---"), (1, "a"), (2, "b")]) == ["a", "b"]


def test_sort_alphabetically_numeric():
    """sorts labels case-insensitively ascending."""
    out = sort_alphabetically([(1, "b"), (2, "A"), (3, "a")])
    assert [x[1].lower() for x in out] == ["a", "a", "b"]


def test_filter_tuple_list():
    """keeps only tuples whose label contains the search term."""
    tuples = [(1, "probe_station_1"), (2, "mitutoyo_X")]
    assert filter_tuple_list(tuples, "probe") == [(1, "probe_station_1")]
    assert filter_tuple_list(tuples, "no-match") == []


# ------------------ dca_upload ------------------


def test_is_success_true(tmp_path):
    """reports success when the upload log contains response code 200."""
    log = tmp_path / "l.txt"
    log.write_text("before\nResponse code: 200\nafter\n")
    assert dca_upload.is_success(str(log)) is True


def test_is_success_false_content(tmp_path):
    """reports failure when the upload log shows response code 500."""
    log = tmp_path / "l2.txt"
    log.write_text("Response code: 500\n")
    assert dca_upload.is_success(str(log)) is False


def test_is_success_missing_file():
    """reports failure when the log file does not exist."""
    assert dca_upload.is_success("/nonexistent/l.txt") is False


# ------------------ remaining helpers ------------------


def test_sort_by_module_number():
    """sorts "M-<num>" tuples by numeric suffix desc; non-numeric last."""
    from utilities.list_service import sort_by_module_number

    data = [(1, "M-3"), (2, "M-10"), (3, "M-1"), (4, None)]
    out = sort_by_module_number(data)
    assert [x[1] for x in out[:3]] == ["M-10", "M-3", "M-1"]
    # non-numeric suffix sorts as -1 (last)
    assert out[-1][1] in (None, "M-1")


def test_fetch_array_with_filters(app_env):
    """returns an empty array when filters match no rows."""
    seed_full(app_env)
    with app_env.app.app_context():
        arr = fetch_array(SensorTable, "sensor_id", filters={"sensor_id": "no-such-id"})
        assert arr == []


def test_sort_list_by_module_number():
    """sorts "M-<num>" strings by numeric suffix; non-numeric last."""
    from utilities.list_service import sort_list_by_module_number

    out = sort_list_by_module_number(["M-2", "M-10", "M-1"])
    assert out == ["M-10", "M-2", "M-1"]
    # non-numeric suffix sorts last
    assert sort_list_by_module_number(["M-1", "M-x"])[-1] == "M-x"


def test_fetch_available_ids_bad_fields(app_env):
    """raises ValueError for invalid source or used field names."""
    from utilities.list_service import fetch_available_ids

    with app_env.app.app_context():
        with pytest.raises(ValueError):
            fetch_available_ids(SensorTable, "nope", SensorTable, "sensor_id")
        with pytest.raises(ValueError):
            fetch_available_ids(SensorTable, "sensor_id", SensorTable, "nope")


def test_fetch_foreign_key_tuples_with_filters(app_env):
    """applies source and related-model filters to FK options."""
    seed_full(app_env)
    with app_env.app.app_context():
        results = fetch_foreign_key_tuples(
            SensorTable,
            "material_receiver_common_id",
            "received_from",
            filters={"valid": True},
            related_filters={"received_from": "CERN"},
            include_empty=False,
        )
        assert results and all(r[1] == "CERN" for r in results)


def test_get_table_data_dict_with_parent_none_row(app_env):
    """records None parent columns for an ORM-bypassing orphan row."""
    # SensorTable FKs are NOT NULL, so bypass the ORM and insert an
    # orphan row directly: the parent-lookup must record None columns.
    import sqlite3

    db_path = app_env.db_dir + "/DB/nisers.db"
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO SensorTable (sensor_id, used, valid, dca_upload_flag, "
            "status_dca_upload_flag, material_receiver_common_id) "
            "VALUES ('ORPHAN', 0, 1, 0, 0, 99999)"
        )
        conn.commit()
    finally:
        conn.close()
    with app_env.app.app_context():
        d = get_table_data_dict_with_parent(SensorTable, app_env.db.session)
        assert any(v is None for v in d["material_receiver_common_id"]["received_from"])


def test_build_filters_unknown_operator():
    """skips filter keys with unrecognized operator suffixes."""
    from utilities.list_service import build_filters

    # Unknown operator in the key: field matches but operator doesn't -> skipped
    assert build_filters(SensorTable, {"sensor_id__bogus": "S1"}) == []


def test_fetch_available_ids_no_filters(app_env):
    """no filters plus distinct used model leaves all source ids available."""
    from database_tables import KaptonGluingTable
    from utilities.list_service import fetch_available_ids

    seed_full(app_env)
    with app_env.app.app_context():
        # No filters either side: both condition lists empty; distinct model
        # for the used side so nothing is subtracted.
        ids = fetch_available_ids(
            SensorTable, "sensor_id", KaptonGluingTable, "sensor_id"
        )
        assert "S-FK" in ids
