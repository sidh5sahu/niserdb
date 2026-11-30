"""Shared conversion of legacy probe-station logs to IV/HV results CSVs.

A legacy log is two tab-separated columns (#Voltage / Current) written by the
probe station. The results file that the app expects is
VOLTS,CURRNT_NAMP,TEMP_DEGC,RH_PRCNT,TIME.

Used by scripts/convert_iv_logs_to_results.py and
scripts/convert_hv_logs_to_results.py; see either for the CLI.
"""

from __future__ import annotations

import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

LOG_HEADER = "#Voltage\tCurrent"
RESULTS_HEADER = "VOLTS,CURRNT_NAMP,TEMP_DEGC,RH_PRCNT,TIME"
RESULTS_SUFFIX = "_Results.csv"
SECONDS_PER_READING = 2


def read_log(path: Path) -> list[tuple[str, str]]:
    """Returns the (volts, current) tokens of a legacy log, verbatim."""
    lines = [line for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if not lines:
        raise ValueError(f"{path.name}: empty file")
    if lines[0].strip() != LOG_HEADER:
        raise ValueError(f"{path.name}: expected header {LOG_HEADER!r}, got {lines[0]!r}")
    readings = []
    for lineno, line in enumerate(lines[1:], start=2):
        parts = line.split("\t")
        if len(parts) != 2:
            raise ValueError(f"{path.name}:{lineno}: expected 2 tab-separated columns, got {line!r}")
        volts, current = parts[0].strip(), parts[1].strip()
        float(volts)
        float(current)
        readings.append((volts, current))
    if not readings:
        raise ValueError(f"{path.name}: no readings")
    return readings


def build_results(readings, base: datetime, temperature, humidity) -> str:
    """Renders the results CSV; TIME runs from base, +2 s per reading."""
    rows = [RESULTS_HEADER]
    for offset, (volts, current) in enumerate(readings):
        stamp = (base + timedelta(seconds=SECONDS_PER_READING * offset)).strftime("%Y-%m-%d %H:%M:%S")
        rows.append(f"{volts},{current},{float(temperature)!r},{float(humidity)!r},{stamp}")
    return "\n".join(rows) + "\n"


def results_name(log_name: str) -> str:
    """<stem>.csv -> <stem>_Results.csv (logs never contain "Log")."""
    return log_name[: -len(".csv")] + RESULTS_SUFFIX


def log_name(results_file: str) -> str:
    """<stem>_Results.csv -> <stem>.csv."""
    return results_file[: -len(RESULTS_SUFFIX)] + ".csv"


def merged_files(existing, log_file: str) -> str:
    """Appends log_file to the comma-separated files column, keeping order."""
    names = [name.strip() for name in (existing or "").split(",") if name.strip()]
    if log_file not in names:
        names.append(log_file)
    return ",".join(names)


def convert_rows(
    conn: sqlite3.Connection,
    rows,
    upload_dir: Path,
    update_sql: str,
    dry_run: bool = False,
) -> int:
    """Converts every row, all-or-nothing, and returns a process exit code.

    Each row needs the keys id, filename, files, working_datetime, temperature
    and humidity. Nothing is written unless every row validates; the UPDATE
    commits as one transaction and files created by this run are removed if it
    fails.
    """
    planned = []
    errors = []
    skipped = 0
    for row in rows:
        row_id = row["id"]
        legacy = row["filename"]
        if not legacy:
            errors.append(f"id {row_id}: filename is empty")
            continue
        if legacy.endswith(RESULTS_SUFFIX):
            skipped += 1
            continue
        if not legacy.endswith(".csv"):
            errors.append(f"id {row_id}: filename {legacy!r} is not a .csv")
            continue
        if row["working_datetime"] is None or row["temperature"] is None or row["humidity"] is None:
            errors.append(f"id {row_id}: missing DateTimeTable or TempHumiDewTable row")
            continue
        legacy_path = upload_dir / legacy
        if not legacy_path.is_file():
            errors.append(f"id {row_id}: log file not found: {legacy_path}")
            continue
        try:
            readings = read_log(legacy_path)
            text = build_results(
                readings,
                datetime.fromisoformat(str(row["working_datetime"])),
                row["temperature"],
                row["humidity"],
            )
        except ValueError as exc:
            errors.append(f"id {row_id}: {exc}")
            continue
        new_name = results_name(legacy)
        new_path = upload_dir / new_name
        if new_path.exists() and new_path.read_text(encoding="utf-8") != text:
            errors.append(f"id {row_id}: {new_name} already exists with different content")
            continue
        planned.append(
            {
                "id": row_id,
                "legacy": legacy,
                "new_name": new_name,
                "new_path": new_path,
                "text": text,
                "files": merged_files(row["files"], legacy),
                "readings": len(readings),
            }
        )

    if errors:
        for message in errors:
            print(f"ERROR {message}", file=sys.stderr)
        print(f"Aborted: {len(errors)} error(s); nothing was written.", file=sys.stderr)
        return 1

    for item in planned:
        print(
            f"id {item['id']}: {item['legacy']} -> {item['new_name']} "
            f"({item['readings']} readings) files={item['files']}"
        )
    if dry_run:
        print(f"Dry run: {len(planned)} row(s) would be converted, {skipped} already converted.")
        return 0

    written = []
    try:
        for item in planned:
            if not item["new_path"].exists():
                item["new_path"].write_bytes(item["text"].encode("utf-8"))
                written.append(item["new_path"])
        with conn:
            conn.executemany(
                update_sql,
                [(item["new_name"], item["files"], item["id"]) for item in planned],
            )
    except Exception:
        for path in written:
            if path.exists():
                path.unlink()
        raise

    print(f"Converted {len(planned)} row(s), skipped {skipped} already-converted row(s).")
    return 0
