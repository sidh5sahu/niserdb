"""Direct unit tests for utilities/create_dict_using_forms.py.

The dict builders only read ``form.<field>.data`` (plus ``.errors`` /
``.choices`` on a few), so SimpleNamespace fakes suffice. Choices-driven
lookups (``get_sensor_id`` etc.) are tested by monkeypatching the
private choice-builder helpers, keeping the DB graph simple.
"""

import io
import os
from datetime import datetime
from types import SimpleNamespace as NS

import pytest
import yaml
from werkzeug.datastructures import FileStorage, ImmutableMultiDict

import utilities.create_dict_using_forms as cdf
from utilities.calculate_dew_point import calculate_dew_point


def f(name, content=b"data"):
    """Return a FileStorage wrapping ``content`` under filename ``name``."""
    return FileStorage(stream=io.BytesIO(content), filename=name)


def A(value):
    """A form-field-like object exposing ``.data``."""
    return NS(data=value)


def OE(value):
    """A form-field-like object exposing ``.data`` and ``.errors``."""
    return NS(data=value, errors=[])


def saved(sub, name):
    """Return True if ``name`` was saved under DATABASE/UPLOADS/<sub>."""
    return os.path.exists(os.path.join("DATABASE/UPLOADS", sub, name))


# ------------------ get_env_conditions_arduino_yml ------------------


def test_get_env_conditions_arduino_yml(tmp_path):
    """Parses an arduino env yml into rounded datetime/temperature/humidity/dewpoint."""
    yml = tmp_path / "env.yml"
    payload = [
        {
            "Timestamp": "2025-06-01 12:34:56",
            "humidity": "51.234",
            "temperature": "22.156",
            "dewpoint": "11.111",
        }
    ]
    yml.write_text(yaml.safe_dump(payload))
    wd, t, h, d = cdf.get_env_conditions_arduino_yml(str(yml))
    assert wd == "2025-06-01T12:34"
    assert t == 22.16
    assert h == 51.23
    assert d == 11.11


# ------------------ get_add_station_form_data ------------------


def test_get_add_station_form_data(app_env):
    """Builds station dict with renamed remark field, ISO datetime, stamped image name."""
    form = NS(
        station_name=A("MyStation"),
        station_img=A(f("img.png")),
        station_remarks=A("remark"),
        station_created_at=A(datetime(2025, 1, 2, 3, 4)),
        station_location=A("Lab"),
    )
    d = cdf.get_add_station_form_data(form)
    assert d["station_name"] == "MyStation"
    assert d["station_location"] == "Lab"
    assert d["comment"] == "remark"
    assert d["working_datetime"] == "2025-01-02T03:04"
    assert d["files"].startswith("img_") and d["files"].endswith(".png")
    assert saved("station_resources", d["files"])


def test_get_add_station_form_data_no_datetime_no_img(app_env):
    """Yields station dict with null files and working_datetime when both are absent."""
    form = NS(
        station_name=A("S2"),
        station_img=A(None),
        station_remarks=A(""),
        station_created_at=A(None),
        station_location=A(""),
    )
    d = cdf.get_add_station_form_data(form)
    assert d["files"] is None
    assert d["working_datetime"] is None


# ------------------ material_receiver_form_dict ------------------


def mr_form(material_type, **over):
    """Build a material-receiver ImmutableMultiDict, overriding fields via ``over``.

    Args:
        material_type: value for the ``material_type[]`` form key.
        **over: extra form pairs appended after the defaults (overriding
            same-named default keys is the caller's responsibility).

    Returns:
        An ImmutableMultiDict of receiver-form field pairs.
    """
    pairs = [
        ("received_from", "CERN"),
        ("po_number", "PO1"),
        ("date", "2025-01-01"),
        ("temperature", "22.5"),
        ("humidity", "45"),
        ("station_name", "3"),
        ("material_comment", "c"),
        ("material_type[]", material_type),
    ]
    pairs.extend(over.items())
    return ImmutableMultiDict(pairs)


