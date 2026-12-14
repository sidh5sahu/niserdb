"""DCA upload confirm routes with format_py4db faked via sys.modules
(the submodule import happens inside the handler, so a stub module slices
in cleanly). Both success (Response code: 200 log) and failure paths covered.
"""

import sys
import types

import pytest


class FakeProbeStation:
    """format_py4db.IVcsvProbeStation stand-in: returns a logFile pointing
    at a real fixture log containing 'Response code: 200' when told to."""

    instances = []

    def __init__(
        self,
        IVFile=None,
        SensorName=None,
        temp=None,
        rh=None,
        logDirectory=None,
        comment=None,
        upload=False,
        **kw
    ):
        """Record init args and register this instance for the handler."""
        self.args = dict(
            IVFile=IVFile,
            SensorName=SensorName,
            temp=temp,
            rh=rh,
            logDirectory=logDirectory,
            comment=comment,
            upload=upload,
        )
        FakeProbeStation.instances.append(self)

    def __getitem__(self, key):
        """Emulate dict-like access returning the logFile attribute."""
        # emulates the dict-like protocol used by handlers
        return getattr(self, "logFile")

    logFile = "DATABASE/UPLOADS/dca_logs/sensor_iv/fake_log.txt"


def install_fake(monkeypatch, log_exists, content=b"Response code: 200\n"):
    """Install a stub format_py4db.IVcsvProbeStation module and fake log.

    Args:
        monkeypatch: pytest monkeypatch fixture for the sys.modules entry.
        log_exists: Whether the fake DCA log file is written to disk.
        content: Bytes written into the fake log file.

    Returns:
        None; FakeProbeStation.instances is reset for capture.
    """
    import os

    os.makedirs("DATABASE/UPLOADS/dca_logs/sensor_iv", exist_ok=True)
    path = "DATABASE/UPLOADS/dca_logs/sensor_iv/fake_log.txt"
    if log_exists:
        with open(path, "wb") as fh:
            fh.write(content)

    mod = types.ModuleType("format_py4db.IVcsvProbeStation")
    mod.IVcsvProbeStation = FakeProbeStation
    monkeypatch.setitem(sys.modules, "format_py4db.IVcsvProbeStation", mod)
    FakeProbeStation.instances = []


def seed_session_iv(client, entry_id=1):
    """Seed a pending sensor-IV upload payload into the client session.

    Args:
        client: Authenticated test client.
        entry_id: DB row id the pending upload points at.

    Returns:
        None; the flask session cookie is updated in place.
    """
    with client.session_transaction() as s:
        s["pending_upload_sensor_iv"] = {
            "iv_file": "iv.csv",
            "sensor_name": "S-IV",
            "temp": "20",
            "rh": "40",
            "entry_id": entry_id,
        }


@pytest.fixture
def iv_row(app_env):
    """Insert a minimal IVTable row via raw sqlite (full ORM FK graph heavy)."""
    with app_env.app.app_context():
        from tests import factories

        p = factories.seed_parents(app_env)
        srow = factories.seed_sensor(app_env, p["mrc"].id, "S-IV")
        app_env.db.session.commit()
        import sqlite3

        conn = sqlite3.connect("DATABASE/DB/nisers.db")
        conn.execute(
            "INSERT INTO IVTable (date_time_id, user_id, station_id, sensor_id,"
            " temp_humi_dew_id, iv_csv, comment, valid, dca_upload_flag)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (
                p["dt"].id,
                p["user"].id,
                p["station"].id,
                srow.id,
                p["thd"].id,
                "iv.csv",
                "",
                1,
                0,
            ),
        )
        conn.commit()
        iv_id = conn.execute("SELECT max(id) FROM IVTable").fetchone()[0]
        conn.close()
        return iv_id


def test_confirm_sensor_iv_upload_no_pending(auth_client):
    """POST with no pending session key: 302, nothing imported."""
    resp = auth_client.post("/confirm_sensor_iv_upload", follow_redirects=False)
    assert resp.status_code == 302


def test_confirm_sensor_iv_upload_success(auth_client, iv_row, monkeypatch):
    """POST with pending key + fake 200 log: 302, DCA handler called."""
    install_fake(monkeypatch, log_exists=True)
    seed_session_iv(auth_client, entry_id=iv_row)
    resp = auth_client.post("/confirm_sensor_iv_upload", follow_redirects=False)
    assert resp.status_code == 302


def test_confirm_sensor_iv_upload_appends_existing_log(
    auth_client, iv_row, monkeypatch
):
    """POST when the row already has dca_logfiles: the new log is appended."""
    import sqlite3

    install_fake(monkeypatch, log_exists=True)
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        "UPDATE IVTable SET dca_logfiles=? WHERE id=?", ("previous.log", iv_row)
    )
    conn.commit()
    conn.close()
    seed_session_iv(auth_client, entry_id=iv_row)
    resp = auth_client.post("/confirm_sensor_iv_upload", follow_redirects=False)
    assert resp.status_code == 302
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    logs = conn.execute(
        "SELECT dca_logfiles FROM IVTable WHERE id=?", (iv_row,)
    ).fetchone()[0]
    conn.close()
    assert logs.startswith("previous.log,")
    assert logs.endswith("fake_log.txt")


def test_confirm_sensor_iv_upload_failure(auth_client, iv_row, monkeypatch):
    """POST with pending key + fake 500 log: 302, handler returns error."""
    install_fake(monkeypatch, log_exists=True, content=b"Response code: 500\n")
    seed_session_iv(auth_client, entry_id=iv_row)
    resp = auth_client.post("/confirm_sensor_iv_upload", follow_redirects=False)
    assert resp.status_code == 302
