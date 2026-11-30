"""
Helpers for the sensor QC dashboard (IVCVQCTable): reading the IV CSVs,
building the dashboard rows, the per-sensor IV-test lookups used by the
DCA analysis tab, and the "all valid NISER IVs" plot.

The Flask routes live in app.py; this module has no routes and does not
import app.py, so it can be imported from there without a cycle.
"""

import io
import logging
import os

import matplotlib.pyplot as plt
import pandas as pd
from flask import request, url_for
from sqlalchemy import text

from database_tables import IVCVQCTable, SensorTable, db

logger = logging.getLogger(__name__)

DCA_SENSOR_IVCVQC = "./DATABASE/UPLOADS/sensor_qc_dca/"
VOLTS_COL = "VOLTS"
CURRENT_COL = "CURRNT_NAMP"
VOLTS_COL_CANDIDATES = [VOLTS_COL, "Voltage", "VOLTAGE", "volts", "Volts"]
CURRENT_COL_CANDIDATES = [CURRENT_COL, "Current", "CURRENT", "current"]

# "Current at -800 V": the probe station does not always land exactly on
# 800 V (e.g. it reads 799 V), so any point within +-NISER_800V_TOL counts.
NISER_800V_TARGET = 800.0
NISER_800V_TOL = 10.0

# Colours of the NISER curves in the all-IVs plot (the dashboard table uses
# the same list, in the same order).
NISER_MULTI_COLORS = [
    "royalblue",
    "crimson",
    "darkviolet",
    "teal",
    "saddlebrown",
    "dimgray",
]


# ---------------------------------------------------------------------------
# IV CSV files
# ---------------------------------------------------------------------------
def _bare_path(bare_filename):
    """Joins a bare filename (or None) with DCA_SENSOR_IVCVQC. Returns None if no filename."""
    if not bare_filename:
        return None
    return os.path.join(DCA_SENSOR_IVCVQC, bare_filename)


def _extract_assembly_max(csv_path):
    """
    Reads csv_path, finds the row where abs(VOLTS) is largest, and
    returns (VOLTS, CURRNT_NAMP) from that row as (v_max, i_max).
    Raises ValueError if the file has no usable rows.
    """
    df = _load_normalized_csv(csv_path)
    df = df.dropna(subset=[VOLTS_COL, CURRENT_COL])
    if df.empty:
        raise ValueError(f"No usable {VOLTS_COL}/{CURRENT_COL} rows in {csv_path}")

    idx = df[VOLTS_COL].abs().idxmax()
    v_max = abs(float(df.loc[idx, VOLTS_COL]))
    i_max = abs(float(df.loc[idx, CURRENT_COL]))
    return v_max, i_max


def _load_normalized_csv(csv_path):
    """
    Reads csv_path, auto-detects delimiter, strips leading '#'/whitespace
    from headers, and renames the matched volts/current columns to the
    canonical VOLTS_COL / CURRENT_COL names.
    Raises KeyError if neither variant of a required column is found.
    """
    df = pd.read_csv(csv_path, sep=None, engine="python")
    df.columns = [str(c).strip().lstrip("#").strip() for c in df.columns]

    volts_col = next((c for c in VOLTS_COL_CANDIDATES if c in df.columns), None)
    current_col = next((c for c in CURRENT_COL_CANDIDATES if c in df.columns), None)

    if not volts_col or not current_col:
        raise KeyError(
            f"Could not find volts/current columns in {csv_path} "
            f"(found columns: {list(df.columns)})"
        )

    return df.rename(columns={volts_col: VOLTS_COL, current_col: CURRENT_COL})


def _read_xy(csv_path):
    """
    Reads (VOLTS, CURRNT_NAMP) from csv_path for plotting. Returns
    (x, y) as lists, or None if csv_path is None / missing / unusable.
    Never raises — a bad/missing series just gets left off the plot.
    """
    if not csv_path or not os.path.isfile(csv_path):
        return None
    try:
        df = _load_normalized_csv(csv_path)
        df = df.dropna(subset=[VOLTS_COL, CURRENT_COL]).sort_values(VOLTS_COL)
        if df.empty:
            return None
        return df[VOLTS_COL].tolist(), df[CURRENT_COL].tolist()
    except Exception as e:
        logger.warning("Could not read series from %s: %s", csv_path, e)
        return None