def test_material_receiver_form_dict_basic(app_env):
    """Accepts multi-id form with any separator, files a stamped image and derived dew point."""
    out = cdf.material_receiver_form_dict(
        mr_form("Sensor", material_ids_raw="S1, S2\tS3"),
        ImmutableMultiDict([("img", f("a.png"))]),
        {"Sensor": []},
    )
    common = out["common_data"]
    assert out["material_type"] == "Sensor"
    assert common["received_from"] == "CERN"
    assert isinstance(common["station_id"], int)
    assert common["dew_point"] == calculate_dew_point("22.5", "45")
    assert out["material_data"] == {"material_ids": ["S1", "S2", "S3"]}
    assert common["files"].startswith("a_") and common["files"].endswith(".png")
    assert saved("material_receiver_resources", common["files"])


def test_material_receiver_form_dict_glue_expiry(app_env):
    """Copies a single glue expiry date to every material id in the list."""
    out = cdf.material_receiver_form_dict(
        mr_form("Glue", material_ids_raw="G1 G2", expiry_date="2026-01-01"),
        ImmutableMultiDict(),
        {"Glue": []},
    )
    assert out["material_type"] == "Glue"
    assert out["material_data"]["expiry_dates"] == ["2026-01-01", "2026-01-01"]


def test_material_receiver_form_dict_bond_wire_expiry(app_env):
    """Records the expiry date once for a single bond-wire material id."""
    out = cdf.material_receiver_form_dict(
        mr_form("Bond Wire", material_ids_raw="BW1", expiry_date="2027-01-01"),
        ImmutableMultiDict(),
        {"Bond Wire": []},
    )
    assert out["material_type"] == "Bond Wire"
    assert out["material_data"]["expiry_dates"] == ["2027-01-01"]


def test_material_receiver_form_dict_missing_type(app_env):
    """Raises ValueError for a form without any material_type[] key."""
    # No material_type[] key at all -> getlist returns [] -> ValueError
    form = ImmutableMultiDict([("received_from", "X"), ("station_name", "1")])
    with pytest.raises(ValueError, match="Material type"):
        cdf.material_receiver_form_dict(form, ImmutableMultiDict(), {})


def test_material_receiver_form_dict_other_removed(app_env):
    """Raises ValueError because the "Other" material type is not accepted."""
    with pytest.raises(ValueError, match="removed"):
        cdf.material_receiver_form_dict(mr_form("Other"), ImmutableMultiDict(), {})


def test_material_receiver_form_dict_intra_duplicates(app_env):
    """Raises ValueError when the same material id appears more than once."""
    with pytest.raises(ValueError, match="more than once"):
        cdf.material_receiver_form_dict(
            mr_form("Sensor", material_ids_raw="S1, S1"),
            ImmutableMultiDict(),
            {"Sensor": []},
        )


def test_material_receiver_form_dict_colliding_ids(app_env):
    """Raises ValueError when a received id already exists in the database."""
    with pytest.raises(ValueError, match="already exist"):
        cdf.material_receiver_form_dict(
            mr_form("Sensor", material_ids_raw="EXISTING"),
            ImmutableMultiDict(),
            {"Sensor": ["EXISTING"]},
        )


# ------------------ get_dict_form_visual ------------------


def test_get_dict_form_visual(app_env):
    """Builds visual-inspection dict with parsed ids, ISO datetime, files and dew point."""
    form = NS(
        material_id=A("5"),
        station=A("2"),
        temp=A("20"),
        humidity=A("50"),
        working_datetime=A(datetime(2025, 5, 5, 1, 2)),
        comment=A("ok"),
    )
    d = cdf.get_dict_form_visual(form, "img1.png,img2.png", "Sensor")
    assert d["material_type"] == "Sensor"
    assert d["material_id"] == 5
    assert d["station"] == 2
    assert d["working_datetime"] == "2025-05-05T01:02"
    assert d["files"] == "img1.png,img2.png"
    assert d["dew_point"] == calculate_dew_point("20", "50")


# ------------------ simple file-backed dict builders ------------------


