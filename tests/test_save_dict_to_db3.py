"""save_dict_to_db part 3: representative save_<workflow>_data functions with
the full FK graph seeded (User/DateTime/THD/Station/MRC + part rows)."""

import datetime

import pytest

import utilities.save_dict_to_db as sdb
from database_tables import (
    BondWireTable,
    GlueTable,
    KaptonGluingTable,
    KaptonStripsTable,
    SensorHVTailBondingTable,
    SensorHVTailEncapsulationTable,
    SensorTable,
    StationTable,
    UserTable,
    WireBonderWedgeToolTable,
    VSensorTable,
)
from tests import factories


@pytest.fixture
def world(app_env):
    """All the parents the save_* functions reference, as int ids."""
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        sensor = factories.seed_sensor(app_env, p["mrc"].id, "S-SAVE")
        jig1 = factories.seed_jig(app_env, p["mrc"].id, p["user"].id, "kgf_jig_1")
        jig2 = factories.seed_jig(app_env, p["mrc"].id, p["user"].id, "nmf_jig_2")
        glue_a = GlueTable(
            glue_batch_id="601lv_part_a",
            expiry_date=datetime.date(2026, 1, 1),
            material_receiver_common_id=p["mrc"].id,
            valid=True,
        )
        glue_b = GlueTable(
            glue_batch_id="601lv_part_b",
            expiry_date=datetime.date(2026, 1, 1),
            material_receiver_common_id=p["mrc"].id,
            valid=True,
        )
        kl = KaptonStripsTable(
            kapton_id="kapton_long_1",
            material_receiver_common_id=p["mrc"].id,
            valid=True,
        )
        ks = KaptonStripsTable(
            kapton_id="kapton_short_1",
            material_receiver_common_id=p["mrc"].id,
            valid=True,
        )
        app_env.db.session.add_all([glue_a, glue_b, kl, ks])
        app_env.db.session.flush()
        app_env.db.session.commit()
        yield app_env, {
            "user": p["user"].id,
            "dt": p["dt"].id,
            "thd": p["thd"].id,
            "station": p["station"].id,
            "sensor": sensor.id,
            "jig1": jig1.id,
            "jig2": jig2.id,
            "glue_a": glue_a.id,
            "glue_b": glue_b.id,
            "kl": kl.id,
            "ks": ks.id,
        }
        app_env.db.session.remove()


def ctx(env):
    """Builds a context-manager that yields a Flask test request context.

    Args:
        env: The app_env fixture whose app provides the request context.

    Returns:
        A _Ctx class whose __enter__ returns an active request context.
    """

    class _Ctx:
        def __enter__(self_inner):
            """Returns the entered Flask test request context."""
            return env.app.test_request_context().__enter__()

        def __exit__(self_inner, *a):
            """Returns None so exceptions propagate unhandled."""
            return None

    return _Ctx()


def test_save_visual_data_to_db_attribute_error(world, monkeypatch):
    """Raises ValueError for a malformed visual-data payload or field list."""
    app_env, ids = world
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    with app_env.app.app_context():
        with pytest.raises(ValueError):
            sdb.save_visual_data_to_db(
                {"files": None, "working_datetime": datetime.datetime(2025, 1, 1)},
                [None, "not_a_field", None, VSensorTable],
            )


def test_save_kapton_gluing_data(world, monkeypatch):
    """Persists a full kapton gluing payload incl. cooling_point."""
    app_env, ids = world
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: ids["user"])
    with app_env.app.app_context():
        sdb.save_kapton_gluing_data(
            {
                "working_datetime": datetime.datetime(2025, 1, 1, 9, 0),
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
                "cooling_point": 1,
                "files": "f.png",
                "comment": "c",
                "part_A_batch_no": str(ids["glue_a"]),
                "part_B_batch_no": str(ids["glue_b"]),
                "glue_prepared_at": datetime.datetime(2025, 1, 1, 8, 0),
                "sensor_id": str(ids["sensor"]),
                "sensor_position": "Top",
                "sensor_orientation": "Not Rotated",
                "kapton_long_strips": str(ids["kl"]),
                "kapton_short_strips": str(ids["ks"]),
                "jig_id": str(ids["jig1"]),
                "station_id": str(ids["station"]),
            }
        )
        row = app_env.db.session.query(KaptonGluingTable).one()
        assert row.cooling_point == 1
        sensor = app_env.db.session.get(SensorTable, ids["sensor"])
        app_env.db.session.refresh(sensor)


def test_save_hv_tail_bonding(world, monkeypatch):
    """Inserts an HV tail bonding row; sensor_id persists with its FK links."""
    app_env, ids = world
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: ids["user"])
    with app_env.app.app_context():
        # bond wire + wedge tool rows
        bw = BondWireTable(
            spool_id="BW1",
            expiry_date=datetime.date(2026, 1, 1),
            material_receiver_common_id=1,
        )
        wt = WireBonderWedgeToolTable(
            wedge_tool_id="WT1", material_receiver_common_id=1
        )
        app_env.db.session.add_all([bw, wt])
        app_env.db.session.commit()
        sdb.save_sensor_hv_tail_bonding_data(
            {
                "working_datetime": datetime.datetime(2025, 1, 2, 9, 0),
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
                "sensor_id": str(ids["sensor"]),
                "jig_id": str(ids["jig2"]),
                "bond_wire_id": str(bw.id),
                "wire_bonder_wedge_tool_id": str(wt.id),
                "station_id": str(ids["station"]),
                "comment": "",
                "files": None,
            }
        )
        row = app_env.db.session.query(SensorHVTailBondingTable).one()
        assert row.sensor_id == ids["sensor"]


