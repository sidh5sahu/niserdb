"""Unit tests for utilities.needle_metrology_calc.

Covers the full calculation/plotting path (CSV in, one metrology PNG out),
the CMS axes / existing-directory branches, keep_figure, the brokenaxes
TypeError fallback, the rigid-transform helpers, and the CLI entry point.
"""

import csv
import os
import sys

import numpy as np

import utilities.needle_metrology_calc as nmc
from utilities.needle_metrology_calc import (
    RigidTransform,
    calculate_and_plot_metrology,
    fit,
)


def _write_sensor_csv(path, features):
    """Write a sensor CSV with FeatureLabel, OutputItem, Actual columns."""
    rows = []
    for label, items in features.items():
        for output_item, actual in items.items():
            rows.append(
                {"FeatureLabel": label, "OutputItem": output_item, "Actual": actual}
            )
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
        "S4": {"Coord_X": -30.0, "Coord_Y": 41.0},
    }


def _needle_features(prefix):
    """Four needle corners in mm."""
    return {
        prefix + "1": {"Coord_X": -25.0, "Coord_Y": -35.0},
        prefix + "2": {"Coord_X": 25.0, "Coord_Y": -35.0},
        prefix + "3": {"Coord_X": 25.0, "Coord_Y": 35.0},
        prefix + "4": {"Coord_X": -25.0, "Coord_Y": 36.0},
    }


def _top_features():
    # csv_con concatenates in file order; needle records must come first.
    return {**_needle_features("N"), **_top_sensor_features()}


def _mirror_reorder(features, shift_x=0.0, shift_y=0.0):
    """Bottom-scan frame: mirror x and reorder as calculate_and_plot_metrology
    pre-processes every bottom block ([1, 0, 3, 2]); shift applies to the raw
    coordinates of the block being converted."""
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


def _write_inputs(tmpdir, shift_x=0.0, shift_y=0.0):
    top_path = os.path.join(tmpdir, "top.csv")
    bottom_path = os.path.join(tmpdir, "bottom.csv")
    _write_sensor_csv(top_path, _top_features())
    _write_sensor_csv(bottom_path, _bottom_features(shift_x, shift_y))
    return top_path, bottom_path


def test_calculate_and_plot_metrology_returns_numeric_values_and_image(tmp_path):
    top_path, bottom_path = _write_inputs(tmp_path, shift_x=-1.0, shift_y=2.0)
    out_dir = os.path.join(tmp_path, "out")

    results = calculate_and_plot_metrology(top_path, bottom_path, out_dir, "TestModule")

    assert isinstance(results["delta_x"], (int, float, np.floating))
    assert isinstance(results["delta_y"], (int, float, np.floating))
    assert isinstance(results["rotation"], (int, float, np.floating))

    # Bottom is shifted +1 mm in X, +2 mm in Y relative to top.
    assert results["delta_x"] > 500
    assert results["delta_y"] > 1500
    assert abs(results["rotation"]) < 1000

    assert os.path.exists(results["image_path"])
    assert results["image_path"].endswith("_metrology.png")
    assert os.path.getsize(results["image_path"]) > 0


def test_calculate_and_plot_metrology_zero_shift(tmp_path):
    """Identical top/bottom sensors => delta_x ≈ 0, delta_y ≈ 0, rotation ≈ 0."""
    top_path, bottom_path = _write_inputs(tmp_path)
    out_dir = os.path.join(tmp_path, "out")

    results = calculate_and_plot_metrology(top_path, bottom_path, out_dir, "ZeroShift")

    assert abs(results["delta_x"]) < 50
    assert abs(results["delta_y"]) < 50
    assert abs(results["rotation"]) < 500


