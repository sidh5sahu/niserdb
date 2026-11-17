"""Stage 6.5: upload_visual_inspection_photo API, sync_local_database /
_sync_one_sensor (via /api/fetch-local-db), create_batch."""

import io
import os
from database_tables import IVCVQCTable, IVTable
from tests import factories

IV_UPLOAD_FOLDER = "DATABASE/UPLOADS/iv_form_resources/"
DCA_SENSOR_IVCVQC = "./DATABASE/UPLOADS/sensor_qc_dca/"


def png(name="photo.png"):
    """Build a minimal multipart image-file tuple for uploads.

    Args:
        name: filename to send in the multipart part.

    Returns:
        (stream, filename, mimetype) tuple of a tiny fake PNG.
    """
    return (io.BytesIO(b"\x89PNG\r\n\x1a\n"), name, "image/png")


def seed_ivcvqc(app_env, label="48252_002_2-S_MAIN0"):
    """IVCVQCTable + a valid IVTable row whose CSV exists on disk."""
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        sensor = factories.seed_sensor(app_env, p["mrc"].id, "S-MAIN0")
        app_env.db.session.commit()
        qc = IVCVQCTable(
            batch_id="B9001",
            sensor_label=label,
            received_time="2025-01-01",
            sensor_id=sensor.id,
            user_id=p["user"].id,
        )
        app_env.db.session.add(qc)
        app_env.db.session.flush()
        iv = IVTable(
            iv_csv=f"{qc.id}_iv.csv",
            comment="",
            valid=True,
            dca_upload_flag=False,
            date_time_id=p["dt"].id,
            user_id=p["user"].id,
            station_id=p["station"].id,
            sensor_id=sensor.id,
            temp_humi_dew_id=p["thd"].id,
        )
        app_env.db.session.add(iv)
        app_env.db.session.commit()
        os.makedirs(IV_UPLOAD_FOLDER, exist_ok=True)
        with open(os.path.join(IV_UPLOAD_FOLDER, iv.iv_csv), "w") as fh:
            fh.write("Time,VOLTS,CURRENT\n0,1.0,0.5\n0,2.0,1.5\n")
        return {"qc_id": qc.id, "sensor_id": sensor.id, "label": label}


# ------------------ upload_visual_inspection_photo ------------------


def test_visual_upload_missing_label(auth_client):
    """upload returns 400 when sensor_label is empty."""
    resp = auth_client.post(
        "/api/visual-inspection/upload",
        data={"sensor_label": "", "comments": "c"},
    )
    assert resp.status_code == 400


def test_visual_upload_no_files(auth_client):
    """upload returns 400 when no image files are sent."""
    resp = auth_client.post(
        "/api/visual-inspection/upload",
        data={"sensor_label": "48252_002_2-S_MAIN0", "comments": "c"},
    )
    assert resp.status_code == 400