def test_save_hv_tail_encapsulation(world, monkeypatch):
    """Inserts an HV tail encapsulation row with glue part A/B FKs."""
    app_env, ids = world
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: ids["user"])
    with app_env.app.app_context():
        sdb.save_sensor_hv_tail_encapsulation_data(
            {
                "working_datetime": datetime.datetime(2025, 1, 3, 9, 0),
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
                "sensor_id": str(ids["sensor"]),
                "jig_id": str(ids["jig2"]),
                "glue_part_A_id": str(ids["glue_a"]),
                "glue_part_B_id": str(ids["glue_b"]),
                "glue_prepared_at": datetime.datetime(2025, 1, 3, 8, 0),
                "station_id": str(ids["station"]),
                "comment": "",
                "files": None,
            }
        )
        assert app_env.db.session.query(SensorHVTailEncapsulationTable).one()


def test_save_hv_data(world, monkeypatch):
    """Inserts an HVTable row from the hv_csv payload."""
    app_env, ids = world
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: ids["user"])
    with app_env.app.app_context():
        sdb.save_hv_data(
            {
                "working_datetime": datetime.datetime(2025, 1, 4, 9, 0),
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
                "sensor_id": str(ids["sensor"]),
                "station_id": str(ids["station"]),
                "hv_csv": "hv.csv",
                "files": None,
                "comment": "",
            }
        )
        from database_tables import HVTable

        assert app_env.db.session.query(HVTable).one()


def test_save_iv_data(world, monkeypatch):
    """Inserts an IVTable row from the iv_csv payload."""
    app_env, ids = world
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: ids["user"])
    with app_env.app.app_context():
        sdb.save_iv_data(
            {
                "working_datetime": datetime.datetime(2025, 1, 5, 9, 0),
                "temp": 20.0,
                "humidity": 40.0,
                "dew_point": 10.0,
                "sensor_id": str(ids["sensor"]),
                "station_id": str(ids["station"]),
                "iv_csv": "iv.csv",
                "files": None,
                "comment": "",
            }
        )
        from database_tables import IVTable

        assert app_env.db.session.query(IVTable).one()


def test_save_batch_results_to_db(world):
    """Logged-in run inserts one row, skips missing sensors; rerun updates."""
    app_env, ids = world
    with app_env.app.app_context():
        result = {
            "B42": [
                {
                    "sensor_id": "S-SAVE",
                    "received_time": "2025-01-01 10:00:00",
                    "vqc_csv_path": "a.csv",
                    "sqc_csv_path": "b.csv",
                    "iv_plot_path": "p.png",
                    "VQC_MAX_VOL": 600.0,
                    "VQC_MAX_CURRENT": 2.0,
                    "SQC_MAX_VOL": 300.0,
                    "SQC_MAX_CURRENT": 1.0,
                    "vqc_cv_path": "c.csv",
                    "sqc_cv_path": "d.csv",
                    "cv_plots_path": "cp.png",
                    "Depletion_voltage": 350.0,
                },
                {"sensor_id": "MISSING", "received_time": "x"},
                {},
            ]
        }
        from flask_login import login_user, logout_user

        u = app_env.db.session.get(UserTable, ids["user"])
        # emulate authenticated request user
        with app_env.app.test_request_context():
            login_user(u)
            summary = sdb.save_batch_results_to_db(result)
            logout_user()
        assert summary["inserted"] == 1
        assert summary["updated"] == 0
        assert "MISSING" in summary["skipped"]

        # second run updates the existing row
        with app_env.app.test_request_context():
            login_user(u)
            summary2 = sdb.save_batch_results_to_db(result)
            logout_user()
        assert summary2["updated"] == 1
        assert summary2["inserted"] == 0


def test_save_batch_results_empty(world, monkeypatch):
    """Empty result dict yields an all-zero summary with batch_id None."""
    app_env, ids = world
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: None)
    out = sdb.save_batch_results_to_db({})
    assert out == {
        "batch_id": None,
        "inserted": 0,
        "updated": 0,
        "skipped": [],
    }


def test_save_module_final_data(world, monkeypatch):
    """Inserts a ModuleFinal row with the module name persisted."""
    app_env, ids = world
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: ids["user"])
    with app_env.app.app_context():
        sdb.save_module_final_data(
            {
                "working_datetime": "2025-01-06T09:00",
                "module_name": "2S_18_5_NIS-77777",
                "status": "Assembled",
                "files": None,
                "comment": "",
                "sensor_gluing_id": 1,
            }
        )
        from database_tables import ModuleFinalTable

        row = app_env.db.session.query(ModuleFinalTable).one()
        assert row.module_name == "2S_18_5_NIS-77777"


def test_save_module_additional_comment_data(world, monkeypatch):
    """Inserts a ModuleAdditionalComment row for the given sensor gluing id."""
    app_env, ids = world
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: ids["user"])
    with app_env.app.app_context():
        sdb.save_module_additional_comment_data(
            {"sensor_gluing_id": 1, "comment": "note", "files": None}
        )
        from database_tables import ModuleAdditionalCommentTable

        assert app_env.db.session.query(ModuleAdditionalCommentTable).one()


def test_save_station_to_db(world, monkeypatch):
    """Inserts a Station row; probe_station_9 lands at location L9."""
    app_env, ids = world
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: ids["user"])
    with app_env.app.app_context():
        sdb.save_station_to_db(
            {
                "working_datetime": "2025-01-07T09:00",
                "station_name": "probe_station_9",
                "station_location": "L9",
                "files": "",
                "comment": "",
            }
        )
        st = (
            app_env.db.session.query(StationTable)
            .filter_by(station_name="probe_station_9")
            .one()
        )
        assert st.station_location == "L9"
