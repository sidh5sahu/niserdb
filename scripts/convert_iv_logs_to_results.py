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
from pathlib import Path

from probe_station_logs import convert_rows

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = REPO_ROOT / "DATABASE" / "DB" / "nisers.db"
DEFAULT_IV_DIR = REPO_ROOT / "DATABASE" / "UPLOADS" / "iv_form_resources"

DESCRIPTION = "Convert legacy IV log CSVs referenced by IVTable to IV results CSVs."

SELECT_SQL = """
    SELECT i.id, i.iv_csv AS filename, i.files,
           d.working_datetime, t.temperature, t.humidity
    FROM IVTable i
    LEFT JOIN DateTimeTable d ON d.id = i.date_time_id
    LEFT JOIN TempHumiDewTable t ON t.id = i.temp_humi_dew_id
    WHERE i.id BETWEEN ? AND ?
    ORDER BY i.id
"""

UPDATE_SQL = "UPDATE IVTable SET iv_csv = ?, files = ? WHERE id = ?"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=DESCRIPTION)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--iv-dir", type=Path, default=DEFAULT_IV_DIR)
    parser.add_argument("--start-id", type=int, default=132)
    parser.add_argument("--end-id", type=int, default=200)
    parser.add_argument("--dry-run", action="store_true", help="print the plan; write nothing")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(SELECT_SQL, (args.start_id, args.end_id)).fetchall()
        if not rows:
            print(f"No IVTable rows in id range {args.start_id}..{args.end_id}", file=sys.stderr)
            return 1
        return convert_rows(conn, rows, args.iv_dir, UPDATE_SQL, args.dry_run)
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
