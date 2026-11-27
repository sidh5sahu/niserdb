"""Integration tests for utilities.create_dict_using_forms.get_dict_needle_metrology.

These tests mock a Flask/Werkzeug form and exercise the full flow:
- Saves top/bottom sensor CSV files
- Calls calculate_and_plot_metrology internally
- Asserts data_dict contains computed delta_x, delta_y, rotation and files path

Prerequisites:
  - matplotlib, brokenaxes, numpy, screeninfo must be installed
  - Run from project root: python3 test_get_dict_needle_metrology.py
"""

import io
import tempfile
import csv

from utilities.create_dict_using_forms import get_dict_needle_metrology


class MockFile:
    """Minimal werkzeug.FileStorage-like stub for save_single_file."""

    def __init__(self, filename, content_bytes):
        self.filename = filename
        self._content = content_bytes

    def save(self, dst):
        with open(dst, "wb") as f:
            f.write(self._content)


class _Field:
    def __init__(self, data):
        self.data = data


class MockForm:
    """Stub form object with .data attributes for every field used."""

    def __init__(self, top_csv_bytes, bottom_csv_bytes, module_id="MOD123",
                 temp=22.0, humidity=45.0, station_id="1", jig_id="1",
                 working_datetime=None, comment="test"):
        self.top_csv_file = MockFile("top.csv", top_csv_bytes)
        self.bottom_csv_file = MockFile("bottom.csv", bottom_csv_bytes)
        self.module_id = _Field(module_id)
        self.temp = _Field(temp)
        self.humidity = _Field(humidity)
        self.station_id = _Field(station_id)
        self.jig_id = _Field(jig_id)
        self.working_datetime = _Field(working_datetime)
        self.comment = _Field(comment)
        self.files = None  # no extra uploads


def _write_sensor_csv_bytes(features):
    """Serialize sensor CSV to bytes for MockFile."""
    rows = []
    for label, items in features.items():
        for output_item, actual in items.items():
            rows.append({"FeatureLabel": label, "OutputItem": output_item, "Actual": actual})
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
        "S4": {"Coord_X": -30.0, "Coord_Y": 40.0},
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
        prefix + "4": {"Coord_X": -25.0, "Coord_Y": 35.0},
    }


def test_get_dict_needle_metrology_returns_computed_values_and_image_path():
    with tempfile.TemporaryDirectory() as tmpdir:
        top_bytes = _write_sensor_csv_bytes({**_top_sensor_features(), **_needle_features("N")})
        bottom_bytes = _write_sensor_csv_bytes(
            {**_bottom_sensor_features(shift_x=1.0, shift_y=2.0), **_needle_features("B")}
        )

        form = MockForm(top_bytes, bottom_bytes, module_id="MOD123")

        # Point SAVE_DIR at the temp dir so uploads land there.
        import utilities.create_dict_using_forms as cduf
        orig_save_dir = cduf.SAVE_DIR
        cduf.SAVE_DIR = tmpdir
        try:
            data_dict = get_dict_needle_metrology(form)
        finally:
            cduf.SAVE_DIR = orig_save_dir

        # --- Computed values present ---
        assert "delta_x" in data_dict
        assert "delta_y" in data_dict
        assert "rotation" in data_dict
        assert isinstance(data_dict["delta_x"], (int, float))
        assert isinstance(data_dict["delta_y"], (int, float))
        assert isinstance(data_dict["rotation"], (int, float))

        # Bottom shifted +1 mm / +2 mm => positive deltas in µm.
        assert data_dict["delta_x"] > 500, f"Expected positive delta_x, got {data_dict['delta_x']}"
        assert data_dict["delta_y"] > 1500, f"Expected positive delta_y, got {data_dict['delta_y']}"
        assert abs(data_dict["rotation"]) < 1000, f"Expected near-zero rotation, got {data_dict['rotation']} µrad"

        # --- Files field contains image path ---
        assert "files" in data_dict and data_dict["files"]
        assert data_dict["files"].endswith("_OnlySensor.png"), \
            f"Expected image path in files, got {data_dict['files']}"

        # --- CSV paths present ---
        assert "top_csv_file" in data_dict
        assert "bottom_csv_file" in data_dict

        # --- Other fields preserved ---
        assert data_dict["module_id"] == "MOD123"
        assert data_dict["temp"] == 22.0
        assert data_dict["humidity"] == 45.0


def test_get_dict_needle_metrology_zero_shift():
    """Identical top/bottom sensors => delta_x ≈ 0, delta_y ≈ 0, rotation ≈ 0."""
    with tempfile.TemporaryDirectory() as tmpdir:
        feats = {**_top_sensor_features(), **_needle_features("N")}
        top_bytes = _write_sensor_csv_bytes(feats)
        bottom_bytes = _write_sensor_csv_bytes(feats)

        form = MockForm(top_bytes, bottom_bytes, module_id="MODZERO")

        import utilities.create_dict_using_forms as cduf
        orig_save_dir = cduf.SAVE_DIR
        cduf.SAVE_DIR = tmpdir
        try:
            data_dict = get_dict_needle_metrology(form)
        finally:
            cduf.SAVE_DIR = orig_save_dir

        assert abs(data_dict["delta_x"]) < 50, f"Expected delta_x ≈ 0, got {data_dict['delta_x']}"
        assert abs(data_dict["delta_y"]) < 50, f"Expected delta_y ≈ 0, got {data_dict['delta_y']}"
        assert abs(data_dict["rotation"]) < 500, f"Expected rotation ≈ 0, got {data_dict['rotation']} µrad"
        assert data_dict["files"].endswith("_OnlySensor.png")


def _run_all():
    test_get_dict_needle_metrology_returns_computed_values_and_image_path()
    test_get_dict_needle_metrology_zero_shift()
    print("All get_dict_needle_metrology tests passed.")


if __name__ == "__main__":
    _run_all()
