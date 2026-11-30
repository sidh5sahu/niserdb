"""Unit tests for utilities.sensor_qc_helpers (no HTTP routes)."""

import datetime
import io
import os
from types import SimpleNamespace as NS

from database_tables import (
    IVCVQCTable,
    IVTable,
    ModuleFinalTable,
    SensorGluingTable,
    SensorTable,
)
from tests import factories
from utilities import sensor_qc_helpers as h


def _iv_csv(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write("VOLTS,CURRNT_NAMP\n")
        for v, i in rows:
            fh.write(f"{v},{i}\n")


def _seed_iv(app_env, ids, sensor_pk, iv_csv, uploaded=False):
    row = IVTable(
        iv_csv=iv_csv,
        comment="",
        valid=True,
        dca_upload_flag=uploaded,
        date_time_id=ids["dt"],
        user_id=ids["user"],
        station_id=ids["station"]["mitutoyo_1"],
        sensor_id=sensor_pk,
        temp_humi_dew_id=ids["thd"],
    )
    app_env.db.session.add(row)
    app_env.db.session.commit()
    return row


# ------------------ path / current helpers ------------------


def test_bare_path():
    assert h._bare_path(None) is None
    assert h._bare_path("a.csv") == os.path.join(h.DCA_SENSOR_IVCVQC, "a.csv")


def test_niser_current_800(app_env, tmp_path):
    assert h._niser_current_800(NS(assembly_V_max=None, assembly_I_max=None)) is None
    assert h._niser_current_800(NS(assembly_V_max=780, assembly_I_max=1)) is None
    assert h._niser_current_800(NS(assembly_V_max=800, assembly_I_max=3.5)) == 3.5
    assert h._niser_current_800(NS(assembly_V_max=805, assembly_I_max=4.5)) == 4.5

    csv_path = os.path.join(h.DCA_SENSOR_IVCVQC, "past800.csv")
    _iv_csv(csv_path, [(-799, -4), (-900, -5)])
    row = NS(
        assembly_V_max=900,
        assembly_I_max=5,
        assembly_iv_csv="past800.csv",
    )
    assert h._niser_current_800(row) == 4.0

    assert (
        h._niser_current_800(
            NS(assembly_V_max=900, assembly_I_max=5, assembly_iv_csv=None)
        )
        is None
    )
    bad = os.path.join(h.DCA_SENSOR_IVCVQC, "bad.csv")
    with open(bad, "w") as fh:
        fh.write("not a csv\n")
    assert (
        h._niser_current_800(
            NS(assembly_V_max=900, assembly_I_max=5, assembly_iv_csv="bad.csv")
        )
        is None
    )


def test_current_at_800():
    assert h._current_at_800(None) is None
    assert h._current_at_800(([], [])) is None
    assert h._current_at_800(([0.0], [1.0])) is None
    assert h._current_at_800(([-799.0], [-4.0])) == 4.0


# ------------------ DCA upload target ------------------


def test_dca_upload_target(monkeypatch):
    sensor = NS(id=1)
    monkeypatch.setattr(h, "_valid_iv_tests", lambda sensor: [])
    assert h._dca_upload_target(sensor) == (None, "No valid NISER IV test.")

    latest = {"id": 3, "iv_csv": "3.csv", "dca_upload_flag": True}
    older = {"id": 2, "iv_csv": "2.csv", "dca_upload_flag": False}
    monkeypatch.setattr(h, "_valid_iv_tests", lambda sensor: [latest, older])
    test, reason = h._dca_upload_target(sensor)
    assert test is latest
    assert reason == "IV #3 is already uploaded to DCA."

    older_up = {"id": 2, "iv_csv": "2.csv", "dca_upload_flag": True}
    monkeypatch.setattr(
        h,
        "_valid_iv_tests",
        lambda sensor: [latest | {"dca_upload_flag": False}, older_up],
    )
    test, reason = h._dca_upload_target(sensor)
    assert test is older_up
    assert " (an older test)" in reason

    fresh = [
        {"id": 3, "iv_csv": "3.csv", "dca_upload_flag": False},
        {"id": 2, "iv_csv": "2.csv", "dca_upload_flag": False},
    ]
    monkeypatch.setattr(h, "_valid_iv_tests", lambda sensor: fresh)
    assert h._dca_upload_target(sensor) == (fresh[0], None)
    assert h._dca_upload_target(sensor, 2) == (fresh[1], None)

    test, reason = h._dca_upload_target(sensor, 9)
    assert test is None
    assert reason == "IV #9 is not a valid IV test of this sensor."

    no_csv = [{"id": 4, "iv_csv": None, "dca_upload_flag": False}]
    monkeypatch.setattr(h, "_valid_iv_tests", lambda sensor: no_csv)
    test, reason = h._dca_upload_target(sensor)
    assert test is no_csv[0]
    assert reason == "IV #4 has no CSV file."


# ------------------ all-IV plot ------------------


def test_render_iv_all_png_no_data():
    row = NS(vqc_csv_path=None, sqc_csv_path=None, sensor_label="S-NONE")
    buf = h.render_iv_all_png(row, [])
    assert isinstance(buf, io.BytesIO)
    assert buf.getvalue().startswith(b"\x89PNG")


def test_render_iv_all_png_with_series():
    _iv_csv(os.path.join(h.DCA_SENSOR_IVCVQC, "vqc.csv"), [(-1, -1), (-2, -2)])
    _iv_csv(os.path.join(h.DCA_SENSOR_IVCVQC, "sqc.csv"), [(-1, -3), (-2, -4)])
    row = NS(
        vqc_csv_path="vqc.csv",
        sqc_csv_path="sqc.csv",
        sensor_label="S-PLOT",
    )
    tests = [
        {
            "id": 1,
            "working_datetime": "2025-01-01 10:00",
            "dca_upload_flag": True,
            "x": [1, 2],
            "y": [3, 4],
        },
        {
            "id": 2,
            "working_datetime": "2025-01-02 10:00",
            "dca_upload_flag": False,
            "x": [],
            "y": [],
        },
        {
            "id": 3,
            "working_datetime": "2025-01-03 10:00",
            "dca_upload_flag": False,
            "x": [2, 3],
            "y": [4, 5],
        },
    ]
    buf = h.render_iv_all_png(row, tests)
    assert buf.getvalue().startswith(b"\x89PNG")


# ------------------ dashboard context ------------------


def test_sensor_dca_context_and_dashboard_row(app_env):
    ids = factories.seed_full_chain(app_env)
    top, bot = ids["sensor_top"], ids["sensor_bot"]

    older = _seed_iv(app_env, ids, top, None, uploaded=True)
    _seed_iv(app_env, ids, top, None, uploaded=False)
    _seed_iv(app_env, ids, bot, None, uploaded=True)

    top_sensor = app_env.db.session.get(SensorTable, top)
    top_sensor.status = "good"
    glue1 = app_env.db.session.get(SensorGluingTable, ids["sensor_gluing"])
    glue1.module_id = ""
    glue2 = app_env.db.session.get(SensorGluingTable, ids["sensor_gluing2"])
    glue2.module_id = ""
    app_env.db.session.add(
        ModuleFinalTable(
            module_name="MODFALL",
            production_date=datetime.date(2025, 1, 1),
            valid=True,
            user_id=ids["user"],
            date_time_id=ids["dt"],
            sensor_gluing_id=ids["sensor_gluing"],
        )
    )
    app_env.db.session.commit()

    status, iv_dca, iv_count, modules = h._sensor_dca_context()
    assert status[top] == "good"
    assert iv_dca[top] == ("uploaded", True)
    assert iv_dca[bot] == ("uploaded", False)
    assert iv_count[top] == 2
    names = [m["module"] for m in modules[top]]
    assert "MODFALL" in names
    assert any(n.startswith("Sensor gluing #") for n in names)
    assert {m["position"] for m in modules[top]} == {"top"}

    qc = IVCVQCTable(
        batch_id="B1",
        sensor_label="S-TOP",
        received_time="2025-01-01",
        sensor_id=top,
        user_id=ids["user"],
        assembly_V_max=800,
        assembly_I_max=3.5,
        sensor_visuals="a.png, b.png",
    )
    app_env.db.session.add(qc)
    app_env.db.session.commit()

    with app_env.app.test_request_context():
        d = h._dashboard_row(qc, (status, iv_dca, iv_count, modules))
    assert d["sensor_status"] == "good"
    assert d["iv_dca_status"] == "uploaded"
    assert d["iv_dca_older"] is True
    assert d["iv_valid_count"] == 2
    assert d["modules"] == modules[top]
    assert d["niser_v_max"] == 800
    assert d["niser_current_800"] == 3.5
    assert len(d["visual_inspection_image_paths"]) == 2

    # A sensor with no valid IV and no status gets the defaults.
    lonely = factories.seed_sensor(app_env, ids["mrc"], "S-LONELY")
    app_env.db.session.commit()
    qc2 = IVCVQCTable(
        batch_id="B2",
        sensor_label="S-LONELY",
        sensor_id=lonely.id,
        user_id=ids["user"],
    )
    app_env.db.session.add(qc2)
    app_env.db.session.commit()
    with app_env.app.test_request_context():
        d2 = h._dashboard_row(qc2, h._sensor_dca_context())
    assert d2["sensor_status"] == ""
    assert d2["iv_dca_status"] == "none"
    assert d2["iv_dca_older"] is False
    assert d2["iv_valid_count"] == 0
    assert d2["modules"] == []
    assert d2["niser_current_800"] is None

    assert older.id in {t["id"] for t in h._valid_iv_tests(top)}


# ------------------ request rows / sensor lookup ------------------


def test_ivcvqc_rows_from_request(app_env):
    ids = factories.seed_full_chain(app_env)
    qc = IVCVQCTable(
        batch_id="B3",
        sensor_label="S-REQ",
        sensor_id=ids["sensor_top"],
        user_id=ids["user"],
    )
    app_env.db.session.add(qc)
    app_env.db.session.commit()

    with app_env.app.test_request_context(json={}):
        rows, data = h._ivcvqc_rows_from_request()
    assert rows == [] and data == {}

    with app_env.app.test_request_context(json={"ids": ["x"]}):
        rows, data = h._ivcvqc_rows_from_request()
    assert rows == [] and data == {"ids": ["x"]}

    with app_env.app.test_request_context(json={"ids": [qc.id]}):
        rows, _ = h._ivcvqc_rows_from_request()
    assert [r.id for r in rows] == [qc.id]


def test_qc_sensor(app_env):
    ids = factories.seed_full_chain(app_env)
    qc = IVCVQCTable(
        batch_id="B4",
        sensor_label="S-QC",
        sensor_id=ids["sensor_top"],
        user_id=ids["user"],
    )
    app_env.db.session.add(qc)
    app_env.db.session.commit()

    assert h._qc_sensor(99999) == (None, None)
    row, sensor = h._qc_sensor(qc.id)
    assert row.id == qc.id
    assert sensor.id == ids["sensor_top"]


def test_valid_iv_tests_with_and_without_folder(app_env):
    ids = factories.seed_full_chain(app_env)
    top = ids["sensor_top"]
    good = _seed_iv(app_env, ids, top, "good.csv", uploaded=True)
    empty = _seed_iv(app_env, ids, top, None, uploaded=False)
    _iv_csv(os.path.join(h.DCA_SENSOR_IVCVQC, "good.csv"), [(-799, -4), (-900, -5)])

    tests = h._valid_iv_tests(top, iv_folder=h.DCA_SENSOR_IVCVQC)
    by_id = {t["id"]: t for t in tests}
    gt = by_id[good.id]
    assert gt["dca_upload_flag"] is True
    assert gt["x"] == [-900.0, -799.0]
    assert gt["v_max"] == 900.0
    assert gt["i_max"] == 5.0
    assert gt["i_800"] == 4.0
    nt = by_id[empty.id]
    assert nt["x"] == [] and nt["y"] == []
    assert nt["v_max"] is None and nt["i_max"] is None
    assert nt["i_800"] is None

    plain = h._valid_iv_tests(top)
    assert all("x" not in t for t in plain)
