"""Second wave of create_dict_using_forms tests: remaining dict builders."""

import io
import os
from datetime import datetime
from types import SimpleNamespace as NS

import pytest
import yaml
from werkzeug.datastructures import FileStorage

import utilities.create_dict_using_forms as cdf


def f(name, content=b"data"):
    """Return a FileStorage wrapping ``content`` under filename ``name``."""
    return FileStorage(stream=io.BytesIO(content), filename=name)


def A(value):
    """Return a form-field-like object exposing ``.data``."""
    return NS(data=value)


def saved(sub, name):
    """Return True if truthy ``name`` exists under DATABASE/UPLOADS/<sub>."""
    return name and os.path.exists(os.path.join("DATABASE/UPLOADS", sub, name))


def write_arduino_yml(folder="noise_test_resources"):
    """Save an arduino env yml via the module's own conventions and return path."""
    payload = [
        {
            "Timestamp": "2025-06-01 12:34:56",
            "humidity": "50.0",
            "temperature": "21.0",
            "dewpoint": "10.0",
        }
    ]
    os.makedirs(f"DATABASE/UPLOADS/{folder}", exist_ok=True)
    p = f"DATABASE/UPLOADS/{folder}/env_test.yml"
    with open(p, "w") as fh:
        yaml.safe_dump(payload, fh)
    return "env_test.yml"


# ------------------ needle metrology (form + cli) ------------------


def nm_form():
    """Form namespace for the needle-metrology builder tests."""
    return NS(
        temp=A("20"),
        humidity=A("40"),
        working_datetime=A(datetime(2025, 7, 1, 5, 6)),
        module_id=A("M1"),
        station_id=A("3"),
        jig_id=A("J1"),
        delta_x=A("0.1"),
        delta_y=A("0.2"),
        rotation=A("0.3"),
        top_csv_file=A(f("top.csv")),
        bottom_csv_file=A(f("bot.csv")),
        files=NS(data=[f("nm.png")]),
        comment=A("c"),
    )


def test_get_dict_needle_metrology(app_env):
    """Builds needle-metrology dict with stamped csv filenames and saved files."""
    d = cdf.get_dict_needle_metrology(nm_form())
    assert d["module_id"] == "M1"
    assert d["station_id"] == 3
    assert d["top_csv_file"].startswith("top_") and d["top_csv_file"].endswith(".csv")
    assert d["bottom_csv_file"].startswith("bot_")
    assert saved("needle_metrology_resources", d["top_csv_file"])


@pytest.fixture
def nm_lookup(app_env, monkeypatch):
    """Monkeypatched module/station/jig id lookups inside a request context."""
    monkeypatch.setattr(
        cdf, "get_module_id", lambda mid, editor: 77 if mid == "M1" else None
    )
    monkeypatch.setattr(
        cdf, "get_station_id", lambda sn, editor: 7 if sn == "3" else None
    )
    monkeypatch.setattr(
        cdf, "get_jig_id", lambda jid, editor: 9 if jid == "J1" else None
    )
    from flask import Flask

    with Flask(__name__).test_request_context():
        yield


def test_get_dict_needle_metrology_cli_valid(app_env, nm_lookup):
    """CLI needle-metrology dict resolves module/station/jig ids and keeps csv names."""
    d = cdf.get_dict_needle_metrology_cli(nm_form())
    assert d["module_id"] == 77
    assert d["station_id"] == 7
    assert d["jig_id"] == 9
    assert d["top_csv_file"]


def test_get_dict_needle_metrology_cli_invalid_module(app_env, nm_lookup, monkeypatch):
    """CLI needle-metrology dict raises ValueError on an unknown module id."""
    monkeypatch.setattr(cdf, "get_module_id", lambda mid, editor: None)
    with pytest.raises(ValueError, match="module_id"):
        cdf.get_dict_needle_metrology_cli(nm_form())


def test_get_module_id_lookup_paths(app_env, monkeypatch):
    """get_module_id resolves db id, None for missing name or wrong editor."""
    # fetch_tuples is the seam; a real DB graph for SensorGluingTable is huge.
    monkeypatch.setattr(
        cdf,
        "fetch_tuples",
        lambda *a, **k: [("", "---"), (77, "2S_18_5_NIS-11111")],
    )
    with app_env.app.test_request_context():
        assert cdf.get_module_id("2S_18_5_NIS-11111", "needle metrology") == 77
        assert cdf.get_module_id("nope", "needle metrology") is None
        assert cdf.get_module_id("x", "wrong editor") is None


