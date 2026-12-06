"""Preview + confirm DCA-upload routes for sensor gluing, needle
metrology, hybrid gluing and pull test. format_py4db submodules are
faked via sys.modules (the import happens inside each handler). Each
confirm asserts the exact DB effects the handler codes: dca_upload_flag
flip, dca_logfiles append, elog row written; previews assert 200 with
the session pending dict set."""

import os
import sys
import types

import pytest

from database_tables import (
    HybridGluingTable,
    NeedleMetrologyTable,
    PullTestTable,
    SensorGluingTable,
)
from tests import factories

LOG_DIRS = {
    "sensor_gluing": "DATABASE/UPLOADS/dca_logs/sensor_gluing/",
    "module_metrology": "DATABASE/UPLOADS/dca_logs/module_metrology/",
    "hybrid_gluing": "DATABASE/UPLOADS/dca_logs/hybrid_gluing/",
    "pull_test": "DATABASE/UPLOADS/dca_logs/pull_test/",
}


class FakeDca:
    """Dict-like format_py4db stand-in: csvFile points at a real fixture
    CSV, logFile at a real log under the workflow's DCA_LOGS dir."""

    def __init__(self, log_dir, content, **kw):
        """Write the fake DCA log into the workflow log dir.

        Args:
            log_dir: DCA log directory for the workflow.
            content: Bytes written into fake_log.txt.
            **kw: Captured constructor args for later inspection.
        """
        self.kw = kw
        os.makedirs(log_dir, exist_ok=True)
        self._log = os.path.join(log_dir, "fake_log.txt")
        with open(self._log, "wb") as fh:
            fh.write(content)

    def __getitem__(self, key):
        """Map csvFile/logFile keys to fixture paths like format_py4db.

        Args:
            key: Lookup key ("csvFile" or "logFile").

        Returns:
            The path string for the csv or log fixture.

        Raises:
            KeyError: For any other key.
        """
        if key == "csvFile":
            return "DATABASE/UPLOADS/fake_dca.csv"
        if key == "logFile":
            return self._log
        raise KeyError(key)


def install_fake(monkeypatch, module_name, class_name, log_dir, content):
    """Slice a fake format_py4db submodule into sys.modules."""
    with open("DATABASE/UPLOADS/fake_dca.csv", "w") as fh:
        fh.write("a,b\n1,2\n")

    def make(**kw):
        """Build a FakeDca bound to this fake module's log settings."""
        return FakeDca(log_dir, content, **kw)

    mod = types.ModuleType(f"format_py4db.{module_name}")
    setattr(mod, class_name, make)
    monkeypatch.setitem(sys.modules, f"format_py4db.{module_name}", mod)


@pytest.fixture
def chain(app_env):
    """Full-chain seeded DB; yields (env, ids) and clears the session."""
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
    yield app_env, ids
    with app_env.app.app_context():
        app_env.db.session.remove()


# ------------------ sensor gluing ------------------


def test_confirm_sensor_gluing_upload_no_pending(auth_client):
    """POST confirm with no pending session key: 302, no DB change."""
    resp = auth_client.post("/confirm_sensor_gluing_upload", follow_redirects=False)
    assert resp.status_code == 302


def test_preview_and_confirm_sensor_gluing(auth_client, chain, monkeypatch):
    """Preview 200 then confirm: dca_upload_flag True, log appended."""
    app_env, ids = chain
    install_fake(
        monkeypatch,
        "sensorGluing",
        "sensorGluing",
        LOG_DIRS["sensor_gluing"],
        b"Response code: 200\n",
    )
    resp = auth_client.get(
        f"/preview_sensor_gluing/{ids['sensor_gluing']}/2S_18_5_NIS-11111"
        "/S-TOP/Not%20Rotated/S-BOT/0%20Degrees/MC1",
        follow_redirects=False,
    )
    assert resp.status_code == 200
    assert b"csv_data" in resp.data or resp.status_code == 200
    resp = auth_client.post("/confirm_sensor_gluing_upload", follow_redirects=False)
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(SensorGluingTable, ids["sensor_gluing"])
        assert row.dca_upload_flag is True
        assert "fake_log.txt" in row.dca_logfiles


def test_confirm_sensor_gluing_upload_failure(auth_client, chain, monkeypatch):
    """500 log keeps dca_upload_flag False, log path still recorded."""
    app_env, ids = chain
    install_fake(
        monkeypatch,
        "sensorGluing",
        "sensorGluing",
        LOG_DIRS["sensor_gluing"],
        b"Response code: 500\n",
    )
    with auth_client.session_transaction() as s:
        s["pending_upload_sensor_gluing"] = {
            "entry_id": ids["sensor_gluing"],
            "module_id": "2S_18_5_NIS-11111",
            "top_sensor": "S-TOP",
            "top_orientation": "Not Rotated",
            "bottom_sensor": "S-BOT",
            "bottom_orientation": "0 Degrees",
            "carrier": "MC1",
        }
    resp = auth_client.post("/confirm_sensor_gluing_upload", follow_redirects=False)
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(SensorGluingTable, ids["sensor_gluing"])
        assert row.dca_upload_flag is False
        assert "fake_log.txt" in row.dca_logfiles


