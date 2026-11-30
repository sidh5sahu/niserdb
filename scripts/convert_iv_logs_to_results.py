#!/usr/bin/env python3
"""Convert legacy IV log CSVs referenced by IVTable to IV results CSVs.

For every IVTable row in --start-id .. --end-id, read the tab-separated log
named by iv_csv (DATABASE/UPLOADS/iv_form_resources), write "<stem>_Results.csv"
with VOLTS,CURRNT_NAMP,TEMP_DEGC,RH_PRCNT,TIME, fill TEMP_DEGC/RH_PRCNT from
TempHumiDewTable, start TIME at DateTimeTable.working_datetime and add 2 s per
reading, then append the old log name to files and point iv_csv at the new file.
Original log files are left on disk.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = REPO_ROOT / "DATABASE" / "DB" / "nisers.db"
DEFAULT_IV_DIR = REPO_ROOT / "DATABASE" / "UPLOADS" / "iv_form_resources"

DESCRIPTION = "Convert legacy IV log CSVs referenced by IVTable to IV results CSVs."
LOG_HEADER = "#Voltage\tCurrent"
RESULTS_HEADER = "VOLTS,CURRNT_NAMP,TEMP_DEGC,RH_PRCNT,TIME"
RESULTS_SUFFIX = "_Results.csv"
SECONDS_PER_READING = 2

SELECT_SQL = """
    SELECT i.id, i.iv_csv, i.files,
           d.working_datetime, t.temperature, t.humidity
    FROM IVTable i
    LEFT JOIN DateTimeTable d ON d.id = i.date_time_id
    LEFT JOIN TempHumiDewTable t ON t.id = i.temp_humi_dew_id
    WHERE i.id BETWEEN ? AND ?
    ORDER BY i.id
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=DESCRIPTION)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--iv-dir", type=Path, default=DEFAULT_IV_DIR)
    parser.add_argument("--start-id", type=int, default=132)
    parser.add_argument("--end-id", type=int, default=200)
    parser.add_argument("--dry-run", action="store_true", help="print the plan; write nothing")
    return parser.parse_args()


def read_log(path: Path) -> list[tuple[str, str]]:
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
    rows = [RESULTS_HEADER]
    for offset, (volts, current) in enumerate(readings):
        stamp = (base + timedelta(seconds=SECONDS_PER_READING * offset)).strftime("%Y-%m-%d %H:%M:%S")
        rows.append(f"{volts},{current},{float(temperature)!r},{float(humidity)!r},{stamp}")
    return "\n".join(rows) + "\n"


def merged_files(existing, legacy_name: str) -> str:
    names = [name.strip() for name in (existing or "").split(",") if name.strip()]
    if legacy_name not in names:
        names.append(legacy_name)
    return ",".join(names)


def main() -> int:
    args = parse_args()
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(SELECT_SQL, (args.start_id, args.end_id)).fetchall()
        if not rows:
            print(f"No IVTable rows in id range {args.start_id}..{args.end_id}", file=sys.stderr)
            return 1

        planned = []
        errors = []
        skipped = 0
        for row in rows:
            row_id = row["id"]
            legacy = row["iv_csv"]
            if not legacy:
                errors.append(f"id {row_id}: iv_csv is empty")
                continue
            if legacy.endswith(RESULTS_SUFFIX):
                skipped += 1
                continue
            if not legacy.endswith(".csv"):
                errors.append(f"id {row_id}: iv_csv {legacy!r} is not a .csv")
                continue
            if row["working_datetime"] is None or row["temperature"] is None or row["humidity"] is None:
                errors.append(f"id {row_id}: missing DateTimeTable or TempHumiDewTable row")
                continue
            legacy_path = args.iv_dir / legacy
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
            new_name = legacy[: -len(".csv")] + RESULTS_SUFFIX
            new_path = args.iv_dir / new_name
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
        if args.dry_run:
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
                    "UPDATE IVTable SET iv_csv = ?, files = ? WHERE id = ?",
                    [(item["new_name"], item["files"], item["id"]) for item in planned],
                )
        except Exception:
            for path in written:
                if path.exists():
                    path.unlink()
            raise

        print(f"Converted {len(planned)} row(s), skipped {skipped} already-converted row(s).")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
