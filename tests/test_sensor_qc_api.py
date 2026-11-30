"""Route tests for the /api/sensor_qc/* endpoints and the dashboard."""

import io
import os
import sys
import types
import zipfile

import app as app_module
from database_tables import IVCVQCTable, IVTable, SensorTable
from tests import factories
from utilities import sensor_qc_helpers as h

DCA_DIR = h.DCA_SENSOR_IVCVQC


def _write_csv(name, rows=((-1.0, -0.5), (-2.0, -1.5))):
    os.makedirs(DCA_DIR, exist_ok=True)
    path = os.path.join(DCA_DIR, name)
    with open(path, "w") as fh:
        fh.write("VOLTS,CURRNT_NAMP\n")
        for v, i in rows:
            fh.write(f"{v},{i}\n")
    return path


def _png(name):
    os.makedirs(DCA_DIR, exist_ok=True)
    path = os.path.join(DCA_DIR, name)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n")
    return path


def _seed(
    app_env,
    batch="B1",
    with_iv=True,
    iv_csv="iv.csv",
    iv_uploaded=False,
    iv_valid=True,
    status=None,
):
    ids = factories.seed_full_chain(app_env)
    sensor = app_env.db.session.get(SensorTable, ids["sensor_top"])
    sensor.status = status
    qc = IVCVQCTable(
        batch_id=batch,
        sensor_label="S1",
        sensor_id=sensor.id,
        user_id=ids["user"],
        assembly_V_max=800,
        assembly_I_max=3.5,
    )
    app_env.db.session.add(qc)
    app_env.db.session.flush()
    iv = None
    if with_iv:
        iv = IVTable(
            iv_csv=iv_csv,
            comment="",
            valid=iv_valid,
            dca_upload_flag=iv_uploaded,
            date_time_id=ids["dt"],
            user_id=ids["user"],
            station_id=ids["station"]["mitutoyo_1"],
            sensor_id=sensor.id,
            temp_humi_dew_id=ids["thd"],
        )
        app_env.db.session.add(iv)
    app_env.db.session.commit()
    return ids, qc, iv, sensor


def _extra_iv(app_env, ids, sensor_pk, name="iv2.csv"):
    row = IVTable(
        iv_csv=name,
        comment="",
        valid=True,
        dca_upload_flag=False,
        date_time_id=ids["dt"],
        user_id=ids["user"],
        station_id=ids["station"]["mitutoyo_1"],
        sensor_id=sensor_pk,
        temp_humi_dew_id=ids["thd"],
    )
    app_env.db.session.add(row)
    app_env.db.session.commit()
    return row


def _url(qc_id, suffix):
    return f"/api/sensor_qc/sensor/{qc_id}/{suffix}"


# ------------------ iv_curves ------------------


def test_iv_curves_empty_and_invalid(auth_client):
    assert auth_client.post("/api/sensor_qc/iv_curves", json={}).json == {"curves": []}
    resp = auth_client.post("/api/sensor_qc/iv_curves", json={"ids": ["x"]})
    assert resp.json == {"curves": []}


def test_iv_curves_sources(app_env, auth_client):
    _, qc, _, _ = _seed(app_env)
    _write_csv("niser.csv")
    _write_csv("vqc.csv")
    _write_csv("sqc.csv")
    qc.assembly_iv_csv = "niser.csv"
    qc.vqc_csv_path = "vqc.csv"
    qc.sqc_csv_path = "sqc.csv"
    app_env.db.session.commit()

    for source in ("niser", "vqc", "sqc", None):
        body = {"ids": [qc.id]}
        if source:
            body["source"] = source
        curve = auth_client.post("/api/sensor_qc/iv_curves", json=body).json["curves"][
            0
        ]
        assert curve["id"] == qc.id
        assert curve["x"] == [-2.0, -1.0]
        assert curve["y"] == [-1.5, -0.5]


