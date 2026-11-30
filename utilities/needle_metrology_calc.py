import os
import re
import copy
import csv
import datetime
import numpy as np
import numpy.linalg as npl
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from brokenaxes import brokenaxes


def cm(x):
    """Calculation of coordinates of center of mass."""
    return np.array([np.average(x[:, 0]), np.average(x[:, 1])])


class RigidTransform(object):
    """Fit two clouds of points to each other (rotation + translation)."""

    def __init__(self, translation=[0, 0], rotation=0):
        self.t = translation
        self.R = np.array(
            (
                (np.cos(rotation), -np.sin(rotation)),
                (np.sin(rotation), np.cos(rotation)),
            )
        )

    def estimate(self, d1, d2):
        p = d1
        q = d2
        p_ = np.mean(p, axis=0)
        q_ = np.mean(q, axis=0)
        x = p - p_
        y = q - q_
        S = np.dot(x.T, y)
        U, _, V = npl.svd(S)
        d = npl.det(np.dot(V, U.T))
        D = np.identity(2)
        D[1, 1] = d
        R = np.dot(np.dot(V, D), U.T)
        t = q_ - np.dot(R, p_)
        self.t = t
        self.R = R

    def residuals(self, d1, d2):
        res = np.dot(d1, self.R) + self.t - d2
        return np.sqrt(np.power(res[:, 0], 2) + np.power(res[:, 1], 2))

    def __call__(self, d):
        return np.dot(d, self.R) + self.t

    @property
    def rotation(self):
        return np.arctan2(self.R[1, 0], self.R[0, 0])

    @property
    def translation(self):
        return self.t


def fit(fit_array, origin_array, delta, angles):
    com_r = np.sqrt(
        (fit_array[:, 0] - cm(origin_array)[0]) ** 2
        + (fit_array[:, 1] - cm(origin_array)[1]) ** 2
    )
    com_xy = fit_array - cm(origin_array)
    com_angles = np.arccos(com_xy[:, 0] / com_r)

    for i in range(len(com_angles)):
        if com_xy[i, 0] >= 0 and com_xy[i, 1] >= 0:
            com_angles[i] = com_angles[i] - angles
        elif com_xy[i, 0] < 0 and com_xy[i, 1] >= 0:
            com_angles[i] = com_angles[i] - angles
        elif com_xy[i, 0] < 0 and com_xy[i, 1] < 0:
            com_angles[i] = -abs(com_angles[i]) - angles
        elif com_xy[i, 0] >= 0 and com_xy[i, 1] < 0:  # pragma: no branch
            com_angles[i] = -abs(com_angles[i]) - angles

    cm_rot = np.zeros(np.shape(fit_array))
    cm_rot[:, 0], cm_rot[:, 1] = com_r * np.cos(com_angles), com_r * np.sin(com_angles)
    rot = cm_rot + cm(origin_array)
    rottrans = rot - delta

    return rottrans


def read_csv(file_path):
    """Read data from a CSV file and return a dictionary."""
    data = {}
    with open(file_path, mode="r") as file:
        reader = csv.DictReader(file)
        for row in reader:
            feature_label = row["FeatureLabel"]
            output_item = row["OutputItem"]
            actual = float(row["Actual"])
            if feature_label not in data:
                data[feature_label] = {}
            data[feature_label][output_item] = actual
    return data


def csv_con(top_file, bottom_file):
    """Combine data from top and bottom CSV files into an array (mm to µm)."""
    top_data = read_csv(top_file)
    bottom_data = read_csv(bottom_file)

    combined_data = []

    for feature_label, values in top_data.items():
        if feature_label.startswith("N"):  # Top Needle
            combined_data.extend(
                [values.get("Coord_X", 0), values.get("Coord_Y", 0), 0.0]
            )
        elif feature_label.startswith("S"):  # Top Sensor
            combined_data.extend(
                [values.get("Coord_X", 0), values.get("Coord_Y", 0), 0.0]
            )

    for feature_label, values in bottom_data.items():
        if feature_label.startswith("N"):  # Bot Needle
            combined_data.extend(
                [values.get("Coord_X", 0), values.get("Coord_Y", 0), 0.0]
            )
        elif feature_label.startswith("S"):  # Bot Sensor
            combined_data.extend(
                [values.get("Coord_X", 0), values.get("Coord_Y", 0), 0.0]
            )

    combined_data = combined_data[:-1]
    combined_data = [x * 1000 for x in combined_data]  # mm to µm

    today = datetime.date.today()
    combined_data.append(":".join([str(today.day), str(today.month), str(today.year)]))

    timenow = datetime.datetime.now()
    t = timenow.timetuple()
    combined_data.append(":".join([str(t.tm_hour), str(t.tm_min), str(t.tm_sec)]))

    return combined_data