def test_get_dict_kapton_gluing_form(app_env):
    """Builds kapton-gluing dict with int cooling point, station id, saved files."""
    form = NS(
        temp=A("21"),
        humidity=A("41"),
        working_datetime=A(datetime(2025, 1, 1, 9, 8)),
        sensor_id=A(7),
        sensor_position=A("top"),
        sensor_orientation=A("A"),
        cooling_point=A("1"),
        part_A_batch_no=A("PA"),
        part_B_batch_no=A("PB"),
        glue_prepared_at=A("2025-01-01 09:00"),
        kapton_long_strips=A([1, 2]),
        kapton_short_strips=A([3]),
        jig_id=A(11),
        station=A("3"),
        files=NS(data=[f("k.txt")]),
        comment=A("c"),
    )
    d = cdf.get_dict_kapton_gluing_form(form)
    assert d["cooling_point"] == 1
    assert d["station_id"] == 3
    assert saved("kapton_gluing_resources", d["files"])


def test_get_dict_sensor_hv_tail_bonding_form(app_env):
    """Builds hv-tail bonding dict keeping numeric ids and saving uploaded files."""
    form = NS(
        temp=A("21"),
        humidity=A("41"),
        working_datetime=A(datetime(2025, 2, 2, 4, 5)),
        sensor_id=A(3),
        jig_id=A(4),
        bond_wire_id=A(5),
        wire_bonder_wedge_tool_id=A(6),
        station_id=A(7),
        files=NS(data=[f("b.txt")]),
        comment=A(""),
    )
    d = cdf.get_dict_sensor_hv_tail_bonding_form(form)
    assert d["sensor_id"] == 3
    assert saved("sensor_hv_tail_bonding_resources", d["files"])


def test_get_dict_sensor_hv_tail_encapsulation_form(app_env):
    """Builds hv-tail encapsulation dict and saves uploaded files to disk."""
    form = NS(
        temp=A("21"),
        humidity=A("41"),
        working_datetime=A(datetime(2025, 2, 3, 4, 5)),
        sensor_id=A(1),
        jig_id=A(2),
        glue_part_A_id=A(3),
        glue_part_B_id=A(4),
        glue_prepared_at=A("2025-02-03 04:00"),
        station_id=A(5),
        files=NS(data=[f("e.txt")]),
        comment=A(""),
    )
    d = cdf.get_dict_sensor_hv_tail_encapsulation_form(form)
    assert saved("sensor_hv_tail_encapsulation_resources", d["files"])


def test_get_dict_hv_form(app_env):
    """Builds HV dict with int station id and a timestamp-stamped csv filename."""
    form = NS(
        temp=A("20"),
        humidity=A("30"),
        working_datetime=A(datetime(2025, 3, 3, 3, 3)),
        sensor_id=A(9),
        station_id=A("4"),
        hv_csv=A(f("hv.csv")),
        files=NS(data=[f("h.png")]),
        comment=A(""),
    )
    d = cdf.get_dict_hv_form(form)
    assert d["station_id"] == 4
    assert d["hv_csv"].startswith("hv_") and d["hv_csv"].endswith(".csv")
    assert saved("hv_form_resources", d["files"])


def test_get_dict_iv_form(app_env):
    """Builds IV dict with int station id and a timestamp-stamped csv filename."""
    form = NS(
        temp=A("20"),
        humidity=A("30"),
        working_datetime=A(datetime(2025, 3, 4, 3, 3)),
        sensor_id=A(9),
        station_id=A("4"),
        iv_csv=A(f("iv.csv")),
        files=NS(data=[f("i.png")]),
        comment=A(""),
    )
    d = cdf.get_dict_iv_form(form)
    assert d["station_id"] == 4
    assert d["iv_csv"].startswith("iv_") and d["iv_csv"].endswith(".csv")
    assert saved("iv_form_resources", d["files"])


# ------------------ get_sensor_id / get_station_id lookups ------------------


@pytest.fixture
def lookup_ctx(monkeypatch):
    """Monkeypatched sensor/station choice lookups inside a request context."""
    monkeypatch.setattr(cdf, "_get_available_sensor_choices", lambda: {"S1": 42})
    monkeypatch.setattr(
        cdf, "_get_available_station_choices", lambda keyword: {"st_name": 7}
    )
    from flask import Flask

    with Flask(__name__).test_request_context():
        yield