# ---------------------------------------------------------------------------
# Current at -800 V
# ---------------------------------------------------------------------------
def _niser_current_800(row):
    """
    |I| (nA) of the NISER assembly IV at -800 V +- NISER_800V_TOL, or None.
    The sync stores the point with the largest |V| (assembly_V_max/I_max).
    If that point is within the window it is the answer; if the IV stopped
    earlier there is no value; if it went past the window, the point closest
    to 800 V is read from the assembly CSV.
    """
    v, i = row.assembly_V_max, row.assembly_I_max
    if v is None or i is None or v < NISER_800V_TARGET - NISER_800V_TOL:
        return None
    if v <= NISER_800V_TARGET + NISER_800V_TOL:
        return i
    return _current_at_800(_read_xy(_bare_path(row.assembly_iv_csv)))


def _current_at_800(xy):
    """|I| of the point closest to |V| = 800 V on curve xy = (V list, I list),
    or None if there is no point within +-NISER_800V_TOL."""
    if not xy or not xy[0]:
        return None
    best = min(zip(*xy), key=lambda p: abs(abs(p[0]) - NISER_800V_TARGET))
    if abs(abs(best[0]) - NISER_800V_TARGET) > NISER_800V_TOL:
        return None
    return abs(float(best[1]))


# ---------------------------------------------------------------------------
# Dashboard rows
# ---------------------------------------------------------------------------
def _row_to_sensor_dict(row):
    """Convert an IVCVQCTable row into the sensor-QC dashboard dict.

    Args:
        row: An `IVCVQCTable` ORM row.

    Returns:
        Dict of sensor QC fields (ids, dates, depletion voltage, max
        currents, CSV/plot paths). Every file path is rewritten to a
        ``sensor_qc_file`` URL (None when empty); the comma-separated
        ``sensor_visuals`` column becomes a list of image URLs.
    """

    def file_url(filename):
        return url_for("sensor_qc_file", filename=filename) if filename else None

    def parse_visuals(sensor_visuals):
        if not sensor_visuals:
            return []
        return [v.strip() for v in sensor_visuals.split(",") if v.strip()]

    return {
        "id": row.id,
        "batch_number": row.batch_id,
        "sensor_id": row.sensor_id,
        "sensor_label": row.sensor_label,
        "received_date": row.received_time,
        "depletion_voltage": row.Depletion_voltage,
        "max_current_vqc": row.VQC_MAX_CURRENT,
        "max_current_sqc": row.SQC_MAX_CURRENT,
        "max_current_niser_assembly": row.assembly_I_max,
        "vqc_csv_path": file_url(row.vqc_csv_path),
        "sqc_csv_path": file_url(row.sqc_csv_path),
        "vqc_cv_path": file_url(row.vqc_cv_path),
        "sqc_cv_path": file_url(row.sqc_cv_path),
        "iv_plot_path": file_url(row.iv_plot_path),
        "cv_plot_path": file_url(row.cv_plots_path),
        # was hardcoded to [] — now built from row.sensor_visuals,
        # joined through sensor_qc_file the same way as every other path.
        "visual_inspection_image_paths": [
            file_url(f) for f in parse_visuals(row.sensor_visuals)
        ],
    }


