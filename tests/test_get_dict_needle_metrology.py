"""Integration tests for utilities.create_dict_using_forms.get_dict_needle_metrology.

These tests stub a Flask/Werkzeug form and exercise the full flow:
- saves the top/bottom sensor CSV files under DATABASE/UPLOADS
- calls calculate_and_plot_metrology internally
- asserts data_dict contains the computed delta_x, delta_y, rotation and the
  generated metrology PNG in ``files``

Run from the project root via pytest (the ``app_env`` fixture supplies an
isolated working directory).
"""

import csv
import datetime
import io

from tests import factories
from utilities.create_dict_using_forms import get_dict_needle_metrology


class MockFile:
    """Minimal werkzeug.FileStorage-like stub for save_single_file."""

    def __init__(self, filename, content_bytes):
        self.filename = filename
        self._content = content_bytes
        self.data = self

    def save(self, dst):
        with open(dst, "wb") as f:
            f.write(self._content)


class _Field:
    def __init__(self, data):
        self.data = data


class MockForm:
    """Stub form object with .data attributes for every field used."""

    def __init__(
        self,
        top_csv_bytes,
        bottom_csv_bytes,
        module_id="MOD123",
        temp=22.0,
        humidity=45.0,
        station_id="1",
        jig_id="1",
        working_datetime=datetime.datetime(2025, 7, 1, 5, 6),
        comment="test",
    ):
        self.top_csv_file = MockFile("top.csv", top_csv_bytes)
        self.bottom_csv_file = MockFile("bottom.csv", bottom_csv_bytes)
        self.module_id = _Field(module_id)
        self.temp = _Field(temp)
        self.humidity = _Field(humidity)
        self.station_id = _Field(station_id)
        self.jig_id = _Field(jig_id)
        self.working_datetime = _Field(working_datetime)
        self.comment = _Field(comment)
        self.files = _Field(None)


def _write_sensor_csv_bytes(features):
    """Serialize sensor CSV to bytes for MockFile."""
    rows = []
    for label, items in features.items():
        for output_item, actual in items.items():
            rows.append(
                {"FeatureLabel": label, "OutputItem": output_item, "Actual": actual}
            )
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["FeatureLabel", "OutputItem", "Actual"])
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def _top_sensor_features():
    return {
        "S1": {"Coord_X": -30.0, "Coord_Y": -40.0},
        "S2": {"Coord_X": 30.0, "Coord_Y": -40.0},
        "S3": {"Coord_X": 30.0, "Coord_Y": 40.0},
        "S4": {"Coord_X": -30.0, "Coord_Y": 41.0},
    }


def _bottom_sensor_features(shift_x=0.0, shift_y=0.0):
    return {
        "S1": {"Coord_X": -30.0 + shift_x, "Coord_Y": -40.0 + shift_y},
        "S2": {"Coord_X": 30.0 + shift_x, "Coord_Y": -40.0 + shift_y},
        "S3": {"Coord_X": 30.0 + shift_x, "Coord_Y": 40.0 + shift_y},
        "S4": {"Coord_X": -30.0 + shift_x, "Coord_Y": 40.0 + shift_y},
    }


def _needle_features(prefix):
    return {
        prefix + "1": {"Coord_X": -25.0, "Coord_Y": -35.0},
        prefix + "2": {"Coord_X": 25.0, "Coord_Y": -35.0},
        prefix + "3": {"Coord_X": 25.0, "Coord_Y": 35.0},
        prefix + "4": {"Coord_X": -25.0, "Coord_Y": 36.0},
    }


def _top_features():
    return {**_needle_features("N"), **_top_sensor_features()}


def _mirror_reorder(features, shift_x=0.0, shift_y=0.0):
    """Bottom-scan frame: mirror x and reorder as the calculator pre-processes
    every bottom block ([1, 0, 3, 2]); shift applies to the raw block."""
    keys = list(features)
    order = [keys[1], keys[0], keys[3], keys[2]]
    return {
        keys[i]: {
            "Coord_X": -features[k]["Coord_X"] + shift_x,
            "Coord_Y": features[k]["Coord_Y"] + shift_y,
        }
        for i, k in enumerate(order)
    }


def _bottom_features(shift_x=0.0, shift_y=0.0):
    return {
        **_mirror_reorder(_needle_features("N")),
        **_mirror_reorder(_top_sensor_features(), shift_x, shift_y),
    }


def test_get_dict_needle_metrology_returns_computed_values_and_image_path(app_env):
    top_bytes = _write_sensor_csv_bytes(_top_features())
    bottom_bytes = _write_sensor_csv_bytes(_bottom_features(shift_x=-1.0, shift_y=2.0))

    form = MockForm(top_bytes, bottom_bytes, module_id="MOD123")
    data_dict = get_dict_needle_metrology(form)

    # --- Computed values present ---
    assert isinstance(data_dict["delta_x"], (int, float))
    assert isinstance(data_dict["delta_y"], (int, float))
    assert isinstance(data_dict["rotation"], (int, float))

    # Bottom shifted +1 mm / +2 mm => positive deltas in µm.
    assert data_dict["delta_x"] > 500
    assert data_dict["delta_y"] > 1500
    assert abs(data_dict["rotation"]) < 1000

    # --- Files field contains the generated metrology image ---
    assert data_dict["files"]
    assert data_dict["files"].endswith("_metrology.png")

    # --- CSV paths present ---
    assert data_dict["top_csv_file"].startswith("top_")
    assert data_dict["bottom_csv_file"].startswith("bottom_")

    # --- Other fields preserved ---
    assert data_dict["module_id"] == "MOD123"
    assert data_dict["temp"] == 22.0
    assert data_dict["humidity"] == 45.0
    assert data_dict["working_datetime"] == "2025-07-01T05:06"


def test_get_dict_needle_metrology_zero_shift(app_env):
    """Identical top/bottom sensors => delta_x ≈ 0, delta_y ≈ 0, rotation ≈ 0."""
    feats = _top_features()
    top_bytes = _write_sensor_csv_bytes(feats)
    bottom_bytes = _write_sensor_csv_bytes(_bottom_features())

    form = MockForm(top_bytes, bottom_bytes, module_id="MODZERO")
    data_dict = get_dict_needle_metrology(form)

    assert abs(data_dict["delta_x"]) < 50
    assert abs(data_dict["delta_y"]) < 50
    assert abs(data_dict["rotation"]) < 500
    assert data_dict["files"].endswith("_metrology.png")


def test_get_dict_needle_metrology_uses_db_module_name(app_env, monkeypatch):
    """module_id pointing at a SensorGluing row resolves its module label."""
    import utilities.create_dict_using_forms as cduf

    captured = {}

    def fake_calc(top, bottom, out_dir, module_name, *args, **kwargs):
        captured["module_name"] = module_name
        return {
            "delta_x": 0.1,
            "delta_y": 0.2,
            "rotation": 0.3,
            "image_path": "/tmp/x_metrology.png",
        }

    monkeypatch.setattr(cduf, "calculate_and_plot_metrology", fake_calc)
    ids = factories.seed_full_chain(app_env)
    form = MockForm(
        _write_sensor_csv_bytes(_top_features()),
        _write_sensor_csv_bytes(_bottom_features()),
        module_id=str(ids["sensor_gluing"]),
    )

    data_dict = get_dict_needle_metrology(form)

    assert captured["module_name"] == "2S_18_5_NIS-11111"
    assert data_dict["module_id"] == str(ids["sensor_gluing"])
    assert data_dict["files"] == "x_metrology.png"
