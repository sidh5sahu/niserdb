"""
batch_sensor_qc.py

Importable module for the 2S Sensor QC pipeline. Given a BATCH_NUMBER, this:

  1. Looks up every sensor in that batch from p1120 (NAME_LABEL, RECORD_LASTUPDATE_USER).
  2. Bulk-fetches IV data (VOLTS / CURRNT_NAMP) from c1700 for the WHOLE batch at once,
     once per run_type (VQC, SQC) — not once per sensor — then splits locally with
     pandas groupby, saves each sensor's CSV, and draws ONE combined IV plot per sensor.
  3. Same bulk-then-split strategy for CV data (VOLTS / CAPCTNC_PFRD) from c1720.
  4. Same bulk-then-split strategy for DEPLETION_VLTG_V from c3960.
  5. Returns a dict keyed by batch_id, one record per sensor, per the schema below.

This mirrors the bulk-query-then-split-locally strategy from download_sensor_iv_bulk.py
instead of querying per sensor: 6 total DB round trips for the whole batch
(1 sensor list + 2 IV + 2 CV + 1 depletion), regardless of batch size, instead of
5 round trips PER sensor.

Designed to be called from another script:

    from batch_sensor_qc import process_batch, login_dca
    rh = login_dca()
    result = process_batch(rh, batch_id="12345", save_folder_dir="./qc_output")

Return shape:

    {
      "<BATCH_ID>": [
        {
          "sensor_id": str,
          "vqc_csv_path": str | None,      # bare filename, e.g. "<sensor>_VQC_IV.csv"
          "sqc_csv_path": str | None,      # (intentional — files are saved flat into
          "iv_plot_path": str | None,      #  save_folder_dir, no per-sensor subfolder,
          "vqc_cv_path": str | None,       #  so only the filename is stored/returned)
          "sqc_cv_path": str | None,
          "cv_plots_path": str | None,
          "Depletion_voltage": float | None,
          "received_time": str | None,
          "VQC_MAX_VOL": float | None,
          "VQC_MAX_CURRENT": float | None,
          "SQC_MAX_VOL": float | None,
          "SQC_MAX_CURRENT": float | None,
        },
        ...
      ]
    }

-----------------------------------------------------------------------------
SCHEMA ASSUMPTIONS (confirmed / defaulted — edit the constants below if wrong)
-----------------------------------------------------------------------------
- p1120.RECORD_LASTUPDATE_USER is used directly as the "received_time" value
  (confirmed: it's a timestamp in this instance, despite the "_USER" suffix).
- c1700 and c1720 both have a PART_NAME_LABEL column directly on them
  (confirmed — no join needed to filter by sensor).
- CONFIRMED: c1700 and c1720 do NOT have RUN_TYPE directly (DB returned
  "Column c.RUN_TYPE not found in table"). RUN_TYPE only exists on `datasets`,
  so VQC/SQC filtering joins c1700/c1720 -> datasets on
  c.CONDITION_DATA_SET_ID = d.ID and filters d.RUN_TYPE. The sensor/batch
  filter goes through a further join to p1120 on PART_NAME_LABEL = NAME_LABEL,
  filtered by BATCH_NUMBER — this is what makes the fetch batch-wide (one query
  for all sensors) instead of per-sensor. If CONDITION_DATA_SET_ID isn't the
  right join column, update JOIN_ID_COLUMN below.
- c3960.PART_NAME_LABEL is assumed to work the same way as c1700/c1720. If a sensor
  has multiple DEPLETION_VLTG_V rows, the FIRST row returned is used (no averaging).
- VQC_MAX_VOL / SQC_MAX_VOL and their _MAX_CURRENT counterparts come from the same
  IV data already fetched for the CSV/plot: abs(VOLTS) sorted ascending, so the
  "max" point is the last (highest |V|) row in that sensor's IV csv, paired with
  its corresponding CURRNT_NAMP — not an independent query.
- Output is FLAT: every sensor's CSVs/plots land directly in save_folder_dir
  (no per-sensor subfolder), disambiguated by the {safe_id}_ filename prefix.
  Returned path fields are bare filenames (not joined with save_folder_dir) —
  intentional, matches the deployed behavior.
"""

import os
import re
import math
import traceback

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mplhep as hep
from rhapi import RhApi

hep.style.use("CMS")

# ============================================================================
# CONFIG — edit here if the real schema differs from the assumptions above
# ============================================================================
FOLDER = "trker_cmsr"

