"""File-serving route tests: download, get_image, jsroot, sensor_qc_file,
resources_endpoints blueprint routes."""

import os

import pytest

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