def test_iv_curves_missing_csv_omitted(app_env, auth_client):
    _, qc, _, _ = _seed(app_env)
    qc.assembly_iv_csv = "missing.csv"
    app_env.db.session.commit()
    resp = auth_client.post("/api/sensor_qc/iv_curves", json={"ids": [qc.id]})
    assert resp.json == {"curves": []}


# ------------------ plots_zip ------------------


def test_plots_zip_no_files(app_env, auth_client):
    _, qc, _, _ = _seed(app_env)
    resp = auth_client.post("/api/sensor_qc/plots_zip", json={"ids": [qc.id]})
    assert resp.status_code == 404
    assert resp.json["success"] is False


def test_plots_zip_iv_only(app_env, auth_client):
    _, qc, _, _ = _seed(app_env)
    _png("iv.png")
    _png("cv.png")
    qc.iv_plot_path = "iv.png"
    qc.cv_plots_path = "cv.png"
    app_env.db.session.commit()

    resp = auth_client.post(
        "/api/sensor_qc/plots_zip", json={"ids": [qc.id], "kinds": ["iv"]}
    )
    assert resp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(resp.data)) as zf:
        assert zf.namelist() == [f"{qc.batch_id}/iv.png"]


def test_plots_zip_skips_unsafe_and_missing(app_env, auth_client):
    _, qc, _, _ = _seed(app_env)
    qc.iv_plot_path = None
    qc.cv_plots_path = "../escape.png"
    app_env.db.session.commit()
    resp = auth_client.post("/api/sensor_qc/plots_zip", json={"ids": [qc.id]})
    assert resp.status_code == 404


def test_plots_zip_default_kinds(app_env, auth_client):
    _, qc, _, _ = _seed(app_env)
    _png("iv.png")
    _png("cv.png")
    qc.iv_plot_path = "iv.png"
    qc.cv_plots_path = "cv.png"
    app_env.db.session.commit()
    resp = auth_client.post("/api/sensor_qc/plots_zip", json={"ids": [qc.id]})
    assert resp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(resp.data)) as zf:
        assert set(zf.namelist()) == {
            f"{qc.batch_id}/iv.png",
            f"{qc.batch_id}/cv.png",
        }


# ------------------ context / iv_all ------------------


def test_sensor_context(app_env, auth_client):
    _, qc, _, sensor = _seed(app_env, status="Good")
    assert auth_client.get(_url(99999, "context")).status_code == 404
    resp = auth_client.get(_url(qc.id, "context"))
    assert resp.status_code == 200
    body = resp.json
    assert body["sensor_name"] == sensor.sensor_id
    assert body["status"] == "Good"
    assert body["iv_tests"][0]["id"]
    assert body["row"]["id"] == qc.id


def test_sensor_iv_all_png(app_env, auth_client):
    _, qc, _, _ = _seed(app_env)
    assert auth_client.get(_url(99999, "iv_all.png")).status_code == 404

    resp = auth_client.get(_url(qc.id, "iv_all.png"))
    assert resp.status_code == 200
    assert resp.mimetype == "image/png"
    assert resp.headers["Cache-Control"] == "no-store"
    assert resp.data.startswith(b"\x89PNG")


def test_sensor_iv_all_png_with_ivs(app_env, auth_client):
    _, qc, _, _ = _seed(app_env)
    _write_csv("iv.csv")
    resp = auth_client.get(_url(qc.id, "iv_all.png"))
    assert resp.status_code == 200
    assert resp.data.startswith(b"\x89PNG")


# ------------------ dca_preview ------------------


def _stub_probe(monkeypatch, factory):
    mod = types.ModuleType("format_py4db.IVcsvProbeStation")
    mod.IVcsvProbeStation = factory
    monkeypatch.setitem(sys.modules, "format_py4db.IVcsvProbeStation", mod)


def test_dca_preview_errors(app_env, auth_client, monkeypatch):
    _, qc, _, _ = _seed(app_env, with_iv=False)
    _stub_probe(monkeypatch, lambda **kwargs: {"csvFile": "unused.csv"})
    assert auth_client.post(_url(99999, "dca_preview"), json={}).status_code == 404
    resp = auth_client.post(_url(qc.id, "dca_preview"), json={})
    assert resp.json["success"] is False
    assert resp.json["blocked"] is True