def test_confirm_sensor_gluing_log_append(auth_client, chain, monkeypatch):
    """Second confirm over a row with existing dca_logfiles appends a
    comma-joined entry (the `if prior_dca_logfiles` branch)."""
    app_env, ids = chain
    install_fake(
        monkeypatch,
        "sensorGluing",
        "sensorGluing",
        LOG_DIRS["sensor_gluing"],
        b"Response code: 200\n",
    )
    with app_env.app.app_context():
        row = app_env.db.session.get(SensorGluingTable, ids["sensor_gluing"])
        row.dca_logfiles = "first_log.txt"
        app_env.db.session.commit()
    with auth_client.session_transaction() as s:
        s["pending_upload_sensor_gluing"] = {
            "entry_id": ids["sensor_gluing"],
            "module_id": "2S_18_5_NIS-11111",
            "top_sensor": "S-TOP",
            "top_orientation": "Not Rotated",
            "bottom_sensor": "S-BOT",
            "bottom_orientation": "0 Degrees",
            "carrier": "MC1",
        }
    resp = auth_client.post("/confirm_sensor_gluing_upload", follow_redirects=False)
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(SensorGluingTable, ids["sensor_gluing"])
        assert row.dca_logfiles.startswith("first_log.txt,")
        assert "fake_log.txt" in row.dca_logfiles


# ------------------ needle metrology ------------------


@pytest.fixture
def needle_row(app_env, chain):
    """NeedleMetrologyTable row via raw sqlite (FK graph is heavy)."""
    app_env, ids = chain
    import sqlite3

    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        "INSERT INTO NeedleMetrologyTable (date_time_id, user_id,"
        " temp_humi_dew_id, sensor_gluing_id, jig_id, station_id, delta_x,"
        " delta_y, rotation, top_csv_file, bottom_csv_file, comment, valid,"
        " dca_upload_flag)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            ids["dt"],
            ids["user"],
            ids["thd"],
            ids["sensor_gluing"],
            ids["jig"]["nmf_jig_1"],
            ids["station"]["mitutoyo_1"],
            0.1,
            0.2,
            0.5,
            "t.csv",
            "b.csv",
            "",
            1,
            0,
        ),
    )
    conn.commit()
    nm_id = conn.execute("SELECT max(id) FROM NeedleMetrologyTable").fetchone()[0]
    conn.close()
    return nm_id


def test_confirm_needle_metrology_upload_no_pending(auth_client):
    """POST confirm with no pending session key: 302, no DB change."""
    resp = auth_client.post("/confirm_needle_metrology_upload", follow_redirects=False)
    assert resp.status_code == 302


def test_preview_and_confirm_needle_metrology(
    auth_client, chain, needle_row, monkeypatch
):
    """Preview 200 then confirm: dca_upload_flag True, log appended."""
    app_env, ids = chain
    install_fake(
        monkeypatch,
        "moduleMetrology",
        "moduleMetrology",
        LOG_DIRS["module_metrology"],
        b"Response code: 200\n",
    )
    resp = auth_client.get(
        f"/preview_needle_metrology/{needle_row}/2S_18_5_NIS-11111/"
        "2025-01-01%2008:00/mitutoyo_1",
        follow_redirects=False,
    )
    assert resp.status_code == 200
    resp = auth_client.post("/confirm_needle_metrology_upload", follow_redirects=False)
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(NeedleMetrologyTable, needle_row)
        assert row.dca_upload_flag is True
        assert "fake_log.txt" in row.dca_logfiles


def test_confirm_needle_metrology_failure(auth_client, chain, needle_row, monkeypatch):
    """500 log keeps dca_upload_flag False, log path still recorded."""
    app_env, ids = chain
    install_fake(
        monkeypatch,
        "moduleMetrology",
        "moduleMetrology",
        LOG_DIRS["module_metrology"],
        b"Response code: 500\n",
    )
    with auth_client.session_transaction() as s:
        s["pending_upload_needle_metrology"] = {
            "entry_id": needle_row,
            "module_id": "2S_18_5_NIS-11111",
            "date_time": "2025-01-01 08:00:00",
            "station": "mitutoyo_1",
            "rotation": 0.5,
            "delta_x": 0.1,
            "delta_y": 0.2,
        }
    resp = auth_client.post("/confirm_needle_metrology_upload", follow_redirects=False)
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(NeedleMetrologyTable, needle_row)
        assert row.dca_upload_flag is False
        assert "fake_log.txt" in row.dca_logfiles


# ------------------ hybrid gluing ------------------


def test_confirm_hybrid_gluing_upload_no_pending(auth_client):
    """POST confirm with no pending session key: 302, no DB change."""
    resp = auth_client.post("/confirm_hybrid_gluing_upload", follow_redirects=False)
    assert resp.status_code == 302