P1120_TABLE = "p1120"
C1700_TABLE = "c1700"   # IV: VOLTS / CURRNT_NAMP
C1720_TABLE = "c1720"   # CV: VOLTS / CAPCTNC_PFRD
C3960_TABLE = "c3960"   # DEPLETION_VLTG_V

PART_LABEL_COLUMN = "PART_NAME_LABEL"   # confirmed direct column on c1700/c1720/c3960
DATASETS_TABLE = "datasets"
JOIN_ID_COLUMN = "CONDITION_DATA_SET_ID"  # c1700/c1720 column that joins to datasets.ID
RUN_TYPE_COLUMN = "RUN_TYPE"            # lives on `datasets`, not on c1700/c1720
RECEIVED_TIME_COLUMN = "RECORD_LASTUPDATE_TIME"  # confirmed timestamp column on p1120

RUN_TYPES = ("VQC", "SQC")

PAGE_SIZE_DEFAULT = 2000


# ============================================================================
# Auth — unchanged from the deployed version, do not modify
# ============================================================================
RHAPI_URL = "https://cmsdca.cern.ch/trk_rhapi"


def login_dca():
    """Authenticate against the DCA rhapi and return a ready-to-use RhApi instance.

    Same interactive pattern used by p1120_sensor_report.py and
    download_sensor_iv_bulk.py, so it's a drop-in replacement if you were
    calling one of those scripts' login() before.

    Constructs ``RhApi(RHAPI_URL, debug=False, sso='login',
    cred_file="credential_dca.txt")`` — i.e. SSO login with credentials
    read from ``credential_dca.txt`` in the working directory — then
    prints the folder list from the API as a login sanity check and returns
    the authenticated instance. Callers (e.g. the ``/create_batch`` route
    in ``app.py``) pass this instance to ``process_batch``. Tests never
    hit the network: ``tests/test_batch_sensor_qc.py`` monkeypatches
    ``RhApi`` in this module with a paging fake at that boundary (the
    vendored ``rhapi.py`` itself is never documented or executed here).
    """
    #two_fa = input("Do you have TWO FACTOR AUTH enabled Y/N: ").strip().lower()
    sso = 'login'
    rh = RhApi(RHAPI_URL, debug=False, sso=sso, cred_file="credential_dca.txt")
    print(rh.folders())
    return rh


# ============================================================================
# Low-level DB helpers
# ============================================================================
def _run_paginated_query(rh, sql, params, columns, page_size=PAGE_SIZE_DEFAULT):
    """Run a paginated SELECT and return a DataFrame with the given column names.

    `columns` must match the SELECT clause order exactly — the API returns rows
    as plain lists, not dicts.
    """
    qid = rh.qid(sql)
    total = rh.count(qid, params=params)
    if total == 0:
        return pd.DataFrame(columns=columns)

    num_pages = math.ceil(total / page_size)
    frames = []
    for page in range(1, num_pages + 1):
        res = rh.data(qid, form="application/json", page=page, pagesize=page_size, params=params)
        frames.append(pd.DataFrame(res["data"], columns=columns))
    return pd.concat(frames, ignore_index=True)


def _sanitize_for_filename(text):
    """Make a sensor id safe for use as a filename component.

    Replaces every run of characters outside ``[A-Za-z0-9_-]`` with an
    underscore, strips leading/trailing underscores, and returns
    ``"unknown"`` if nothing remains.
    """
    text = str(text)
    text = re.sub(r'[^\w\-]+', '_', text)
    return text.strip('_') or 'unknown'


# ============================================================================
# Batch-wide data fetchers (bulk, not per-sensor — see module docstring)
# ============================================================================
def _fetch_sensors_in_batch(rh, batch_id, page_size=PAGE_SIZE_DEFAULT):
    """Return a DataFrame with NAME_LABEL and received_time for every sensor in the batch."""
    sql = (
        f"SELECT p.NAME_LABEL, p.{RECEIVED_TIME_COLUMN} "
        f"FROM {FOLDER}.{P1120_TABLE} p WHERE p.BATCH_NUMBER = :batch_id"
    )
    df = _run_paginated_query(
        rh, sql, params={"batch_id": batch_id},
        columns=["NAME_LABEL", "RECEIVED_TIME"], page_size=page_size,
    )
    return df