def test_axes_cms_and_existing_output_directory(tmp_path):
    """CMS convention and an output directory that already exists."""
    top_path, bottom_path = _write_inputs(tmp_path)
    out_dir = os.path.join(tmp_path, "existing")
    os.makedirs(out_dir)

    results = calculate_and_plot_metrology(
        top_path,
        bottom_path,
        out_dir,
        "CMSModule",
        axes_convention="CMS",
    )

    assert os.path.exists(results["image_path"])
    assert os.path.dirname(results["image_path"]) == out_dir


def test_keep_figure_true(tmp_path):
    """keep_figure=True keeps the figure open (then close it)."""
    top_path, bottom_path = _write_inputs(tmp_path)
    out_dir = os.path.join(tmp_path, "keep")

    results = calculate_and_plot_metrology(
        top_path, bottom_path, out_dir, "KeepFigure", keep_figure=True
    )

    assert os.path.exists(results["image_path"])
    nmc.plt.close("all")


def test_brokenaxes_typeerror_fallback(tmp_path, monkeypatch):
    """brokenaxes() rejecting subplot_spec falls back to the four-arg call."""
    real_brokenaxes = nmc.brokenaxes

    def wrapper(*args, **kwargs):
        if "subplot_spec" in kwargs:
            raise TypeError("subplot_spec unsupported")
        return real_brokenaxes(*args, **kwargs)

    monkeypatch.setattr(nmc, "brokenaxes", wrapper)
    top_path, bottom_path = _write_inputs(tmp_path)

    results = calculate_and_plot_metrology(
        top_path, bottom_path, os.path.join(tmp_path, "out"), "Fallback"
    )

    assert os.path.exists(results["image_path"])


def test_rigid_transform_helpers():
    r = RigidTransform(translation=[1, 2], rotation=0.5)
    pts = np.array([[0.0, 0.0], [1.0, 0.0]])
    moved = r(pts)

    assert np.allclose(moved, pts @ r.R + r.t)
    assert np.allclose(r.translation, [1, 2])
    assert np.isclose(r.rotation, 0.5)
    assert np.allclose(r.residuals(pts, moved), 0.0)


def test_fit_all_quadrants():
    """fit() with points in all four quadrants runs every if/elif arm."""
    origin = np.array([[-1.0, -1.0], [1.0, -1.0], [1.0, 1.0], [-1.0, 1.0]])
    # Every point falls in one of the four quadrants; the final elif line
    # carries a no-branch pragma because a fifth (impossible) case would be
    # required to exercise the false exit.
    points = np.array([[1.0, -1.0], [1.0, 1.0], [-1.0, 1.0], [-1.0, -1.0]])

    out = fit(points, origin, np.array([0.0, 0.0]), 0.0)

    assert out.shape == points.shape
    assert np.all(np.isfinite(out))


def test_csv_con_ignores_unknown_labels(tmp_path):
    """Top/bottom rows that are neither N* nor S* are skipped."""
    top = {**_top_features(), "X1": {"Coord_X": 0.0, "Coord_Y": 0.0}}
    bottom = {**_bottom_features(), "X1": {"Coord_X": 0.0, "Coord_Y": 0.0}}
    top_path = tmp_path / "top.csv"
    bottom_path = tmp_path / "bottom.csv"
    _write_sensor_csv(str(top_path), top)
    _write_sensor_csv(str(bottom_path), bottom)

    combined = nmc.csv_con(str(top_path), str(bottom_path))

    # 8 accepted features per file x 3 values, minus the trailing z, plus
    # the appended date/time entries; X1 is skipped on both sides.
    assert len(combined) == 16 * 3 - 1 + 2


def test_main(tmp_path, monkeypatch):
    top_path, bottom_path = _write_inputs(tmp_path)
    out_dir = os.path.join(tmp_path, "cli")
    monkeypatch.setattr(
        sys,
        "argv",
        ["nm", top_path, bottom_path, out_dir, "CLIModule"],
    )

    assert nmc.main() == 0
    assert os.path.isdir(out_dir)
    assert any(name.endswith("_metrology.png") for name in os.listdir(out_dir))
