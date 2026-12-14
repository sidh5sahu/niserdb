"""File-serving route tests: download, get_image, jsroot, sensor_qc_file,
latest skeleton file, resources_endpoints blueprint routes."""

import datetime
import os

import pytest

from tests import factories

DOWNLOAD_FOLDERS = [
    "material",
    "sensor_iv",
    "sensor_hv_isolation",
    "needle_metrology",
    "skeleton_test",
    "skeleton",
    "kapton_gluing",
    "hybrid_gluing",
    "sensor_gluing",
    "sensor_hv_tail_bonding",
    "sensor_hv_tail_encapsulation",
    "noise_test",
    "burnin",
    "pull_test",
    "wire_bonding",
    "module_encapsulation",
    "module_additional_comment",
    "sensor_hv_tail_pull_test",
]

DCA_LOG_FOLDERS = [
    "noise_test_dca_logs",
    "sensor_iv_dca_logs",
    "sensor_gluing_dca_logs",
    "module_metrology_dca_logs",
    "hybrid_gluing_dca_logs",
    "pull_test_dca_logs",
    "module_encapsulation_glue_height_dca_logs",
    "attribute_dca_logs",
    "detach_dca_logs",
    "status_dca_logs",
]

# folder route name -> on-disk upload subdirectory
FOLDER_DIR_MAP = {
    "material": "material_receiver_resources",
    "sensor_iv": "iv_form_resources",
    "sensor_hv_isolation": "hv_form_resources",
    "needle_metrology": "needle_metrology_resources",
    "skeleton_test": "skeleton_test_resources",
    "skeleton": "skeleton_test_resources",
    "kapton_gluing": "kapton_gluing_resources",
    "hybrid_gluing": "hybrid_gluing_resources",
    "sensor_gluing": "sensor_gluing_resources",
    "sensor_hv_tail_bonding": "sensor_hv_tail_bonding_resources",
    "sensor_hv_tail_encapsulation": "sensor_hv_tail_encapsulation_resources",
    "noise_test": "noise_test_resources",
    "burnin": "burnin_test_resources",
    "pull_test": "pull_test_resources",
    "wire_bonding": "wire_bonding_resources",
    "module_encapsulation": "module_encapsulation_resources",
    "module_additional_comment": "module_additional_comment_resources",
    "sensor_hv_tail_pull_test": "sensor_hv_tail_pull_test_resources",
    "noise_test_dca_logs": "dca_logs/noise_test",
    "sensor_iv_dca_logs": "dca_logs/sensor_iv",
    "sensor_gluing_dca_logs": "dca_logs/sensor_gluing",
    "module_metrology_dca_logs": "dca_logs/module_metrology",
    "hybrid_gluing_dca_logs": "dca_logs/hybrid_gluing",
    "pull_test_dca_logs": "dca_logs/pull_test",
    "module_encapsulation_glue_height_dca_logs": "dca_logs/update_attribute",
    "attribute_dca_logs": "dca_logs/update_attribute",
    "detach_dca_logs": "dca_logs/detach_part",
    "status_dca_logs": "dca_logs/update_attribute",
}

RESOURCE_ENDPOINTS = [
    "station_resources",
    "material_receiver_resources",
    "kapton_gluing_resources",
    "hv_form_resources",
    "iv_form_resources",
    "sensor_gluing_resources",
    "needle_metrology_resources",
    "skeleton_test_resources",
    "hybrid_gluing_resources",
    "module_encapsulation_resources",
    "bondwire_resources",
    "noise_test_resources",
    "burnin_test_resources",
]


def put_file(relpath, content=b"hello"):
    """Write bytes to DATABASE/UPLOADS/<relpath>, creating parent dirs.

    Args:
        relpath: upload-relative path of the file to create.
        content: bytes written to the file.
    """
    os.makedirs(os.path.dirname(f"DATABASE/UPLOADS/{relpath}"), exist_ok=True)
    with open(f"DATABASE/UPLOADS/{relpath}", "wb") as fh:
        fh.write(content)


@pytest.mark.parametrize("folder", DOWNLOAD_FOLDERS + DCA_LOG_FOLDERS)
def test_download_folder_file_found(app_env, client, folder):
    """serves a staged file with 200 and its bytes for every folder route."""
    sub = FOLDER_DIR_MAP[folder]
    put_file(f"{sub}/probe.txt")
    resp = client.get(f"/download_{folder}_file/probe.txt")
    assert resp.status_code == 200
    assert resp.data == b"hello"


def test_download_folder_file_missing(app_env, client):
    """returns 404 when the requested folder file does not exist."""
    resp = client.get("/download_material_file/does_not_exist.txt")
    assert resp.status_code == 404


def test_download_folder_invalid_name(app_env, client):
    """returns 404 for an unknown download folder route name."""
    resp = client.get("/download_bogus_folder_file/x.txt")
    assert resp.status_code == 404