def test_dca_preview_success(app_env, auth_client, monkeypatch):
    _, qc, _, _ = _seed(app_env)
    csv_file = os.path.join(app_env.app.root_path, "dca_preview.csv")
    with open(csv_file, "w") as fh:
        fh.write("Device,Voltage\n1,-800\n")

    _stub_probe(monkeypatch, lambda **kwargs: {"csvFile": csv_file})
    resp = auth_client.post(_url(qc.id, "dca_preview"), json={})
    assert resp.status_code == 200
    assert resp.json["success"] is True
    assert resp.json["csv_data"].startswith("Device,Voltage")


def test_dca_preview_build_error(app_env, auth_client, monkeypatch):
    _, qc, _, _ = _seed(app_env)

    def boom(**kwargs):
        raise RuntimeError("probe down")

    _stub_probe(monkeypatch, boom)
    resp = auth_client.post(_url(qc.id, "dca_preview"), json={})
    assert resp.json["success"] is False
    assert "Could not build the DCA file" in resp.json["error"]


# ------------------ dca_upload ------------------


def test_dca_upload_errors(app_env, auth_client):
    _, qc, _, _ = _seed(app_env, with_iv=False)
    assert auth_client.post(_url(99999, "dca_upload"), json={}).status_code == 404
    assert auth_client.post(_url(qc.id, "dca_upload"), json={}).json["error"] == (
        "No valid NISER IV test."
    )


def test_dca_upload_stale_iv_id(app_env, auth_client):
    _, qc, iv, _ = _seed(app_env)
    missing = auth_client.post(_url(qc.id, "dca_upload"), json={}).json
    assert missing["success"] is False
    assert missing["error"] == (
        "The latest IV test changed since the preview. Reload and retry."
    )
    stale = auth_client.post(_url(qc.id, "dca_upload"), json={"iv_id": iv.id + 50})
    assert stale.json["success"] is False
    assert stale.json["error"] == missing["error"]


def test_dca_upload_raises(app_env, auth_client, monkeypatch):
    _, qc, iv, _ = _seed(app_env)

    def boom(**kwargs):
        raise RuntimeError("network down")

    monkeypatch.setattr(app_module, "upload_sensor_iv_to_dca", boom)
    resp = auth_client.post(_url(qc.id, "dca_upload"), json={"iv_id": iv.id})
    assert resp.json["success"] is False
    assert "DCA upload error" in resp.json["error"]


def test_dca_upload_ok_and_rejected(app_env, auth_client, monkeypatch):
    _, qc, iv, _ = _seed(app_env)

    monkeypatch.setattr(
        app_module,
        "upload_sensor_iv_to_dca",
        lambda **kwargs: (True, "ok.log"),
    )
    ok = auth_client.post(_url(qc.id, "dca_upload"), json={"iv_id": iv.id}).json
    assert ok["success"] is True
    assert ok["row"]["id"] == qc.id

    monkeypatch.setattr(
        app_module,
        "upload_sensor_iv_to_dca",
        lambda **kwargs: (False, "bad.log"),
    )
    bad = auth_client.post(_url(qc.id, "dca_upload"), json={"iv_id": iv.id}).json
    assert bad["success"] is False
    assert "DCA did not accept" in bad["error"]


def test_dca_preview_uses_latest_with_older_duplicate(
    app_env, auth_client, monkeypatch
):
    ids, qc, _, sensor = _seed(app_env, iv_uploaded=True, iv_csv="older.csv")
    latest = _extra_iv(app_env, ids, sensor.id, name="latest.csv")
    app_env.db.session.commit()
    csv_file = os.path.join(app_env.app.root_path, "dca_preview.csv")
    with open(csv_file, "w") as fh:
        fh.write("Device,Voltage\n1,-800\n")
    seen = {}

    def probe(**kwargs):
        seen.update(kwargs)
        return {"csvFile": csv_file}

    _stub_probe(monkeypatch, probe)
    resp = auth_client.post(_url(qc.id, "dca_preview"), json={})
    assert resp.json["success"] is True
    assert resp.json["iv_id"] == latest.id
    assert seen["IVFile"].endswith("latest.csv")