def _sensor_dca_context():
    """
    Live per-sensor context for the DCA analysis tab, keyed by SensorTable.id:
      - status:        SensorTable.status (read live, so edits in the material
                       receiver show up immediately)
      - iv_dca:        (status, older) per sensor with valid IVTable rows.
                       status is "uploaded" if ANY valid IV test of the sensor
                       has dca_upload_flag (duplicates are kept, one upload per
                       sensor is enough), else "not_uploaded"; older is True
                       when the test in DCA is not the latest one.
                       Sensors without a valid IV test are absent.
      - iv_count:      number of VALID IVTable rows per sensor (>1 = duplicates)
      - modules:       modules the sensor is glued into, from the valid
                       SensorGluingTable rows (top_sensor_id / bottom_sensor_id)
    One query each, no per-row lookups.
    """
    status = {
        sid: st
        for sid, st in db.session.execute(
            text("SELECT id, status FROM SensorTable")
        ).all()
    }
    iv_count = {
        sid: n
        for sid, n in db.session.execute(
            text(
                "SELECT sensor_id, COUNT(*) FROM IVTable WHERE valid = 1 GROUP BY sensor_id"
            )
        ).all()
    }
    iv_dca = {
        sid: ("uploaded" if any_up else "not_uploaded", bool(any_up and not latest_up))
        for sid, any_up, latest_up in db.session.execute(text("""
                SELECT iv.sensor_id, MAX(iv.dca_upload_flag),
                       MAX(CASE WHEN iv.id = latest.id THEN iv.dca_upload_flag END)
                FROM IVTable iv
                JOIN (SELECT sensor_id, MAX(id) AS id FROM IVTable
                      WHERE valid = 1 GROUP BY sensor_id) latest
                  ON latest.sensor_id = iv.sensor_id
                WHERE iv.valid = 1
                GROUP BY iv.sensor_id
                """)).all()
    }
    modules = {}
    for gid, top, bottom, name in db.session.execute(text("""
            SELECT g.id, g.top_sensor_id, g.bottom_sensor_id,
                   COALESCE(NULLIF(g.module_id, ''),
                            (SELECT MAX(m.module_name) FROM ModuleFinalTable m
                             WHERE m.sensor_gluing_id = g.id AND m.valid = 1))
            FROM SensorGluingTable g
            WHERE g.valid = 1
            ORDER BY g.id
            """)).all():
        for sid, pos in ((top, "top"), (bottom, "bottom")):
            # Both SensorGluingTable sensor FKs are NOT NULL, so sid can
            # never be None (AGENTS.md §12).
            if sid is not None:  # pragma: no branch
                modules.setdefault(sid, []).append(
                    {"module": name or f"Sensor gluing #{gid}", "position": pos}
                )
    return status, iv_dca, iv_count, modules


def _dashboard_row(row, ctx):
    """One IVCVQCTable row as the dashboard expects it (ctx = _sensor_dca_context())."""
    status, iv_dca, iv_count, modules = ctx
    d = _row_to_sensor_dict(row)
    d["sensor_status"] = (status.get(row.sensor_id) or "").strip()
    d["iv_dca_status"], d["iv_dca_older"] = iv_dca.get(row.sensor_id, ("none", False))
    d["iv_valid_count"] = iv_count.get(row.sensor_id, 0)
    d["modules"] = modules.get(row.sensor_id, [])
    d["niser_v_max"] = row.assembly_V_max
    d["niser_current_800"] = _niser_current_800(row)
    return d


def _qc_row_payload(row):
    return _dashboard_row(row, _sensor_dca_context())


def _ivcvqc_rows_from_request(max_rows=2000):
    """Reads {"ids": [...IVCVQCTable.id...]} from the JSON body and returns the rows."""
    data = request.get_json(silent=True) or {}
    try:
        ids = [int(i) for i in (data.get("ids") or [])][:max_rows]
    except (TypeError, ValueError):
        ids = []
    if not ids:
        return [], data
    return IVCVQCTable.query.filter(IVCVQCTable.id.in_(ids)).all(), data


# ---------------------------------------------------------------------------
# Per-sensor IV tests (DCA analysis tab)
# ---------------------------------------------------------------------------
def _qc_sensor(qc_id):
    """(IVCVQCTable row, SensorTable row) for qc_id, or (None, None)."""
    row = db.session.get(IVCVQCTable, qc_id)
    # IVCVQCTable.sensor_id is NOT NULL, so the second half of the guard
    # cannot occur with a persisted row (AGENTS.md §12).
    if row is None or row.sensor_id is None:  # pragma: no branch
        return None, None
    return row, db.session.get(SensorTable, row.sensor_id)