def test_download_inline_param(app_env, client):
    """still serves the file with 200 when inline=1 is passed."""
    put_file("material_receiver_resources/inline.txt")
    resp = client.get("/download_material_file/inline.txt?inline=1")
    assert resp.status_code == 200


def test_download_generic(app_env, client):
    """generic /download/<path> serves a staged top-level uploads file."""
    put_file("top.txt")
    resp = client.get("/download/top.txt")
    assert resp.status_code == 200


def test_get_image(app_env, client):
    """get_image serves the raw staged image bytes with 200."""
    put_file("material_receiver_resources/pic.png", b"PNGDATA")
    resp = client.get("/get_image/pic.png")
    assert resp.status_code == 200
    assert resp.data == b"PNGDATA"


def test_jsroot_page(auth_client):
    """jsroot page renders with 200 for an authenticated client."""
    resp = auth_client.get("/jsroot/files/some.root")
    assert resp.status_code == 200


def test_sensor_qc_file(app_env, auth_client):
    """sensor_qc_file serves the staged plot bytes with 200 when authed."""
    put_file("sensor_qc_dca/plots/iv.png", b"IVPNG")
    resp = auth_client.get("/sensor_qc_file/plots/iv.png")
    assert resp.status_code == 200
    assert resp.data == b"IVPNG"


MODULE = "2S_18_5_NIS-11111"
SKELETON_URL = f"/get_latest_skeleton_file/{MODULE}"
MISSING_URL = f"{SKELETON_URL}/404.txt"
MISSING_BODY = f"No latest skeleton ROOT file for module {MODULE}."


def seed_skeleton_tests(app_env, rows):
    """Seed the full chain plus skeleton-test rows for its skeletons.

    Args:
        app_env: isolated app module fixture.
        rows: iterable of ``(working_datetime, root_file, valid,
            skeleton_key)``; ``skeleton_key`` names a seeded skeleton
            (``"skeleton"`` or ``"skeleton2"``).

    Returns:
        The ``seed_full_chain`` ids dict.
    """
    from database_tables import DateTimeTable, SkeletonTestTable

    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        for working_datetime, root_file, valid, skeleton_key in rows:
            date_time = DateTimeTable(working_datetime=working_datetime)
            app_env.db.session.add(date_time)
            app_env.db.session.flush()
            app_env.db.session.add(
                SkeletonTestTable(
                    gipht_version="1.0",
                    root_file=root_file,
                    valid=valid,
                    user_id=ids["user"],
                    date_time_id=date_time.id,
                    temp_humi_dew_id=ids["thd"],
                    skeleton_id=ids[skeleton_key],
                    station_id=ids["station"]["system_test_1"],
                )
            )
        app_env.db.session.commit()
        return ids


def test_latest_skeleton_file_redirects_to_stored_name(app_env, client):
    """302s to the stored skeleton ROOT name without a login redirect."""
    name = "Results_20990101_080000.000001.root"
    seed_skeleton_tests(
        app_env, [(datetime.datetime(2099, 1, 1, 8), name, True, "skeleton")]
    )
    put_file(f"skeleton_test_resources/{name}", b"ROOT")
    resp = client.get(SKELETON_URL)
    assert resp.status_code == 302
    assert resp.headers["Location"] == f"/download_skeleton_test_file/{name}"


def test_latest_skeleton_file_follows_redirect(app_env, client):
    """following the redirect downloads the file under its stored name."""
    name = "Results_20990101_080000.000001.root"
    seed_skeleton_tests(
        app_env, [(datetime.datetime(2099, 1, 1, 8), name, True, "skeleton")]
    )
    put_file(f"skeleton_test_resources/{name}", b"ROOT")
    resp = client.get(SKELETON_URL, follow_redirects=True)
    assert resp.status_code == 200
    assert resp.data == b"ROOT"
    assert resp.headers["Content-Disposition"] == f"attachment; filename={name}"


def test_latest_skeleton_file_serves_newest_test(app_env, client):
    """the newest skeleton-test datetime wins over an older one."""
    seed_skeleton_tests(
        app_env,
        [
            (datetime.datetime(2099, 1, 1, 8), "Results_old.root", True, "skeleton"),
            (datetime.datetime(2099, 1, 2, 8), "Results_new.root", True, "skeleton"),
        ],
    )
    put_file("skeleton_test_resources/Results_old.root", b"OLD")
    put_file("skeleton_test_resources/Results_new.root", b"NEW")
    resp = client.get(SKELETON_URL, follow_redirects=True)
    assert resp.status_code == 200
    assert resp.data == b"NEW"


def test_latest_skeleton_file_skips_invalid_rows(app_env, client):
    """a newer soft-deleted row is skipped in favour of an older valid one."""
    seed_skeleton_tests(
        app_env,
        [
            (datetime.datetime(2099, 1, 2, 8), "Results_bad.root", False, "skeleton"),
            (datetime.datetime(2099, 1, 1, 8), "Results_ok.root", True, "skeleton"),
        ],
    )
    put_file("skeleton_test_resources/Results_bad.root", b"BAD")
    put_file("skeleton_test_resources/Results_ok.root", b"OK")
    resp = client.get(SKELETON_URL, follow_redirects=True)
    assert resp.data == b"OK"