def test_visual_upload_bad_extension(auth_client, app_env):
    """upload returns 400 when a file has a disallowed extension."""
    seed_ivcvqc(app_env)
    resp = auth_client.post(
        "/api/visual-inspection/upload",
        data={
            "sensor_label": "48252_002_2-S_MAIN0",
            "comments": "c",
            "images": (io.BytesIO(b"x"), "malware.exe", "application/x-exe"),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400


def test_visual_upload_unknown_label(auth_client, app_env):
    """upload returns 404 when the sensor label has no QC row."""
    seed_ivcvqc(app_env)
    resp = auth_client.post(
        "/api/visual-inspection/upload",
        data={
            "sensor_label": "NOT_A_SENSOR",
            "comments": "c",
            "images": png(),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 404


def test_visual_upload_db_query_error(auth_client, app_env, monkeypatch):
    """upload returns 500 when the QC-row query raises."""
    import app as app_module

    class Boom:
        def filter_by(self, *a, **kw):
            """Fluent stub: ignore the filter and stay chainable."""
            return self

        def first(self):
            """Raise to simulate a DB failure on the first row fetch."""
            raise RuntimeError("db boom")

    monkeypatch.setattr(app_module.IVCVQCTable, "query", Boom())
    resp = auth_client.post(
        "/api/visual-inspection/upload",
        data={
            "sensor_label": "48252_002_2-S_MAIN0",
            "comments": "c",
            "images": png(),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 500


def test_visual_upload_success_and_append(app_env, auth_client):
    """upload saves files and appends to sensor_visuals and comment."""
    info = seed_ivcvqc(app_env)
    resp = auth_client.post(
        "/api/visual-inspection/upload",
        data={
            "sensor_label": "48252_002_2-S_MAIN0",
            "comments": "first look",
            "images": [png("a.png"), png("b.png")],
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200
    with app_env.app.app_context():
        row = app_env.db.session.get(IVCVQCTable, info["qc_id"])
        assert row.sensor_visuals.count(",") >= 1
        assert "first look" in row.comment
    # second upload appends to both fields
    resp = auth_client.post(
        "/api/visual-inspection/upload",
        data={
            "sensor_label": "48252_002_2-S_MAIN0",
            "comments": "second look",
            "images": png("c.png"),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200
    with app_env.app.app_context():
        row = app_env.db.session.get(IVCVQCTable, info["qc_id"])
        names = row.sensor_visuals.split(",")
        assert len(names) == 3
        assert "second look" in row.comment
        assert "first look" in row.comment


def test_visual_upload_no_comments_skips_comment(app_env, auth_client):
    """upload without comments leaves the row's comment empty."""
    info = seed_ivcvqc(app_env, label="48252_002_2-S_MAIN1")
    resp = auth_client.post(
        "/api/visual-inspection/upload",
        data={
            "sensor_label": "48252_002_2-S_MAIN1",
            "images": png(),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200
    with app_env.app.app_context():
        row = app_env.db.session.get(IVCVQCTable, info["qc_id"])
        assert not row.comment


def test_visual_upload_commit_failure_cleans_files(app_env, auth_client, monkeypatch):
    """upload cleans saved files off disk when the DB commit fails."""
    seed_ivcvqc(app_env, label="48252_002_2-S_MAIN2")
    import app as app_module

    monkeypatch.setattr(
        app_module.db.session,
        "commit",
        lambda: (_ for _ in ()).throw(RuntimeError("disk full")),
    )
    resp = auth_client.post(
        "/api/visual-inspection/upload",
        data={
            "sensor_label": "48252_002_2-S_MAIN2",
            "comments": "c",
            "images": png(),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 500
    # saved files cleaned up
    files = os.listdir(DCA_SENSOR_IVCVQC)
    assert not [f for f in files if f.endswith(".png")]


# ------------------ sync_local_database ------------------


def test_fetch_local_db_success(auth_client, app_env):
    """fetch-local-db reports success with a processed count >= 1."""
    seed_ivcvqc(app_env)
    resp = auth_client.post("/api/fetch-local-db")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["count"] >= 1


def test_sync_writes_assembly_fields(app_env):
    """sync_local_database writes assembly_iv_csv and V_max, file on disk."""
    info = seed_ivcvqc(app_env)
    import app as app_module

    with app_env.app.app_context():
        result = app_module.sync_local_database()
    assert result["processed"] == 1
    assert result["skipped"] == 0
    with app_env.app.app_context():
        row = app_env.db.session.get(IVCVQCTable, info["qc_id"])
        assert row.assembly_iv_csv == f"{info['label']}_assembly.csv"
        assert row.assembly_V_max is not None
        assert os.path.isfile(os.path.join(DCA_SENSOR_IVCVQC, row.assembly_iv_csv))


def test_sync_skips_sensor_with_missing_csv(auth_client, app_env):
    """sync skips a sensor whose IV csv is missing, reporting the error."""
    seed_ivcvqc(app_env, label="BROKEN_1")
    # second sensor whose IV csv path doesn't exist on disk
    with app_env.app.app_context():
        s2 = factories.seed_sensor(app_env, 1, "S-BROK1")
        qc2 = IVCVQCTable(
            batch_id="B9002",
            sensor_label="BROKEN_1",
            received_time="2025-01-01",
            sensor_id=s2.id,
            user_id=1,
        )
        app_env.db.session.add(qc2)
        app_env.db.session.add(
            IVTable(
                iv_csv="missing.csv",
                comment="",
                valid=True,
                dca_upload_flag=False,
                date_time_id=1,
                user_id=1,
                station_id=1,
                sensor_id=s2.id,
                temp_humi_dew_id=1,
            )
        )
        app_env.db.session.commit()
    resp = auth_client.post("/api/fetch-local-db")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["count"] == 1
    assert data["skipped"] == 1
    assert data["errors"][0]["sensor_label"] == "BROKEN_1"
    assert "not found" in data["errors"][0]["reason"]


def test_fetch_local_db_error(auth_client, app_env, monkeypatch):
    """fetch-local-db returns 500 when sync_local_database raises."""
    import app as app_module

    monkeypatch.setattr(
        app_module,
        "sync_local_database",
        lambda: (_ for _ in ()).throw(RuntimeError("sync boom")),
    )
    resp = auth_client.post("/api/fetch-local-db")
    assert resp.status_code == 500


# ------------------ create_batch ------------------


def test_create_batch_missing_id(auth_client):
    """create_batch returns 400 for a blank batch_number."""
    resp = auth_client.post("/create_batch", json={"batch_number": "  "})
    assert resp.status_code == 400


def test_create_batch_already_exists(auth_client, app_env):
    """create_batch returns 409 already_exists for a known batch."""
    with app_env.app.app_context():
        p = factories.seed_parents(app_env)
        sensor = factories.seed_sensor(app_env, p["mrc"].id, "S-CB")
        app_env.db.session.add(
            IVCVQCTable(
                batch_id="B42",
                sensor_label="S-CB",
                sensor_id=sensor.id,
                user_id=p["user"].id,
            )
        )
        app_env.db.session.commit()
    resp = auth_client.post("/create_batch", json={"batch_number": "B42"})
    assert resp.status_code == 409
    assert resp.get_json()["already_exists"] is True


def test_create_batch_success(auth_client, app_env, monkeypatch):
    """create_batch with a fresh batch succeeds with mocked DCA calls."""
    import app as app_module

    with app_env.app.app_context():
        factories.seed_parents(app_env)

    def fake_process_batch(rh, batch_id, save_folder_dir):
        """Stubbed process_batch that returns an empty results dict."""
        return {}

    monkeypatch.setattr(app_module, "login_dca", lambda: object())
    monkeypatch.setattr(app_module, "process_batch", fake_process_batch)
    monkeypatch.setattr(app_module, "save_batch_results_to_db", lambda result: None)
    resp = auth_client.post("/create_batch", json={"batch_number": "B43"})
    assert resp.status_code == 200
    assert resp.get_json()["success"] is True


def test_create_batch_processing_error(auth_client, app_env, monkeypatch):
    """create_batch returns 500 when process_batch raises."""
    import app as app_module

    def boom(rh, batch_id, save_folder_dir):
        """Stubbed process_batch that raises to simulate resthub failure."""
        raise RuntimeError("resthub down")

    monkeypatch.setattr(app_module, "login_dca", lambda: object())
    monkeypatch.setattr(app_module, "process_batch", boom)
    resp = auth_client.post("/create_batch", json={"batch_number": "B44"})
    assert resp.status_code == 500