def draw_easy_sensor(p_bax, y, col2, op, lbl):
    for ax in p_bax.axs:
        ax.add_patch(
            patches.Polygon(
                y, closed=True, edgecolor="none", facecolor=col2, alpha=op, label=lbl
            )
        )
    # pass


def calculate_and_plot_metrology(
    top_file_path,
    bottom_file_path,
    output_directory,
    module_name,
    axes_convention="Microscope",
    keep_figure=False,
):
    """
    Core calculation and plotting logic for needle metrology.

    Reads top/bottom sensor CSV files and computes delta_x, delta_y and
    rotation (µrad) of the top sensor with respect to the bottom sensor
    using rigid transforms, saves one metrology overview image, and returns
    the results.

    Returns
    -------
    results : dict
        Keys: delta_x (µm), delta_y (µm), rotation (µrad), and
        image_path. The plot files are written under ``output_directory``.
    """
    if not os.path.exists(output_directory):
        os.makedirs(output_directory, exist_ok=True)

    current_datetime_str = datetime.datetime.now().strftime("%d%m%Y_%H%M%S.%f")
    safe_module_name = re.sub(r"\s+", "", str(module_name))
    outfile_base = os.path.join(
        output_directory, f"{safe_module_name}_{current_datetime_str}_metrology"
    )

    data = csv_con(top_file_path, bottom_file_path)
    data = [float(entry) for entry in data[:-2]]  # Drop date and time

    top = np.array(
        [
            [data[12], data[13]],
            [data[15], data[16]],
            [data[18], data[19]],
            [data[21], data[22]],
        ]
    )
    bot = np.array(
        [
            [data[36], data[37]],
            [data[39], data[40]],
            [data[42], data[43]],
            [data[45], data[46]],
        ]
    )
    top_needle = np.array(
        [
            [data[0], data[1]],
            [data[3], data[4]],
            [data[6], data[7]],
            [data[9], data[10]],
        ]
    )
    bot_needle = np.array(
        [
            [data[24], data[25]],
            [data[27], data[28]],
            [data[30], data[31]],
            [data[33], data[34]],
        ]
    )

    botneedle_cm = cm(bot_needle)
    bot = bot - botneedle_cm
    bot_needle = bot_needle - botneedle_cm
    bot[:, 0], bot_needle[:, 0] = -bot[:, 0], -bot_needle[:, 0]

    bot_copy, bot_needle_copy = copy.deepcopy(bot), copy.deepcopy(bot_needle)
    for i, j in enumerate([1, 0, 3, 2]):
        bot[i], bot_needle[i] = bot_copy[j], bot_needle_copy[j]

    bot = bot + botneedle_cm
    bot_needle = bot_needle + botneedle_cm

    bot_needle_orig_1 = copy.deepcopy(bot_needle[1])
    bot, bot_needle = bot - bot_needle_orig_1, bot_needle - bot_needle_orig_1
    top, top_needle = top - bot_needle_orig_1, top_needle - bot_needle_orig_1

    if axes_convention == "CMS":
        rotation_matrix = np.array([[0, -1], [1, 0]])
        top, bot = np.dot(top, rotation_matrix), np.dot(bot, rotation_matrix)
        top_needle, bot_needle = (
            np.dot(top_needle, rotation_matrix),
            np.dot(bot_needle, rotation_matrix),
        )

    top, bot, bot_needle, top_needle = (
        top / 1000,
        bot / 1000,
        bot_needle / 1000,
        top_needle / 1000,
    )

    r = RigidTransform()
    r.estimate(top_needle, bot_needle)
    delta_cm = cm(bot_needle) - cm(top_needle)

    bot_needle_rottrans = np.array(fit(bot_needle, bot_needle, delta_cm, r.rotation))
    _ = -cm(bot_needle_rottrans) + cm(
        top_needle
    )  # Check alignment of top and bottom needle after corrections

    bot_rottrans = np.array(fit(bot, bot_needle, delta_cm, r.rotation))
    r3 = RigidTransform()
    r3.estimate(top, bot_rottrans)
    delta_cm3 = cm(bot_rottrans) - cm(top)

    cmbott = cm(bot_rottrans)
    top_final = top - cmbott
    bot_rottrans_final = bot_rottrans - cmbott

    # ---- Plotting: sensor-only image ----
    # Fixed figure size (matches the reference output 1267x864 px at dpi=100).
    # Screen-size-derived sizing made fonts render at different relative sizes
    # depending on the monitor detected (interactive) vs. fallback (Flask).
    fig_sensor = plt.figure(figsize=(12.67, 8.64))
    title_str = f"{module_name} (Bottom Sensor as Reference)"
    plt.suptitle(title_str)
    try:
        bax3 = brokenaxes(
            xlims=((-51.6, -50.6), (50.6, 51.6)),
            ylims=((-48, -44), (44, 48)),
            hspace=0.05,
            subplot_spec=0,
        )
    except TypeError:
        bax3 = brokenaxes(
            xlims=((-51.6, -50.6), (50.6, 51.6)),
            ylims=((-48, -44), (44, 48)),
            hspace=0.05,
        )

    if axes_convention == "CMS":
        bax3.set_title(
            "After translational and rotational corrections of needles (CMS defined axes)",
            fontsize=16,
        )
    else:
        bax3.set_title(
            "After translational and rotational corrections of needles (Microscope axes)",
            fontsize=16,
        )

    draw_easy_sensor(bax3, bot_rottrans_final, "g", 0.5, "Bot Sensor")
    draw_easy_sensor(bax3, top_final, "r", 0.3, "Top Sensor")
    bax3.axs[0].legend()

    lbl = (
        "Top-Bottom\nSensor:\n\nRot (μrad):\n"
        + str(np.round(-r3.rotation * 10**6, 1))
        + "\nTrans x,y (µm):\n"
        + str(np.round(delta_cm3[0], 4) * 1000)
        + ", "
        + str(np.round(delta_cm3[1], 4) * 1000)
    )
    m_x, m_y = 50.85, 45.0
    bax3.text(
        m_x,
        m_y,
        lbl,
        fontsize=12,
        color="b",
        bbox=dict(boxstyle="square", edgecolor="none", facecolor="w", alpha=0.3),
    )
    bax3.set_xlabel("X-side in mm", labelpad=26)
    bax3.set_ylabel("Y-side in mm")

    image_path = outfile_base + ".png"
    fig_sensor.savefig(image_path)

    results = {
        "delta_x": np.round(delta_cm3[0] * 1000, 1),
        "delta_y": np.round(delta_cm3[1] * 1000, 1),
        "rotation": np.round(-r3.rotation * 10**6, 1),
        "image_path": image_path,
    }

    if not keep_figure:
        plt.close(fig_sensor)
        fig_sensor = None

    return results


def main():
    """Command-line entry point for needle metrology calculation."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Calculate needle metrology from top/bottom sensor CSV files."
    )
    parser.add_argument("top_file", help="Path to the top sensor CSV file")
    parser.add_argument("bottom_file", help="Path to the bottom sensor CSV file")
    parser.add_argument("output_directory", help="Directory to store output images")
    parser.add_argument(
        "module_name", help="Module name used in plot titles and filenames"
    )
    parser.add_argument(
        "--axes-convention",
        choices=["Microscope", "CMS"],
        default="Microscope",
        help="Axes convention to use (default: Microscope)",
    )
    parser.add_argument(
        "--keep-figure",
        action="store_true",
        help="Keep the matplotlib figures open instead of closing them",
    )
    args = parser.parse_args()

    results = calculate_and_plot_metrology(
        args.top_file,
        args.bottom_file,
        args.output_directory,
        args.module_name,
        axes_convention=args.axes_convention,
        keep_figure=args.keep_figure,
    )

    print("Needle metrology results:")
    for key in ("delta_x", "delta_y", "rotation", "image_path"):
        print(f"  {key}: {results[key]}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