def test_latest_skeleton_file_skips_null_root_file(app_env, client):
    """a newer test row without a ROOT file is skipped."""
    seed_skeleton_tests(
        app_env,
        [
            (datetime.datetime(2099, 1, 2, 8), None, True, "skeleton"),
            (datetime.datetime(2099, 1, 1, 8), "Results_ok.root", True, "skeleton"),
        ],
    )
    put_file("skeleton_test_resources/Results_ok.root", b"OK")
    resp = client.get(SKELETON_URL, follow_redirects=True)
    assert resp.data == b"OK"


def test_latest_skeleton_file_without_root_file(app_env, client):
    """no stored ROOT file redirects to the 404.txt explanation."""
    seed_skeleton_tests(
        app_env, [(datetime.datetime(2099, 1, 1, 8), None, True, "skeleton")]
    )
    resp = client.get(SKELETON_URL)
    assert resp.status_code == 302
    assert resp.headers["Location"] == MISSING_URL
    resp = client.get(SKELETON_URL, follow_redirects=True)
    assert resp.status_code == 200
    assert resp.data == MISSING_BODY.encode()
    assert resp.mimetype == "text/plain"
    assert resp.headers["Content-Disposition"] == "attachment; filename=404.txt"


def test_latest_skeleton_file_unknown_module(app_env, client):
    """an unknown module redirects to the 404.txt explanation."""
    resp = client.get("/get_latest_skeleton_file/NOPE")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/get_latest_skeleton_file/NOPE/404.txt"
    resp = client.get("/get_latest_skeleton_file/NOPE", follow_redirects=True)
    assert resp.status_code == 200
    assert resp.data == b"No latest skeleton ROOT file for module NOPE."


def test_latest_skeleton_file_missing_on_disk(app_env, client):
    """a stored ROOT file absent from disk redirects to 404.txt."""
    seed_skeleton_tests(
        app_env, [(datetime.datetime(2099, 1, 1, 8), "gone.root", True, "skeleton")]
    )
    resp = client.get(SKELETON_URL, follow_redirects=True)
    assert resp.status_code == 200
    assert resp.data == MISSING_BODY.encode()


def test_latest_skeleton_file_uses_newest_gluing(app_env, client):
    """the newest hybrid gluing row selects which skeleton is searched."""
    from database_tables import DateTimeTable, HybridGluingTable

    ids = seed_skeleton_tests(
        app_env,
        [
            (
                datetime.datetime(2099, 2, 1, 8),
                "old_skeleton.root",
                True,
                "skeleton",
            ),
            (
                datetime.datetime(2099, 1, 3, 8),
                "new_skeleton.root",
                True,
                "skeleton2",
            ),
        ],
    )
    with app_env.app.app_context():
        date_time = DateTimeTable(working_datetime=datetime.datetime(2099, 1, 2, 8))
        app_env.db.session.add(date_time)
        app_env.db.session.flush()
        app_env.db.session.add(
            HybridGluingTable(
                module_id=MODULE,
                sensor_gluing_id=ids["sensor_gluing"],
                skeleton_id=ids["skeleton2"],
                glue_part_A_id=ids["glue"]["polytec_tc437_part_a"],
                glue_part_B_id=ids["glue"]["polytec_tc437_part_b"],
                glue_prepared_at=datetime.datetime(2099, 1, 2, 8, 0),
                station_id=ids["station"]["center_assembly_1"],
                jig_id=ids["jig"]["hgf_jig_1"],
                user_id=ids["user"],
                date_time_id=date_time.id,
                temp_humi_dew_id=ids["thd"],
            )
        )
        app_env.db.session.commit()
    put_file("skeleton_test_resources/old_skeleton.root", b"OLD")
    put_file("skeleton_test_resources/new_skeleton.root", b"NEW")
    resp = client.get(SKELETON_URL, follow_redirects=True)
    assert resp.status_code == 200
    assert resp.data == b"NEW"


@pytest.mark.parametrize("endpoint", RESOURCE_ENDPOINTS)
def test_resources_endpoint_found(app_env, auth_client, endpoint):
    """each resources endpoint serves a staged file with 200 and its bytes."""
    put_file(f"{endpoint}/res.bin", b"RES")
    resp = auth_client.get(f"/{endpoint}/res.bin")
    assert resp.status_code == 200
    assert resp.data == b"RES"


@pytest.mark.parametrize("endpoint", RESOURCE_ENDPOINTS)
def test_resources_endpoint_missing(app_env, auth_client, endpoint):
    """each resources endpoint returns 404 for a missing file."""
    resp = auth_client.get(f"/{endpoint}/no_such_file.bin")
    assert resp.status_code == 404