def _valid_iv_tests(sensor_pk, iv_folder=None):
    """
    Valid IVTable rows for one sensor, newest (highest id) first.
    With iv_folder (the folder holding the IVTable CSVs) each test also gets
    its curve (x, y), the point of largest |V| (v_max, i_max) and i_800.
    """
    rows = (
        db.session.execute(
            text("""
            SELECT i.id, i.iv_csv, i.dca_upload_flag, i.comment,
                   COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                   COALESCE(u.username, 'Unknown User') AS username,
                   COALESCE(st.station_name, 'Unknown Station') AS station_name,
                   COALESCE(th.temperature, 'N/A') AS temperature,
                   COALESCE(th.humidity, 'N/A') AS humidity
            FROM IVTable i
            LEFT JOIN DateTimeTable d ON i.date_time_id = d.id
            LEFT JOIN UserTable u ON i.user_id = u.id
            LEFT JOIN StationTable st ON i.station_id = st.id
            LEFT JOIN TempHumiDewTable th ON i.temp_humi_dew_id = th.id
            WHERE i.sensor_id = :sid AND i.valid = 1
            ORDER BY i.id DESC
            """),
            {"sid": sensor_pk},
        )
        .mappings()
        .all()
    )
    tests = []
    for r in rows:
        t = dict(r)
        t["dca_upload_flag"] = bool(t["dca_upload_flag"])
        if iv_folder is not None:
            xy = _read_xy(os.path.join(iv_folder, t["iv_csv"])) if t["iv_csv"] else None
            t["x"], t["y"] = xy if xy else ([], [])
            if xy:
                k = max(range(len(xy[0])), key=lambda j: abs(xy[0][j]))
                t["v_max"], t["i_max"] = abs(xy[0][k]), abs(xy[1][k])
            else:
                t["v_max"] = t["i_max"] = None
            t["i_800"] = _current_at_800(xy)
        tests.append(t)
    return tests


def _dca_upload_target(sensor, iv_id=None):
    """
    The valid IV test of the sensor to upload to DCA: test iv_id if given,
    else the latest one. Duplicates are allowed (they are kept in the DB),
    but a sensor is uploaded only once: if any of its valid tests is already
    in DCA nothing more is uploaded.
    Returns (test, None) if it may be uploaded, else (test|None, reason).
    """
    tests = _valid_iv_tests(sensor.id)
    if not tests:
        return None, "No valid NISER IV test."
    uploaded = next((t for t in tests if t["dca_upload_flag"]), None)
    if uploaded:
        which = "" if uploaded is tests[0] else " (an older test)"
        return uploaded, f"IV #{uploaded['id']}{which} is already uploaded to DCA."
    if iv_id is None:
        test = tests[0]
    else:
        test = next((t for t in tests if str(t["id"]) == str(iv_id)), None)
        if test is None:
            return None, f"IV #{iv_id} is not a valid IV test of this sensor."
    if not test["iv_csv"]:
        return test, f"IV #{test['id']} has no CSV file."
    return test, None


def render_iv_all_png(row, tests):
    """
    Same plot as the standard combined IV plot (_plot_combined: raw -V / -I,
    VQC green, SQC orange), but with every test in `tests` (from
    _valid_iv_tests with iv_folder), one colour each, labelled with test id
    and date. Returns the PNG as a BytesIO; nothing is written to disk.
    """
    vqc = _read_xy(_bare_path(row.vqc_csv_path))
    sqc = _read_xy(_bare_path(row.sqc_csv_path))

    fig, ax = plt.subplots()
    try:
        if sqc:
            ax.scatter(sqc[0], sqc[1], color="orange", marker="^", label="SQC")
        if vqc:
            ax.plot(
                vqc[0], vqc[1], marker="o", color="green", linestyle="-", label="VQC"
            )
        for k, t in enumerate(tests):
            if not t["x"]:
                continue
            label = f"NISER #{t['id']} · {t['working_datetime']}"
            if k == 0:
                label += " (latest)"
            if t["dca_upload_flag"]:
                label += " · in DCA"
            ax.plot(
                t["x"],
                t["y"],
                marker="s",
                markersize=4,
                color=NISER_MULTI_COLORS[k % len(NISER_MULTI_COLORS)],
                linestyle="--",
                label=label,
            )
        ax.set_xlabel(VOLTS_COL)
        ax.set_ylabel(CURRENT_COL)
        ax.set_title(f"{row.sensor_label} · {len(tests)} valid NISER IVs")
        if ax.get_legend_handles_labels()[0]:
            ax.legend(fontsize="small")
        else:
            ax.text(
                0.5, 0.5, "No IV data", ha="center", va="center", transform=ax.transAxes
            )
        buf = io.BytesIO()
        fig.savefig(buf, format="png")
    finally:
        plt.close(fig)
    buf.seek(0)
    return buf