def test_get_sensor_id_paths(lookup_ctx):
    """Resolves sensor ids via choice lookups for known editors, None otherwise."""
    assert cdf.get_sensor_id("S1", "sensor-kapton hv isolation test") == 42
    assert cdf.get_sensor_id("S1", "sensor iv test") == 42
    assert cdf.get_sensor_id("SXX", "sensor iv test") is None
    assert cdf.get_sensor_id("S1", "wrong editor") is None


def test_get_station_id_paths(lookup_ctx):
    """Resolves station ids via choice lookups for known editors, None otherwise."""
    assert cdf.get_station_id("st_name", "needle metrology") == 7
    assert cdf.get_station_id("nope", "needle metrology") is None
    assert cdf.get_station_id("x", "unknown editor") is None


# ------------------ hv/iv CLI dict builders ------------------


def cli_form():
    """Form namespace for the shared HV/IV CLI builder tests."""
    return NS(
        temp=A("20"),
        humidity=A("40"),
        working_datetime=A(datetime(2025, 1, 1, 8, 9)),
        sensor_id=A("S1"),
        station_id=A("st_name"),
        hv_csv=A(f("hv.csv")),
        iv_csv=A(f("iv.csv")),
        files=NS(data=[f("m.png")]),
        comment=A("c"),
    )


def test_get_dict_hv_form_cli_valid(app_env, lookup_ctx):
    """CLI HV dict resolves sensor and station names to db ids and stamps csv name."""
    d = cdf.get_dict_hv_form_cli(cli_form())
    assert d["sensor_id"] == 42
    assert d["station_id"] == 7
    assert d["hv_csv"].startswith("hv_")


def test_get_dict_hv_form_cli_invalid_sensor(app_env, monkeypatch, lookup_ctx):
    """CLI HV dict raises ValueError when the sensor name is not a known choice."""
    monkeypatch.setattr(cdf, "_get_available_sensor_choices", lambda: {})
    with pytest.raises(ValueError, match="sensor_id"):
        cdf.get_dict_hv_form_cli(cli_form())


def test_get_dict_iv_form_cli_valid(app_env, lookup_ctx):
    """CLI IV dict resolves sensor and station names to db ids and stamps csv name."""
    d = cdf.get_dict_iv_form_cli(cli_form())
    assert d["sensor_id"] == 42
    assert d["station_id"] == 7
    assert d["iv_csv"].startswith("iv_")


def test_get_dict_iv_form_cli_invalid_station(app_env, monkeypatch, lookup_ctx):
    """CLI IV dict raises ValueError when the station name is not a known choice."""
    monkeypatch.setattr(cdf, "_get_available_station_choices", lambda keyword: {})
    with pytest.raises(ValueError, match="station_id"):
        cdf.get_dict_iv_form_cli(cli_form())


# ------------------ get_dict_sensor_gluing_form ------------------


def sg_form(
    module_id="2S_18_5_NIS-12345",
    cooling_point="5",
    main_bridge_L_id="MBL",
    main_bridge_R_id="MBR",
    stump_bridge_gb_id="",
):
    """Form namespace for sensor-gluing tests, with overridable key fields.

    Args:
        module_id: module id string; defaults to a valid ``2S_18_5_NIS-*`` id.
        cooling_point: cooling point digit as a string ("5" or "6").
        main_bridge_L_id: left main-bridge id value.
        main_bridge_R_id: right main-bridge id value.
        stump_bridge_gb_id: stump-bridge GB id value ("" = none given).

    Returns:
        A SimpleNamespace mimicking the sensor-gluing WTForm.
    """
    return NS(
        module_id=OE(module_id),
        main_bridge_L_id=OE(main_bridge_L_id),
        main_bridge_R_id=OE(main_bridge_R_id),
        cooling_point=OE(cooling_point),
        stump_bridge_gb_id=OE(stump_bridge_gb_id),
        temp=A("20"),
        humidity=A("40"),
        working_datetime=A(datetime(2025, 4, 4, 5, 6)),
        top_sensor_id=A("TS"),
        bottom_sensor_id=A("BS"),
        main_bridge_L_id_data=None,  # placeholder replaced below
        stump_bridge_seh_id=A("SBS"),
        module_spacing=A("1.5"),
        jig_id=A("J"),
        module_carrier_id=A("MC"),
        station_id=A("2"),
        part_A_batch_no=A("PA"),
        part_B_batch_no=A("PB"),
        glue_prepared_at=A("2025-04-04 05:00"),
        multi_file=NS(data=[f("sg.txt")]),
        comment=A("c"),
    )