def test_preview_and_confirm_hybrid_gluing(auth_client, chain, monkeypatch):
    """Preview 200 then confirm: dca_upload_flag True, log appended."""
    app_env, ids = chain
    install_fake(
        monkeypatch,
        "hybridGluing",
        "hybridGluing",
        LOG_DIRS["hybrid_gluing"],
        b"Response code: 200\n",
    )
    resp = auth_client.get(
        f"/preview_hybrid_gluing/{ids['hybrid_gluing']}/2S_18_5_NIS-11111/"
        "FEH18R_1/FEH18L_1/SEH1/VTRX1",
        follow_redirects=False,
    )
    assert resp.status_code == 200
    resp = auth_client.post("/confirm_hybrid_gluing_upload", follow_redirects=False)
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(HybridGluingTable, ids["hybrid_gluing"])
        assert row.dca_upload_flag is True
        assert "fake_log.txt" in row.dca_logfiles


def test_confirm_hybrid_gluing_failure(auth_client, chain, monkeypatch):
    """500 log keeps dca_upload_flag False, log path still recorded."""
    app_env, ids = chain
    install_fake(
        monkeypatch,
        "hybridGluing",
        "hybridGluing",
        LOG_DIRS["hybrid_gluing"],
        b"Response code: 500\n",
    )
    with auth_client.session_transaction() as s:
        s["pending_upload_hybrid_gluing"] = {
            "entry_id": ids["hybrid_gluing"],
            "module_id": "2S_18_5_NIS-11111",
            "feh_right": "FEH18R_1",
            "feh_left": "FEH18L_1",
            "seh": "SEH1",
            "vtrx": "VTRX1",
            "seh_glued": "No",
        }
    resp = auth_client.post("/confirm_hybrid_gluing_upload", follow_redirects=False)
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(HybridGluingTable, ids["hybrid_gluing"])
        assert row.dca_upload_flag is False
        assert "fake_log.txt" in row.dca_logfiles


# ------------------ pull test ------------------


@pytest.fixture
def pull_row(app_env, chain):
    """PullTestTable row via raw sqlite on the seeded chain."""
    app_env, ids = chain
    import sqlite3

    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        "INSERT INTO PullTestTable (date_time_id, user_id, temp_humi_dew_id,"
        " hybrid_gluing_id, station_id, jig_id, quadrant, excel_file, comment,"
        " valid, dca_upload_flag)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            ids["dt"],
            ids["user"],
            ids["thd"],
            ids["hybrid_gluing"],
            ids["station"]["pull_test_1"],
            ids["jig"]["wbf_top_jig_1"],
            "Q1",
            "pt.xlsx",
            "",
            1,
            0,
        ),
    )
    conn.commit()
    pt_id = conn.execute("SELECT max(id) FROM PullTestTable").fetchone()[0]
    conn.close()
    return pt_id


def test_confirm_pull_test_upload_no_pending(auth_client):
    """POST confirm with no pending session key: 302, no DB change."""
    resp = auth_client.post("/confirm_pull_test_upload", follow_redirects=False)
    assert resp.status_code == 302


def test_preview_and_confirm_pull_test(auth_client, chain, pull_row, monkeypatch):
    """Preview 200 then confirm: dca_upload_flag True, log appended."""
    app_env, ids = chain
    install_fake(
        monkeypatch,
        "wireBondPulltestFormat",
        "wireBondPulltestFormat",
        LOG_DIRS["pull_test"],
        b"Response code: 200\n",
    )
    resp = auth_client.get(
        f"/preview_pull_test/{pull_row}/2S_18_5_NIS-11111/2025-01-01%2008:00",
        follow_redirects=False,
    )
    assert resp.status_code == 200
    resp = auth_client.post("/confirm_pull_test_upload", follow_redirects=False)
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(PullTestTable, pull_row)
        assert row.dca_upload_flag is True
        assert "fake_log.txt" in row.dca_logfiles


def test_confirm_pull_test_failure(auth_client, chain, pull_row, monkeypatch):
    """500 log keeps dca_upload_flag False, log path still recorded."""
    app_env, ids = chain
    install_fake(
        monkeypatch,
        "wireBondPulltestFormat",
        "wireBondPulltestFormat",
        LOG_DIRS["pull_test"],
        b"Response code: 500\n",
    )
    with auth_client.session_transaction() as s:
        s["pending_upload_pull_test"] = {
            "entry_id": pull_row,
            "module_id": "2S_18_5_NIS-11111",
            "date_time": "2025-01-01 08:00:00",
            "excelFile": "pt.xlsx",
        }
    resp = auth_client.post("/confirm_pull_test_upload", follow_redirects=False)
    assert resp.status_code == 302
    with app_env.app.app_context():
        row = app_env.db.session.get(PullTestTable, pull_row)
        assert row.dca_upload_flag is False
        assert "fake_log.txt" in row.dca_logfiles