def test_get_jig_id_lookup_paths(app_env, monkeypatch):
    """get_jig_id resolves db id, None for missing name or wrong editor."""
    monkeypatch.setattr(
        cdf,
        "fetch_tuples",
        lambda *a, **k: [("", "---"), (9, "nmf_jig_1")],
    )
    with app_env.app.test_request_context():
        assert cdf.get_jig_id("nmf_jig_1", "needle metrology") == 9
        assert cdf.get_jig_id("nope", "needle metrology") is None
        assert cdf.get_jig_id("x", "unknown editor") is None


# ------------------ skeleton form data ------------------


def skel_form():
    """Form namespace for the skeleton-builder tests."""
    return NS(
        temp=A("20"),
        humidity=A("40"),
        working_datetime=A(datetime(2025, 8, 1, 1, 1)),
        ground_balancer_id=NS(data="1", choices=[(1, "GB001")]),
        feh_R_id=NS(data="2", choices=[(2, "FEH_001_R")]),
        feh_L_id=NS(data="3", choices=[(3, "FEH_001_L")]),
        seh_id=A("SEH"),
        vtrx_id=A("VTRX"),
        carrier_id=A("C"),
        bending_tool_seh_id=A("BT1"),
        bending_tool_gb_id=A("BT2"),
        files=NS(data=[f("sk.txt")]),
        comment=A("c"),
    )


def test_get_skeleton_form_data(app_env):
    """Builds skeleton dict composing skeleton_id from GB/FEH choices and saves files."""
    d = cdf.get_skeleton_form_data(skel_form())
    # skeleton_id = gb + "_FEHR" + fehR[-3:] + "_FEHL" + fehL[-3:]
    assert d["skeleton_id"] == "GB001_FEHR1_R_FEHL1_L"
    assert saved("skeleton_test_resources", d["files"])


def test_get_skeleton_id_lookup(app_env, monkeypatch):
    """get_skeleton_id resolves db id for a fetched skeleton, None for unknown."""
    monkeypatch.setattr(cdf, "fetch_available_ids", lambda *a, **k: [1, 2])
    monkeypatch.setattr(
        cdf,
        "fetch_tuples",
        lambda *a, **k: [("", "---"), (55, "SK1")],
    )
    assert cdf.get_skeleton_id("SK1") == 55
    assert cdf.get_skeleton_id("nope") is None


def test_get_skeleton_test_form_data_cli(app_env, monkeypatch):
    """CLI skeleton dict resolves ids and reads env values from the arduino yml."""
    # save_single_file is patched to pass through filenames; the arduino
    # yml must therefore exist at the pass-through location.
    os.makedirs("DATABASE/UPLOADS/skeleton_test_resources", exist_ok=True)
    payload = [
        {
            "Timestamp": "2025-06-01 12:34:56",
            "humidity": "50.0",
            "temperature": "21.0",
            "dewpoint": "10.0",
        }
    ]
    with open("DATABASE/UPLOADS/skeleton_test_resources/arduino.yml", "w") as fh:
        yaml.safe_dump(payload, fh)
    monkeypatch.setattr(
        cdf, "get_skeleton_id", lambda sid: 55 if sid == "SK1" else None
    )
    monkeypatch.setattr(
        cdf, "get_station_id", lambda sn, editor: 7 if sn == "3" else None
    )
    form = NS(
        arduino_yml_file=A(f("arduino.yml")),
        lv_yml_file=A(f("lv.yml")),
        root_file=A(f("res.root")),
        files=NS(data=[f("s.png")]),
        skeleton_id=A("SK1"),
        station_id=A("3"),
        gipht_version=A("v1"),
        comment=A("c"),
    )
    # Patch save_single_file to return deterministic names
    monkeypatch.setattr(
        cdf,
        "save_single_file",
        lambda file, sub_directory, date_time_directory="": file.filename,
    )

    from flask import Flask

    with Flask(__name__).test_request_context():
        d = cdf.get_skeleton_test_form_data_cli(form)
        assert d["skeleton_id"] == 55
        assert d["station_id"] == 7
        assert (
            d["temp"] == 21.0
        )  # from arduino yml fixture content? patched save -> read real file