def test_get_dict_sensor_gluing_form_valid(app_env):
    """Accepts a well-formed cp5 form and returns dict with int cooling point."""
    d = cdf.get_dict_sensor_gluing_form(sg_form())
    assert d is not None
    assert d["module_id"] == "2S_18_5_NIS-12345"
    assert d["cooling_point"] == 5
    assert d["station_id"] == 2
    assert saved("sensor_gluing_resources", d["files"])


def test_get_dict_sensor_gluing_form_bad_module_id(app_env):
    """Returns None and flags module_id error for a regex-invalid module id."""
    # Regex-invalid but well-partitioned id -> validation error path
    form = sg_form(module_id="2S_18_9_INVALID-XY12")
    assert cdf.get_dict_sensor_gluing_form(form) is None
    assert form.module_id.errors


def test_get_dict_sensor_gluing_form_short_module_id_indexerror(app_env):
    """Short module ids crash with IndexError on split, before the regex check (recorded)."""
    # Truth per code: ids without 3 underscore parts crash on
    # module_id.split("_")[2] before the regex check (recorded, not fixed).
    with pytest.raises(IndexError):
        cdf.get_dict_sensor_gluing_form(sg_form(module_id="BAD"))


def test_get_dict_sensor_gluing_form_cp6_gb_zero(app_env):
    """Returns None for cp6 with stump_bridge_gb_id == "0"."""
    form = sg_form(
        module_id="2S_18_6_NIS-12345", cooling_point="6", stump_bridge_gb_id="0"
    )
    assert cdf.get_dict_sensor_gluing_form(form) is None


def test_get_dict_sensor_gluing_form_cp6_valid(app_env):
    """Accepts cp6 form when a stump-bridge GB id is supplied."""
    form = sg_form(
        module_id="2S_18_6_NIS-12345", cooling_point="6", stump_bridge_gb_id="GB9"
    )
    d = cdf.get_dict_sensor_gluing_form(form)
    assert d is not None
    assert d["cooling_point"] == 6


def test_get_dict_sensor_gluing_form_existing_module(app_env):
    """Returns None when the module id is already in the existing module list."""
    form = sg_form()
    assert cdf.get_dict_sensor_gluing_form(form, ["2S_18_5_NIS-12345"]) is None


def test_get_dict_sensor_gluing_form_same_bridge_ids(app_env):
    """Returns None and flags an error when both main bridge ids are identical."""
    form = sg_form(main_bridge_L_id="SAME", main_bridge_R_id="SAME")
    assert cdf.get_dict_sensor_gluing_form(form) is None
    assert form.main_bridge_L_id.errors


def test_get_dict_sensor_gluing_form_cooling_mismatch(app_env):
    """Returns None and flags cooling_point when it disagrees with the module id."""
    form = sg_form(module_id="2S_18_5_NIS-12345", cooling_point="6")
    assert cdf.get_dict_sensor_gluing_form(form) is None
    assert form.cooling_point.errors


def test_get_dict_sensor_gluing_form_cp5_with_gb(app_env):
    """Returns None when a stump-bridge GB id is given for a cp5 module."""
    form = sg_form(stump_bridge_gb_id="GB1")
    assert cdf.get_dict_sensor_gluing_form(form) is None


def test_get_dict_sensor_gluing_form_cp6_missing_gb(app_env):
    """cp6 with empty stump id records the error and returns None (early return)."""
    # cp6 with empty stump id: error recorded and None returned
    # (early return fixed per DOCSTRING_ANSWERS).
    form = sg_form(
        module_id="2S_18_6_NIS-12345", cooling_point="6", stump_bridge_gb_id=""
    )
    d = cdf.get_dict_sensor_gluing_form(form)
    assert d is None and form.stump_bridge_gb_id.errors
