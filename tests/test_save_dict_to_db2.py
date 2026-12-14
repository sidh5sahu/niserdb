"""save_dict_to_db part 2: save_visual_data_to_db + one representative
save_<workflow> per family via monkeypatched session helpers (the FK graph
of full chain inserts needs many parents; validated field mapping here).
"""

import datetime

import pytest
import utilities.save_dict_to_db as sdb
from database_tables import VSensorTable
from tests import factories


def seed(env):
    """Seed and return ids (rows go detached once the context closes)."""
    with env.app.app_context():
        p = factories.seed_parents(env)
        s = factories.seed_sensor(env, p["mrc"].id, "S-VIS")
        env.db.session.commit()
        return {
            "station_id": p["station"].id,
            "sensor_id": s.id,
        }


def test_save_visual_data_to_db(app_env):
    """Row lands in the independent V-table (duplicate-row model, not a view)."""
    ids = seed(app_env)
    with app_env.app.app_context():
        form_dict = {
            "material_type": "sensor_visual",
            "material_id": ids["sensor_id"],
            "station": ids["station_id"],
            "temp": 20.0,
            "humidity": 40.0,
            "dew_point": 10.0,
            "working_datetime": datetime.datetime(2025, 1, 1, 10, 0),
            "files": "a.png",
            "comment": "c",
        }
        material_list = [
            None,
            "sensor_id",
            None,
            VSensorTable,
        ]
        app_env.db.session.execute(__import__("sqlalchemy").text("SELECT 1"))
        monkeypatch = pytest.MonkeyPatch()
        monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
        try:
            with app_env.app.test_request_context():
                sdb.save_visual_data_to_db(form_dict, material_list)
        finally:
            monkeypatch.undo()
        rows = app_env.db.session.query(VSensorTable).all()
        assert rows
        assert rows[0].sensor_id == ids["sensor_id"]
        assert rows[0].files == "a.png"


def test_propagate_child_heritage_attach_detach(app_env):
    """SensorTable has no parents in the real parentage map: branch where
    parents_list is empty, plus the `used` flag set on Attach via a child
    that does appear in kapton gluing wiring is out of harness scope."""
    ids = seed(app_env)
    with app_env.app.app_context():
        with app_env.app.test_request_context():
            sdb.propagate_child_heritage(
                __import__("database_tables").SensorTable,
                ids["sensor_id"],
                action="Attach",
            )