def _fetch_batch_condition_data(rh, table, batch_id, run_type, value_column, page_size=PAGE_SIZE_DEFAULT):
    """One bulk fetch of (PART_NAME_LABEL, VOLTS, value_column) for EVERY sensor in the
    batch at once, for a single run_type. Joins straight to p1120 on BATCH_NUMBER so no
    per-sensor filtering/round-trip is needed — split by sensor locally afterward via
    pandas groupby.
    """
    sql = (
        f"SELECT c.{PART_LABEL_COLUMN}, c.VOLTS, c.{value_column} "
        f"FROM {FOLDER}.{table} c "
        f"JOIN {FOLDER}.{DATASETS_TABLE} d ON d.ID = c.{JOIN_ID_COLUMN} "
        f"JOIN {FOLDER}.{P1120_TABLE} p ON p.NAME_LABEL = c.{PART_LABEL_COLUMN} "
        f"WHERE p.BATCH_NUMBER = :batch_id AND d.{RUN_TYPE_COLUMN} = :rtype"
    )
    df = _run_paginated_query(
        rh, sql, params={"batch_id": batch_id, "rtype": run_type},
        columns=["PART_NAME_LABEL", "VOLTS", value_column], page_size=page_size,
    )
    return df


def _fetch_batch_depletion(rh, batch_id, page_size=PAGE_SIZE_DEFAULT):
    """One bulk fetch of (PART_NAME_LABEL, DEPLETION_VLTG_V) for every sensor in the batch."""
    sql = (
        f"SELECT c.{PART_LABEL_COLUMN}, c.DEPLETION_VLTG_V "
        f"FROM {FOLDER}.{C3960_TABLE} c "
        f"JOIN {FOLDER}.{P1120_TABLE} p ON p.NAME_LABEL = c.{PART_LABEL_COLUMN} "
        f"WHERE p.BATCH_NUMBER = :batch_id"
    )
    df = _run_paginated_query(
        rh, sql, params={"batch_id": batch_id},
        columns=["PART_NAME_LABEL", "DEPLETION_VLTG_V"], page_size=page_size,
    )
    return df


def _group_by_sensor(df):
    """dict[sensor_id] -> sub-DataFrame (PART_NAME_LABEL column dropped), or {} if df empty."""
    if df.empty:
        return {}
    return {sid: g.drop(columns=["PART_NAME_LABEL"]).reset_index(drop=True)
            for sid, g in df.groupby("PART_NAME_LABEL")}


# ============================================================================
# Plotting (style matches plot_iv_curve.py exactly — SQC = orange triangle
# scatter, VQC = green circle line — just generalized for IV or CV axes)
# ============================================================================
def _xy_from_df(df, x_col, y_col):
    """Extract x/y arrays from a DataFrame sorted by ascending x.

    Args:
        df: DataFrame holding the curve points.
        x_col: Column name for the x axis (e.g. ``"VOLTS"``).
        y_col: Column name for the y axis (e.g. ``"CURRNT_NAMP"`` or
            ``"CAPCTNC_PFRD"``).

    Returns:
        tuple: ``(x, y)`` float arrays reordered by ascending x.
    """
    x = df[x_col].values.astype(float)
    y = df[y_col].values.astype(float)
    idx = np.argsort(x)
    return x[idx], y[idx]


def _plot_combined(sensor_id, series, xlabel, ylabel, out_path):
    """series = {'SQC': (x, y) or None, 'VQC': (x, y) or None}. Returns out_path or None."""
    have_sqc = series.get("SQC") is not None
    have_vqc = series.get("VQC") is not None

    if not (have_sqc or have_vqc):
        return None

    fig, ax = plt.subplots()

    if have_sqc:
        x, y = series["SQC"]
        ax.scatter(x, y, color="orange", marker="^", label="SQC")
    if have_vqc:
        x, y = series["VQC"]
        ax.plot(x, y, marker='o', color="green", linestyle='-', label="VQC")

    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(f"{sensor_id}")
    #hep.cms.label(ax=ax, label="", com=13.6, data=True)
    ax.legend()

    fig.savefig(out_path)
    plt.close(fig)
    return out_path