def test_dca_upload_uses_latest_with_older_duplicate(app_env, auth_client, monkeypatch):
    ids, qc, _, sensor = _seed(app_env, iv_uploaded=True, iv_csv="older.csv")
    latest = _extra_iv(app_env, ids, sensor.id, name="latest.csv")
    app_env.db.session.commit()
    calls = []

    def fake_upload(**kwargs):
        calls.append(kwargs)
        return True, "ok.log"

    monkeypatch.setattr(app_module, "upload_sensor_iv_to_dca", fake_upload)
    resp = auth_client.post(_url(qc.id, "dca_upload"), json={"iv_id": latest.id})
    assert resp.json["success"] is True
    assert calls[0]["entry_id"] == latest.id
    assert calls[0]["iv_file"].endswith("latest.csv")


def test_dca_upload_latest_already_uploaded(app_env, auth_client):
    _, qc, iv, _ = _seed(app_env, iv_uploaded=True)
    resp = auth_client.post(_url(qc.id, "dca_upload"), json={"iv_id": iv.id})
    assert resp.json["success"] is False
    assert resp.json["error"] == (f"The latest IV #{iv.id} is already uploaded to DCA.")


# ------------------ invalidate_iv ------------------


def test_invalidate_iv_errors(app_env, auth_client):
    _, qc, _, _ = _seed(app_env)
    assert auth_client.post(_url(99999, "invalidate_iv"), json={}).status_code == 404
    assert (
        auth_client.post(_url(qc.id, "invalidate_iv"), json={"iv_ids": ["x"]}).json[
            "error"
        ]
        == "No valid IV test of this sensor was chosen."
    )
    assert (
        auth_client.post(_url(qc.id, "invalidate_iv"), json={"iv_ids": [9999]}).json[
            "error"
        ]
        == "No valid IV test of this sensor was chosen."
    )


def test_invalidate_iv_success(app_env, auth_client, monkeypatch):
    ids, qc, iv1, _ = _seed(app_env)
    iv2 = _extra_iv(app_env, ids, iv1.sensor_id)
    synced = []
    monkeypatch.setattr(
        app_module, "_sync_one_sensor", lambda row: synced.append(row.id)
    )
    resp = auth_client.post(_url(qc.id, "invalidate_iv"), json={"iv_ids": [iv1.id]})
    assert resp.json["success"] is True
    assert resp.json["invalidated"] == [iv1.id]
    assert resp.json["resync"] == "ok"
    assert synced == [qc.id]
    assert iv2.id not in resp.json["invalidated"]


def test_invalidate_last_iv_clears_assembly(app_env, auth_client):
    _, qc, iv, _ = _seed(app_env)
    _png("plot.png")
    qc.iv_plot_path = "plot.png"
    app_env.db.session.commit()
    resp = auth_client.post(_url(qc.id, "invalidate_iv"), json={"iv_ids": [iv.id]})
    assert resp.json["success"] is True
    app_env.db.session.refresh(qc)
    assert qc.assembly_iv_csv is None
    assert qc.assembly_V_max is None
    assert qc.assembly_I_max is None


def test_invalidate_last_iv_without_plot(app_env, auth_client):
    _, qc, iv, _ = _seed(app_env)
    resp = auth_client.post(_url(qc.id, "invalidate_iv"), json={"iv_ids": [iv.id]})
    assert resp.json["success"] is True


def test_invalidate_iv_first_error(app_env, auth_client, monkeypatch):
    _, qc, iv, _ = _seed(app_env)

    def boom(*args, **kwargs):
        raise RuntimeError("lineage down")

    monkeypatch.setattr(app_module, "propagate_parent_lineage", boom)
    resp = auth_client.post(_url(qc.id, "invalidate_iv"), json={"iv_ids": [iv.id]})
    assert resp.json["success"] is False
    assert "Could not invalidate" in resp.json["error"]


