"""Unit tests for utilities.needle_metrology_calc.calculate_and_plot_metrology.

These tests exercise the full calculation + plotting path:
- Reads dummy top/bottom sensor CSV files
- Asserts delta_x, delta_y, rotation are returned as numeric values
- Asserts both output images are written to output_directory

Prerequisites:
  - matplotlib, brokenaxes, numpy, screeninfo must be installed
  - Run from project root: python3 test_needle_metrology_calc.py
"""

import os
import tempfile
import csv

import numpy as np

from utilities.needle_metrology_calc import calculate_and_plot_metrology


def _write_sensor_csv(path, features):
    """Write a sensor CSV with FeatureLabel, OutputItem, Actual columns."""
    rows = []
    for label, items in features.items():
        for output_item, actual in items.items():
            rows.append({"FeatureLabel": label, "OutputItem": output_item, "Actual": actual})
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["FeatureLabel", "OutputItem", "Actual"])
        writer.writeheader()
        writer.writerows(rows)


def _top_sensor_features():
    """Top sensor corners S1..S4 in mm (arbitrary module layout)."""
    return {
        "S1": {"Coord_X": -30.0, "Coord_Y": -40.0},
        "S2": {"Coord_X": 30.0, "Coord_Y": -40.0},
        "S3": {"Coord_X": 30.0, "Coord_Y": 40.0},
        "S4": {"Coord_X": -30.0, "Coord_Y": 40.0},
    }


def _bottom_sensor_features(shift_x=0.0, shift_y=0.0):
    """Bottom sensor corners shifted by (shift_x, shift_y) mm relative to top."""
    return {
        "S1": {"Coord_X": -30.0 + shift_x, "Coord_Y": -40.0 + shift_y},
        "S2": {"Coord_X": 30.0 + shift_x, "Coord_Y": -40.0 + shift_y},
        "S3": {"Coord_X": 30.0 + shift_x, "Coord_Y": 40.0 + shift_y},
        "S4": {"Coord_X": -30.0 + shift_x, "Coord_Y": 40.0 + shift_y},
    }


def _needle_features(prefix):
    """Four needle corners in mm."""
    return {
        prefix + "1": {"Coord_X": -25.0, "Coord_Y": -35.0},
        prefix + "2": {"Coord_X": 25.0, "Coord_Y": -35.0},
        prefix + "3": {"Coord_X": 25.0, "Coord_Y": 35.0},
        prefix + "4": {"Coord_X": -25.0, "Coord_Y": 35.0},
    }


def test_calculate_and_plot_metrology_returns_numeric_values_and_images():
    with tempfile.TemporaryDirectory() as tmpdir:
        top_path = os.path.join(tmpdir, "top.csv")
        bottom_path = os.path.join(tmpdir, "bottom.csv")
        out_dir = os.path.join(tmpdir, "out")

        _write_sensor_csv(top_path, {**_top_sensor_features(), **_needle_features("N")})
        _write_sensor_csv(bottom_path, {**_bottom_sensor_features(shift_x=1.0, shift_y=2.0), **_needle_features("B")})

        results, fig_sensor, fig_full = calculate_and_plot_metrology(
            top_path, bottom_path, out_dir, "TestModule"
        )

        # --- Values ---
        assert isinstance(results["delta_x"], (int, float, np.floating))
        assert isinstance(results["delta_y"], (int, float, np.floating))
        assert isinstance(results["rotation"], (int, float, np.floating))

        # Bottom is shifted +1 mm in X, +2 mm in Y relative to top.
        # delta_* are reported in µm, so expect roughly +1000 µm and +2000 µm.
        assert results["delta_x"] > 500, f"Expected positive delta_x, got {results['delta_x']}"
        assert results["delta_y"] > 1500, f"Expected positive delta_y, got {results['delta_y']}"

        # No rotation between aligned square sensors => near zero rotation.
        assert abs(results["rotation"]) < 1000, f"Expected near-zero rotation, got {results['rotation']} µrad"

        # --- Images ---
        assert os.path.exists(results["image_path"]), f"Sensor image not written: {results['image_path']}"
        assert os.path.exists(results["full_image_path"]), f"Full image not written: {results['full_image_path']}"
        assert results["image_path"].endswith("_OnlySensor.png")
        assert results["full_image_path"].endswith("_Full.png")
        assert os.path.getsize(results["image_path"]) > 0
        assert os.path.getsize(results["full_image_path"]) > 0

        # Figures are closed by default (keep_figure=False).
        assert fig_sensor is None
        assert fig_full is None


def test_calculate_and_plot_metrology_zero_shift():
    """Identical top/bottom sensors => delta_x ≈ 0, delta_y ≈ 0, rotation ≈ 0."""
    with tempfile.TemporaryDirectory() as tmpdir:
        top_path = os.path.join(tmpdir, "top.csv")
        bottom_path = os.path.join(tmpdir, "bottom.csv")
        out_dir = os.path.join(tmpdir, "out")

        feats = {**_top_sensor_features(), **_needle_features("N")}
        _write_sensor_csv(top_path, feats)
        _write_sensor_csv(bottom_path, feats)

        results, _, _ = calculate_and_plot_metrology(top_path, bottom_path, out_dir, "ZeroShift")

        assert abs(results["delta_x"]) < 50, f"Expected delta_x ≈ 0, got {results['delta_x']}"
        assert abs(results["delta_y"]) < 50, f"Expected delta_y ≈ 0, got {results['delta_y']}"
        assert abs(results["rotation"]) < 500, f"Expected rotation ≈ 0, got {results['rotation']} µrad"


def _run_all():
    test_calculate_and_plot_metrology_returns_numeric_values_and_images()
    test_calculate_and_plot_metrology_zero_shift()
    print("All calculate_and_plot_metrology tests passed.")


if __name__ == "__main__":
    _run_all()