# ============================================================================
# Per-sensor pipeline (pure local processing — all data already fetched in bulk)
# ============================================================================
def _process_sensor(sensor_id, received_time, sensor_dir,
                     iv_groups, cv_groups, depletion_lookup):
    """
    iv_groups / cv_groups : {"VQC": {sensor_id: df}, "SQC": {sensor_id: df}}
    depletion_lookup      : {sensor_id: depletion_voltage}
    No DB access happens here — everything was already pulled in bulk by process_batch.

    sensor_dir is where files are actually written (flat — no per-sensor subfolder);
    the record only stores bare filenames (intentional, matches deployed behavior).
    """
    os.makedirs(sensor_dir, exist_ok=True)
    safe_id = _sanitize_for_filename(sensor_id)

    record = {
        "sensor_id": sensor_id,
        "vqc_csv_path": None,
        "sqc_csv_path": None,
        "iv_plot_path": None,
        "vqc_cv_path": None,
        "sqc_cv_path": None,
        "cv_plots_path": None,
        "Depletion_voltage": None,
        "received_time": received_time,
        "VQC_MAX_VOL": None,
        "VQC_MAX_CURRENT": None,
        "SQC_MAX_VOL": None,
        "SQC_MAX_CURRENT": None,
    }

    # ---------------- IV (c1700) ----------------
    iv_series = {}
    for run_type in RUN_TYPES:
        df = iv_groups.get(run_type, {}).get(sensor_id)
        if df is None or df.empty:
            continue

        fname = f"{safe_id}_{run_type}_IV.csv"
        df.to_csv(os.path.join(sensor_dir, fname), index=False)
        if run_type == "VQC":
            record["vqc_csv_path"] = fname
        else:
            record["sqc_csv_path"] = fname

        iv_series[run_type] = _xy_from_df(df, "VOLTS", "CURRNT_NAMP")

    iv_fname = f"{safe_id}_IV.png"
    saved_iv = _plot_combined(sensor_id, iv_series, "Voltage (V)", "Current (nA)",
                               os.path.join(sensor_dir, iv_fname))
    record["iv_plot_path"] = iv_fname if saved_iv else None

    # arrays in iv_series are abs(VOLTS), sorted ascending -> last point = max |V|
    # if "VQC" in iv_series:
    #     v, i = iv_series["VQC"]
    #     record["VQC_MAX_VOL"] = float(v[-1])
    #     record["VQC_MAX_CURRENT"] = float(i[-1])
    # if "SQC" in iv_series:
    #     v, i = iv_series["SQC"]
    #     record["SQC_MAX_VOL"] = float(v[-1])
    #     record["SQC_MAX_CURRENT"] = float(i[-1])
    if "VQC" in iv_series:
        v, i = iv_series["VQC"]
        i_arr = np.asarray(i)
        idx = np.abs(i_arr).argmax()
        record["VQC_MAX_VOL"] = abs(float(v[idx]))
        record["VQC_MAX_CURRENT"] = abs(float(i_arr[idx]))
    if "SQC" in iv_series:
        v, i = iv_series["SQC"]
        i_arr = np.asarray(i)
        idx = np.abs(i_arr).argmax()
        record["SQC_MAX_VOL"] = abs(float(v[idx]))
        record["SQC_MAX_CURRENT"] = abs(float(i_arr[idx]))

    # ---------------- CV (c1720) ----------------
    cv_series = {}
    for run_type in RUN_TYPES:
        df = cv_groups.get(run_type, {}).get(sensor_id)
        if df is None or df.empty:
            continue

        fname = f"{safe_id}_{run_type}_CV.csv"
        df.to_csv(os.path.join(sensor_dir, fname), index=False)
        if run_type == "VQC":
            record["vqc_cv_path"] = fname
        else:
            record["sqc_cv_path"] = fname

        cv_series[run_type] = _xy_from_df(df, "VOLTS", "CAPCTNC_PFRD")

    cv_fname = f"{safe_id}_CV.png"
    saved_cv = _plot_combined(sensor_id, cv_series, "Voltage (V)", "Capacitance (pF)",
                               os.path.join(sensor_dir, cv_fname))
    record["cv_plots_path"] = cv_fname if saved_cv else None

    # ---------------- Depletion voltage (c3960) ----------------
    record["Depletion_voltage"] = depletion_lookup.get(sensor_id)

    return record