def test_invalidate_iv_elog_error(app_env, auth_client, monkeypatch):
    ids, qc, iv1, _ = _seed(app_env)
    iv2 = _extra_iv(app_env, ids, iv1.sensor_id)

    calls = {"n": 0}

    def flaky(**kwargs):
        calls["n"] += 1
        if calls["n"] > 1:
            raise RuntimeError("elog down")

    monkeypatch.setattr(app_module, "save_elog_to_db", flaky)
    resp = auth_client.post(
        _url(qc.id, "invalidate_iv"), json={"iv_ids": [iv1.id, iv2.id]}
    )
    assert resp.json["success"] is False
    assert "was invalidated, but writing the elog failed" in resp.json["error"]


def test_invalidate_iv_resync_error(app_env, auth_client, monkeypatch):
    ids, qc, iv1, _ = _seed(app_env)
    _extra_iv(app_env, ids, iv1.sensor_id)

    def boom(row):
        raise RuntimeError("sync down")

    monkeypatch.setattr(app_module, "_sync_one_sensor", boom)
    resp = auth_client.post(_url(qc.id, "invalidate_iv"), json={"iv_ids": [iv1.id]})
    assert resp.json["success"] is True
    assert resp.json["resync"].startswith("Invalidated, but")


# ------------------ set_status ------------------


def test_set_status_errors(app_env, auth_client):
    _, qc, _, _ = _seed(app_env, status="Good")
    assert auth_client.post(_url(99999, "set_status"), json={}).status_code == 404
    bad = auth_client.post(_url(qc.id, "set_status"), json={"status": "Nope"})
    assert bad.status_code == 400
    same = auth_client.post(_url(qc.id, "set_status"), json={"status": "Good"})
    assert same.json["success"] is False
    assert "already" in same.json["error"]


def test_set_status_commit_error(app_env, auth_client, monkeypatch):
    _, qc, _, _ = _seed(app_env)

    def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr(app_env.db.session, "commit", boom)
    resp = auth_client.post(_url(qc.id, "set_status"), json={"status": "Good"})
    assert resp.json["success"] is False
    assert "Error updating status" in resp.json["error"]


def test_set_status_elog_error(app_env, auth_client, monkeypatch):
    _, qc, _, _ = _seed(app_env)

    def boom(**kwargs):
        raise RuntimeError("elog down")

    monkeypatch.setattr(app_module, "save_elog_to_db", boom)
    resp = auth_client.post(_url(qc.id, "set_status"), json={"status": "Good"})
    assert resp.json["success"] is False
    assert "writing the elog failed" in resp.json["error"]


def test_set_status_dca_error(app_env, auth_client, monkeypatch):
    _, qc, _, _ = _seed(app_env)

    def boom(**kwargs):
        raise RuntimeError("dca down")

    monkeypatch.setattr(app_module, "attribute_dca_upload", boom)
    resp = auth_client.post(_url(qc.id, "set_status"), json={"status": "Good"})
    assert resp.json["success"] is True
    assert resp.json["dca_error"] == "dca down"


def test_set_status_success(app_env, auth_client, monkeypatch):
    _, qc, _, sensor = _seed(app_env)

    def mark(**kwargs):
        row = app_env.db.session.get(SensorTable, sensor.id)
        row.status_dca_upload_flag = True
        app_env.db.session.commit()

    monkeypatch.setattr(app_module, "attribute_dca_upload", mark)
    resp = auth_client.post(
        _url(qc.id, "set_status"), json={"status": "Good", "comment": "fine"}
    )
    body = resp.json
    assert body["success"] is True
    assert body["dca_uploaded"] is True
    app_env.db.session.refresh(sensor)
    assert sensor.status == "Good"
    assert sensor.comment == "fine"
    assert "Good at" in sensor.status_history


# ------------------ dashboard ------------------


def test_dashboard_with_data(app_env, auth_client):
    _seed(app_env)
    resp = auth_client.get("/sensor_qc_dashboard")
    assert resp.status_code == 200