# ============================================================================
# Public entry point
# ============================================================================
def process_batch(rh, batch_id, save_folder_dir, page_size=PAGE_SIZE_DEFAULT):
    """
    rh              : an already-authenticated RhApi instance (caller handles login_dca())
    batch_id        : BATCH_NUMBER to look up in p1120
    save_folder_dir : output directory — all sensors' files are written flat here
                       (no per-sensor subfolder), disambiguated by filename prefix

    Returns: { batch_id: [ {sensor record}, ... ] }

    Efficiency note: this makes exactly 6 DB queries total (1 sensor list + 2 IV +
    2 CV + 1 depletion), regardless of how many sensors are in the batch — not
    5 queries per sensor. All per-sensor CSV/plot work below is pure local pandas
    slicing against data already in memory.
    """
    os.makedirs(save_folder_dir, exist_ok=True)

    print(f"[INFO] Looking up sensors for BATCH_NUMBER = {batch_id} ...")
    sensors_df = _fetch_sensors_in_batch(rh, batch_id, page_size=page_size)

    if sensors_df.empty:
        print(f"[WARNING] No sensors found in p1120 for BATCH_NUMBER = {batch_id}")
        return {batch_id: []}

    print(f"[INFO] Found {len(sensors_df)} sensor(s) in batch {batch_id}")

    # ---- bulk fetch everything for the whole batch up front ----
    print("[INFO] Fetching IV data (VQC + SQC) for the whole batch...")
    iv_groups = {}
    for run_type in RUN_TYPES:
        try:
            df = _fetch_batch_condition_data(rh, C1700_TABLE, batch_id, run_type, "CURRNT_NAMP", page_size)
        except Exception as e:
            print(f"[WARNING] Bulk IV/{run_type} fetch failed: {e}")
            df = pd.DataFrame(columns=["PART_NAME_LABEL", "VOLTS", "CURRNT_NAMP"])
        iv_groups[run_type] = _group_by_sensor(df)

    print("[INFO] Fetching CV data (VQC + SQC) for the whole batch...")
    cv_groups = {}
    for run_type in RUN_TYPES:
        try:
            df = _fetch_batch_condition_data(rh, C1720_TABLE, batch_id, run_type, "CAPCTNC_PFRD", page_size)
        except Exception as e:
            print(f"[WARNING] Bulk CV/{run_type} fetch failed: {e}")
            df = pd.DataFrame(columns=["PART_NAME_LABEL", "VOLTS", "CAPCTNC_PFRD"])
        cv_groups[run_type] = _group_by_sensor(df)

    print("[INFO] Fetching depletion voltages for the whole batch...")
    try:
        depletion_df = _fetch_batch_depletion(rh, batch_id, page_size)
        # keep="first" matches the original per-sensor behavior (.iloc[0]) — a plain
        # dict(zip(...)) would silently let a LATER duplicate row overwrite the first,
        # which is what caused 230.0 -> NaN when a sensor had more than one c3960 row.
        depletion_lookup = (
            depletion_df.drop_duplicates(subset="PART_NAME_LABEL", keep="first")
            .set_index("PART_NAME_LABEL")["DEPLETION_VLTG_V"]
            .to_dict()
        )
    except Exception as e:
        print(f"[WARNING] Bulk depletion fetch failed: {e}")
        depletion_lookup = {}

    # ---- now pure local processing, no more DB calls ----
    records = []
    for row in sensors_df.itertuples(index=False):
        sensor_id = row.NAME_LABEL
        received_time = row.RECEIVED_TIME

        print(f"[INFO] ---- Processing sensor: {sensor_id} ----")
        sensor_dir = os.path.join(save_folder_dir)  # flat — intentional, unchanged

        try:
            record = _process_sensor(sensor_id, received_time, sensor_dir,
                                      iv_groups, cv_groups, depletion_lookup)
        except Exception as e:
            print(f"[ERROR] Unexpected failure processing sensor '{sensor_id}': {e}")
            traceback.print_exc()
            record = {
                "sensor_id": sensor_id,
                "vqc_csv_path": None,
                "sqc_csv_path": None,
                "iv_plot_path": None,
                "vqc_cv_path": None,
                "sqc_cv_path": None,
                "cv_plots_path": None,
                "Depletion_voltage": None,
                "received_time": received_time,
                "VQC_MAX_VOL": None,
                "VQC_MAX_CURRENT": None,
                "SQC_MAX_VOL": None,
                "SQC_MAX_CURRENT": None,
            }

        records.append(record)

    print(f"[INFO] Done. Processed {len(records)} sensor(s) for batch {batch_id}.")
    return {batch_id: records}


# ============================================================================
# Standalone CLI (for quick manual testing — normally imported instead)
# ============================================================================
if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Batch sensor QC data pull + plots")
    parser.add_argument("batch_id", help="BATCH_NUMBER to process")
    parser.add_argument("save_folder_dir", help="Output directory")
    parser.add_argument("--page-size", type=int, default=PAGE_SIZE_DEFAULT)
    args = parser.parse_args()

    rh_instance = login_dca()

    result = process_batch(rh_instance, args.batch_id, args.save_folder_dir, page_size=args.page_size)

    out_json = os.path.join(args.save_folder_dir, f"batch_{_sanitize_for_filename(args.batch_id)}_result.json")
    with open(out_json, "w") as f:
        json.dump(result, f, indent=2, default=str)
    print(f"[INFO] Saved result summary: {out_json}")
