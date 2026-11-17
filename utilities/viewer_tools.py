"""Read-model helpers for the workflow viewer pages.

Builds the row dictionaries rendered by ``workflow_viewer.py`` and serves
files from ``DATABASE/UPLOADS``. Everything here is read-only against
``DATABASE/DB/nisers.db`` (the same SQLite file the SQLAlchemy app writes;
baked into ``DB_PATH``): the ``get_*`` helpers open raw ``sqlite3``
connections and only ever run ``SELECT``s, and no function in this module
commits, inserts, updates, or deletes anything.
"""

import os
import sqlite3
import logging
import re
from flask import url_for, send_from_directory, jsonify, render_template, request
from pathlib import Path
import mimetypes
from datetime import datetime
from collections import defaultdict

def process_uploaded_files(file_string, base_url):
    """Split a comma-separated file string into viewer link dicts.

    Read-only helper: turns the raw ``files`` column value stored on a
    workflow row into one dict per filename for template rendering.

    Args:
        file_string: Comma-separated filename list from a DB ``files``
            column; ``None``/empty yields an empty list.
        base_url: URL prefix the download endpoints live under; each
            filename is appended as ``<base_url>/<fname>``.

    Returns:
        List of dicts with keys ``url``, ``name`` and ``mime`` (MIME type
        guessed from the extension, defaulting to
        ``application/octet-stream``).
    """
    file_entries = [f.strip() for f in (file_string or "").split(",") if f.strip()]
    return [
        {
            "url": f"{base_url}/{fname}",
            "name": fname,
            # "ext": Path(fname).suffix.lower(),
            "mime": mimetypes.guess_type(fname)[0] or "application/octet-stream",
        }
        for fname in file_entries
    ]


def process_uploaded_logfiles(file_string, base_url):
    """Like ``process_uploaded_files``, but flattens each name to its basename.

    Read-only helper for log-file links (e.g. DCA upload logs) where the
    stored name may carry a subpath: ``url`` and ``name`` both use
    ``os.path.basename``, so any directory part is dropped.

    Args:
        file_string: Comma-separated filename list from a DB ``files``
            column; ``None``/empty yields an empty list.
        base_url: URL prefix the download endpoints live under.

    Returns:
        List of dicts with keys ``url``, ``name`` and ``mime`` (MIME type
        guessed from the extension, defaulting to
        ``application/octet-stream``).
    """
    file_entries = [f.strip() for f in (file_string or "").split(",") if f.strip()]
    return [
        {
            "url": f"{base_url}/{os.path.basename(fname)}",
            "name": os.path.basename(fname),  # For display
            "mime": mimetypes.guess_type(fname)[0] or "application/octet-stream",
        }
        for fname in file_entries
    ]


def serve_uploaded_file(directory, filename):
    """Serve one uploaded file from ``directory`` as a download response.

    Shared backend for the workflow ``download_*`` endpoints. Read-only; no
    database access.

    Args:
        directory: Filesystem directory holding the file (one of the
            ``DATABASE/UPLOADS/...`` folder constants).
        filename: Name of the file to serve.

    Returns:
        ``send_from_directory`` response (``200``); attachment unless the
        query string contains ``inline=1``, which forces inline rendering.
        ``("File Not Found", 404)`` when the file does not exist.
    """
    file_path = os.path.join(directory, filename)
    if not os.path.exists(file_path):
        return "File Not Found", 404

    inline = request.args.get("inline") == "1"
    return send_from_directory(directory, filename, as_attachment=not inline)


MATERIAL_UPLOAD_FOLDER = "DATABASE/UPLOADS/material_receiver_resources/"
IV_UPLOAD_FOLDER = "DATABASE/UPLOADS/iv_form_resources/"
HV_UPLOAD_FOLDER = "DATABASE/UPLOADS/hv_form_resources/"
NEEDLE_METROLOGY_UPLOAD_FOLDER = "DATABASE/UPLOADS/needle_metrology_resources/"
SKELETON_TEST_UPLOAD_FOLDER = "DATABASE/UPLOADS/skeleton_test_resources/"
HYBRID_GLUING_UPLOAD_FOLDER = "DATABASE/UPLOADS/hybrid_gluing_resources/"
MODULE_ENCAPSULATION_UPLOAD_FOLDER = "DATABASE/UPLOADS/module_encapsulation_resources/"
SENSOR_GLUING_UPLOAD_FOLDER = "DATABASE/UPLOADS/sensor_gluing_resources/"
KAPTON_GLUING_UPLOAD_FOLDER = "DATABASE/UPLOADS/kapton_gluing_resources/"
ELOG_UPLOAD_FOLDER = "DATABASE/UPLOADS/elog_resources/"
SENSOR_HV_TAIL_BONDING_UPLOAD_FOLDER = (
    "DATABASE/UPLOADS/sensor_hv_tail_bonding_resources/"
)
SENSOR_HV_TAIL_PULL_TEST_UPLOAD_FOLDER = (
    "DATABASE/UPLOADS/sensor_hv_tail_pull_test_resources/"
)

SENSOR_HV_TAIL_ENCAPSULATION_UPLOAD_FOLDER = (
    "DATABASE/UPLOADS/sensor_hv_tail_encapsulation_resources/"
)
NOISE_TEST_UPLOAD_FOLDER = "DATABASE/UPLOADS/noise_test_resources/"
WIRE_BONDING_UPLOAD_FOLDER = "DATABASE/UPLOADS/wire_bonding_resources"
PULL_TEST_UPLOAD_FOLDER = "DATABASE/UPLOADS/pull_test_resources/"
BURNIN_TEST_UPLOAD_FOLDER = "DATABASE/UPLOADS/burnin_test_resources/"

DB_PATH = "DATABASE/DB/nisers.db"

DCA_LOGS_SENSOR_IV = "DATABASE/UPLOADS/dca_logs/sensor_iv/"
DCA_LOGS_SENSOR_GLUING = "DATABASE/UPLOADS/dca_logs/sensor_gluing/"
DCA_LOGS_MODULE_METROLOGY = "DATABASE/UPLOADS/dca_logs/module_metrology/"
DCA_LOGS_HYBRID_GLUING = "DATABASE/UPLOADS/dca_logs/hybrid_gluing/"
DCA_LOGS_PULL_TEST = "DATABASE/UPLOADS/dca_logs/pull_test/"
DCA_LOGS_NOISE_TEST = "DATABASE/UPLOADS/dca_logs/noise_test/"
DCA_LOGS_NEEDLE_METROLOGY = "DATABASE/UPLOADS/dca_logs/module_metrology/"

_MISALIGNED_MODULE_NAMES = set()


def split_module_name(module_name: str):
    """Split a 2S module name into a CP-serial prefix and a serial suffix.

    Read-only helper for grouping table rows (e.g. in the module process
    summary) into per-module chunks. Names matching ``2S_18_<x>-NIS…`` are a
    special case returning the fixed prefix ``"2S_18_C_NIS-"`` with the full
    name unchanged. Otherwise the name is split at the last ``"-"``, or at a
    trailing run of digits when there is no dash.

    Side effect: names that cannot be split anywhere are remembered in the
    module-level ``_MISALIGNED_MODULE_NAMES`` set (process-lifetime cache)
    so later calls short-circuit to ``("", module_name)``.

    Args:
        module_name: Full module name string, e.g. ``"2S_18_C_NIS-101"``.
            Falsy or non-string input returns ``("", input)`` unchanged.

    Returns:
        Tuple ``(prefix, suffix)``; ``("", module_name)`` when the name is
        empty, cached as misaligned, or has no split point.
    """
    if not module_name or not isinstance(module_name, str):
        return "", module_name

    if module_name in _MISALIGNED_MODULE_NAMES:
        return "", module_name

    if re.match(r"^2S_18_[^_]+-NIS", module_name or ""):
        return "2S_18_C_NIS-", module_name

    if "-" in module_name:
        prefix, suffix = module_name.rsplit("-", 1)
        return f"{prefix}-", suffix or module_name

    match = re.search(r"(\d+)$", module_name or "")
    if match:
        suffix = match.group(1)
        prefix = module_name[: -len(suffix)]
        return prefix, suffix

    _MISALIGNED_MODULE_NAMES.add(module_name)
    return "", module_name


def get_station_info_for_viewer(page: int = 1, per_page: int = 25):
    """Fetch one page of station rows for the viewer's station list.

    Read-only: opens a raw ``sqlite3`` connection to ``DB_PATH``
    (``DATABASE/DB/nisers.db``), runs two ``SELECT``s against
    ``StationTable`` (joined to ``DateTimeTable`` for
    ``working_datetime``/``record_insertion_datetime``, ``N/A`` when the join
    misses), and closes the connection. Never writes.

    Args:
        page: 1-based page number; values below 1 are clamped to 1.
        per_page: Rows per page; values below 1 are reset to 25.

    Returns:
        Tuple ``(station_info, total_records)``: the page's rows as dicts
        (keys ``id``, ``station_name``, ``station_location``, ``comment``,
        ``date_time_id``, ``files``, ``is_active``, ``valid``, ``user_id``,
        ``working_datetime``, ``record_insertion_datetime``) ordered by
        working datetime (newest first) then id, and the total row count of
        ``StationTable``. On an ``sqlite3.Error`` the error is printed and
        ``([], 0)``-style empties are returned.
    """
    import sqlite3

    if page < 1:
        page = 1
    if per_page < 1:
        per_page = 25

    offset = (page - 1) * per_page

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    station_info = []
    total_records = 0

    try:
        cursor.execute("SELECT COUNT(*) FROM StationTable")
        total_records = cursor.fetchone()[0] or 0

        cursor.execute(
            """
            SELECT i.id, i.station_name, i.station_location, i.comment, i.date_time_id, i.files, i.is_active, i.valid, i.user_id,
               COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
               COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime
            FROM StationTable i
            LEFT JOIN DateTimeTable d ON i.date_time_id = d.id
            ORDER BY d.working_datetime DESC, i.id DESC
            LIMIT ? OFFSET ?
        """,
            (per_page, offset),
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]

        for row in results:
            data = dict(zip(columns, row))
            station_info.append(data)

    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    return station_info, total_records


def get_material_receiver_data():
    """
    Fetch material receiver data from MaterialReceivingCommonTable and return it as a list of dictionaries.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    material_receivers = []

    try:
        cursor.execute(
            """
            SELECT
                i.id AS test_id,
                i.received_from,
                i.po_number,
                i.material_name,
                i.files AS test_files,
                i.comment as test_comment,
                i.valid,

                COALESCE(u.username, 'Unknown User') AS username,
                COALESCE(th.temperature, 'N/A') AS temperature,
                COALESCE(th.humidity, 'N/A') AS humidity,
                COALESCE(th.dew_point, 'N/A') AS dew_point,
                COALESCE(st.station_name, 'Unknown Station') AS station_name,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,

                CASE
                    WHEN EXISTS (SELECT 1 FROM SensorTable s WHERE s.material_receiver_common_id = i.id) THEN 'Sensor'
                    WHEN EXISTS (SELECT 1 FROM FEHTable f WHERE f.material_receiver_common_id = i.id) THEN 'FEH'
                    WHEN EXISTS (SELECT 1 FROM SEHTable s WHERE s.material_receiver_common_id = i.id) THEN 'SEH'
                    WHEN EXISTS (SELECT 1 FROM GlueTable g WHERE g.material_receiver_common_id = i.id) THEN 'Glue'
                    WHEN EXISTS (SELECT 1 FROM VTRxTable v WHERE v.material_receiver_common_id = i.id) THEN 'VTRx'
                    WHEN EXISTS (SELECT 1 FROM MainBridgeTable m WHERE m.material_receiver_common_id = i.id) THEN 'Main Bridge'
                    WHEN EXISTS (SELECT 1 FROM StumpBridgeTable sb WHERE sb.material_receiver_common_id = i.id) THEN 'Stump Bridge'
                    WHEN EXISTS (SELECT 1 FROM KaptonStripsTable k WHERE k.material_receiver_common_id = i.id) THEN 'Kapton Tapes'
                    WHEN EXISTS (SELECT 1 FROM WireBonderWedgeToolTable w WHERE w.material_receiver_common_id = i.id) THEN 'Wire Bonder'
                    WHEN EXISTS (SELECT 1 FROM JigTable j WHERE j.material_receiver_common_id = i.id) THEN 'Add Jig Id'
                    WHEN EXISTS (SELECT 1 FROM GroundBalancerTable gb WHERE gb.material_receiver_common_id = i.id) THEN 'Ground Balancer'
                    WHEN EXISTS (SELECT 1 FROM OtherTable o WHERE o.material_receiver_common_id = i.id) THEN 'Others'
                    ELSE 'Unknown'
                END AS category

            FROM MaterialReceivingCommonTable i
            LEFT JOIN DateTimeTable d ON i.date_time_id = d.id
            LEFT JOIN UserTable u ON i.user_id = u.id
            LEFT JOIN TempHumiDewTable th ON i.temp_humi_dew_id = th.id
            LEFT JOIN StationTable st ON i.station_id = st.id
            WHERE i.valid = 1
            ORDER BY d.working_datetime DESC
            """
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]

        for row in results:
            data = dict(zip(columns, row))
            data["all_files"] = process_uploaded_files(
                data.get("test_files"), base_url="/download_material_file"
            )
            material_receivers.append(data)

    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    return material_receivers

# Dead duplicate of the entries-based compress_consecutive below: shadowed,
# no caller anywhere in the repo (root AGENTS.md §12 duplicate-definition bug).
def compress_consecutive(lst):  # pragma: no cover
    """Collapse runs of repeated equal items, dropping every second duplicate.

    Dead code: this list-based variant is shadowed by the entries-based
    ``compress_consecutive`` defined later in this module and has no caller.
    Behaviour as written: for each run of equal consecutive items, keeps
    the 1st, 3rd, 5th, ... occurrences (odd positions within the run).

    Args:
        lst: List of comparable items; empty/None yields ``[]``.

    Returns:
        New list with every second occurrence of each consecutive run
        removed.
    """
    if not lst:
        return []

    result = []
    prev = object()
    count = 0

    for item in lst:
        if item == prev:
            count += 1
        else:
            prev = item
            count = 1

        if count % 2 == 1:
            result.append(item)

    return result

TABLE_ID_COLUMNS = {
    "FEHTable": "feh_id",
    "SEHTable": "seh_id",
    "SensorTable": "sensor_id",
    "VTRxTable": "vtrx_id",
    "ModuleCarrierTable": "module_carrier_id",
    "GroundBalancerTable": "ground_balancer_id",
    "GlueTable": "glue_batch_id",
    "KaptonStripsTable": "kapton_id",
    "BondWireTable": "spool_id",
    "WireBonderWedgeToolTable": "wedge_tool_id",
    "MainBridgeTable": "main_bridge_id",
    "StumpBridgeTable": "stump_bridge_id",
    "JigTable": "name",
}


def strip_invalidated_lines(parent_history):
    """
    Drop any line starting with "Invalidate" together with the line
    immediately before it -- the entry that Invalidate line is
    cancelling. The Invalidate line itself is dropped too, since it
    isn't an Attach/Detach event and has nothing for the regex to match.

    e.g.:
        Attach in <SensorGluingTable|49> 2S_18_5_NIS-10042 at 2025-09-08 16:15
        Invalidate <SensorGluingTable|49> at 2025-09-08 16:20
        Attach in <SensorGluingTable|50> 2S_18_5_NIS-10042 at 2025-09-09 16:15

    becomes:
        Attach in <SensorGluingTable|50> 2S_18_5_NIS-10042 at 2025-09-09 16:15

    Note: if two Invalidate lines appear back-to-back (or right after
    another Invalidate has already popped the buffer), there's no
    "previous line" left to remove -- that's a no-op, not an error.
    """
    lines = [l for l in parent_history.splitlines() if l.strip()]
    cleaned = []
    for line in lines:
        if line.strip().startswith("Invalidate"):
            if cleaned:
                cleaned.pop()  # remove the line this Invalidate cancels
            continue          # and drop the Invalidate line itself
        cleaned.append(line)
    return cleaned


def parse_history_entries(parent_history, capture_ref=False):
    """
    Parse raw parent_history text into a list of dicts, one per surviving
    line: {"letter": "A" or "D", "ref": <gluing-table row id or None>, "name": <part name>}

    Invalidated lines are stripped first via strip_invalidated_lines() --
    both the Invalidate line and the entry it cancels are removed before
    any Attach/Detach parsing happens, so an invalidated attach never
    reaches compress_consecutive() at all.

    "letter" is the first letter of the action word ("Attach"/"Detach"),
    captured explicitly instead of being discarded -- this is what lets
    compress_consecutive() tell a real Attach/Detach pair apart from two
    unrelated Attach events that merely reference the same part name.

    capture_ref=True also pulls out the numeric row id inside <Table|123>,
    needed by callers (e.g. the FEHTable/SEHTable branch) that look up
    that id in another table afterwards.
    """
    cleaned_text = "\n".join(strip_invalidated_lines(parent_history))

    if capture_ref:
        pattern = re.compile(r'(Attach|Detach)\s+in\s+<[^|>]+\|(\d+)>\s+(.*?)\s+at')
    else:
        pattern = re.compile(r'(Attach|Detach)\s+in\s+<[^>]+>\s+(.*?)\s+at')

    entries = []
    for m in pattern.finditer(cleaned_text):
        if capture_ref:
            action, ref, name = m.groups()
        else:
            action, name = m.groups()
            ref = None

        entries.append({"letter": action[0], "ref": ref, "name": name.strip()})
    return entries

def compress_consecutive(entries):
    """
    entries: list of dicts from parse_history_entries(), each with a "letter"
             key of "A" or "D".

    Stack-based pairing: an "A" is only cancelled by an immediately
    following "D" -- i.e. a genuine attach -> detach cycle. Two "A"s (or
    two "D"s) back to back are NOT collapsed against each other; each is a
    distinct, still-unresolved event and both are kept.
    """
    if not entries:
        return []

    stack = []
    for e in entries:
        if stack and stack[-1]["letter"] == "A" and e["letter"] == "D":
            stack.pop()
        else:
            stack.append(e)

    return stack


def get_id_and_name_and_parent_history(table, ids):
    """Fetch ``id``, name column and ``parent_history`` for given row ids.

    Read-only: one ``SELECT ... WHERE id IN (...)`` against ``table`` on
    ``DB_PATH``; never writes. The name column is taken from
    ``TABLE_ID_COLUMNS`` (default ``"id"``).

    Args:
        table: Inventory table name (a key of ``TABLE_ID_COLUMNS``).
        ids: Row ids to fetch; empty/None returns ``[]`` without querying.

    Returns:
        List of ``(id, name_value, parent_history)`` tuples as fetched
        (order unspecified).
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    id_column = TABLE_ID_COLUMNS.get(table, "id")

    if not ids:
        return []

    placeholders = ",".join("?" for _ in ids)

    try:
        cursor.execute(
            f"""
            SELECT id, {id_column}, parent_history
            FROM {table}
            WHERE id IN ({placeholders})
            """,
            ids,
        )
        final_list = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    return final_list

def get_undetached_ids(table):
    """List the row ids of parts still marked as used in ``table``.

    Read-only: one ``SELECT id FROM <table> WHERE used = True`` on
    ``DB_PATH``; never writes. "used" is the consume flag set when a part
    has been attached into an assembly.

    Args:
        table: Inventory table name with a ``used`` column.

    Returns:
        List of integer row ids with ``used`` set. If an ``sqlite3.Error``
        occurs the error is printed and ``results`` from the failed frame
        is returned (``[]`` when the query never produced rows). Note the
        variable is only defined in the ``try`` block on success.
    """
    conn= sqlite3.connect(DB_PATH)
    cursor= conn.cursor()
    try:
        cursor.execute(f"""
        SELECT id from {table}
        WHERE used= True;
        """)
        result= cursor.fetchall()
        results= [r[0] for r in result]
    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()
    return results

def get_id_from_name(name, table):
    """Look up the row id of one part by its name column.

    Read-only: one ``SELECT id FROM <table> WHERE <name column> = ?`` on
    ``DB_PATH``; never writes. The name column is taken from
    ``TABLE_ID_COLUMNS`` (default ``"name"``).

    Args:
        name: Part name to match exactly.
        table: Inventory table name (a key of ``TABLE_ID_COLUMNS``).

    Returns:
        Integer row id of the first matching row, or ``None`` when nothing
        matches or an ``sqlite3.Error`` occurred (the error is printed).
    """
    conn= sqlite3.connect(DB_PATH)
    cursor= conn.cursor()
    table_id = TABLE_ID_COLUMNS.get(table, "name")
    result = None
    try:
        cursor.execute(f"""
        SELECT id from {table}
        where {table_id}= ?;
        """, (name,))
        results= cursor.fetchall()
        if results:
            result = results[0][0]
    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()
    return result

def get_part_history_table(table):    #table is just a string, specifically "«name of the table»"
    """
    Output shape is now the same for every table: a list of
        (row_id, current, name_val, previous)
    where:
        - row_id / name_val sit at indices 0 / 2, same as before, so the
          template's id-cell / name-cell lookups don't need to change.
        - current is a single displayable value (str) or None.
        - previous is a list of displayable values, already in the
          order the page wants to show them (most-recent-previous
          first, i.e. descending) -- the template just loops over it.

    Per row, the raw parent_history is turned into "current" / "previous"
    like this:
        1. parse_history_entries() strips Invalidate/Attach pairs and
           parses what's left into {"letter": "A"/"D", "ref", "name"} dicts.
        2. Every remaining "D" (Detach) entry is dropped outright -- no
           pairing/cancellation, just keep the Attaches.
        3. The table's own `used` column decides the split:
             used truthy  -> last Attach is "current", the rest (in
                              descending order) are "previous"
             used falsy   -> "current" is left blank (None), and *all*
                              surviving Attaches are dumped into
                              "previous" (in descending order)
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    final_list = []
    id_column = TABLE_ID_COLUMNS.get(table, "id")
    try:
        if table in ("ModuleCarrierTable", "SensorTable", "MainBridgeTable", "StumpBridgeTable"):
            cursor.execute(f"""
                SELECT parent_history, id, {id_column}, used
                FROM {table}
                WHERE parent_history IS NOT NULL
            """)
            results = cursor.fetchall()

            for parent_history, row_id, name_val, used in results:
                entries = parse_history_entries(parent_history, capture_ref=False)
                names = [e["name"] for e in entries if e["letter"] == "A"]

                if used:
                    current = names[-1] if names else None
                    previous = list(reversed(names[:-1]))
                else:
                    current = None
                    previous = list(reversed(names))

                final_list.append((row_id, current, name_val, previous))

        elif table in ("FEHTable", "SEHTable", "GroundBalancerTable", "VTRxTable"):
            cursor.execute(f"""
                SELECT parent_history, id, {id_column}, used
                FROM {table}
                WHERE parent_history IS NOT NULL
            """)
            results = cursor.fetchall()

            for parent_history, row_id, name_val, used in results:
                entries = parse_history_entries(parent_history, capture_ref=True)
                attach_only = [e for e in entries if e["letter"] == "A"]

                formatted = []
                for e in attach_only:
                    cursor.execute("""
                        SELECT module_id
                        FROM HybridGluingTable
                        WHERE skeleton_id = ?
                    """, (e["ref"],))
                    result = cursor.fetchone()
                    module_id = result[0] if result else None
                    formatted.append(f"{module_id} --> {e['name']}")

                if used:
                    current = formatted[-1] if formatted else None
                    previous = list(reversed(formatted[:-1]))
                else:
                    current = None
                    previous = list(reversed(formatted))

                final_list.append((row_id, current, name_val, previous))
        else:
            pass
    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()
    return final_list

def download_material_receiver_file(filename):
    """
    Route to download files from the Material Receiver upload folder.
    """
    return serve_uploaded_file(MATERIAL_UPLOAD_FOLDER, filename)


def get_kapton_gluing_data():
    """Fetch all Kapton gluing workflow rows as viewer row dicts.

    Read-only: one joined ``SELECT`` over ``KaptonGluingTable`` (users,
    sensor, sensor-gluing module link, jig, glue batches, station,
    environment and date/time joins; unknown names coalesced to
    ``"Unknown ..."`` labels, dates formatted ``%Y-%m-%d %H:%M`` or
    ``"N/A"``), ordered newest working datetime first. Every row gets an
    ``all_files`` key built by ``process_uploaded_files`` for the
    ``/download_kapton_gluing_file`` endpoints; the fetched ``valid`` flag
    travels through for the viewer to filter invalidated rows. Never
    writes.

    Returns:
        List of row dicts, one per KaptonGluingTable row (including
        invalidated ones); ``[]`` on ``sqlite3.Error`` (error printed).
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    kapton_gluing_tests = []

    try:
        cursor.execute(
            """
            SELECT
                kg.id,
                strftime('%Y-%m-%d %H:%M', kg.glue_prepared_at) AS glue_prepared_at,
                kg.cooling_point,
                kg.files,
                kg.comment,
                kg.date_time_id AS test_date_time_id,
                kg.user_id,
                kg.temp_humi_dew_id,
                kg.sensor_id,
                kg.glue_part_A_id,
                kg.glue_part_B_id,
                kg.kapton_long_strips_id,
                kg.kapton_short_strips_id,
                kg.jig_id,
                kg.station_id,
                kg.valid,
                s.sensor_position,
                s.sensor_orientation,
                th.temperature, th.dew_point, th.humidity,
                COALESCE(u.username, 'Unknown User') AS username,
                COALESCE(s.sensor_id, 'Unknown Sensor') AS sensor_name,
                COALESCE(j.name, 'Unknown Jig') AS jig_name,
                COALESCE(gA.glue_batch_id, 'Unknown Glue Batch A') AS glue_part_A_batch,
                COALESCE(gB.glue_batch_id, 'Unknown Glue Batch B') AS glue_part_B_batch,
                COALESCE(st.station_name, 'Unknown Station') AS station_name,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,
                COALESCE(sg.module_id, '') AS module_id
            FROM KaptonGluingTable kg
            LEFT JOIN UserTable u ON kg.user_id = u.id
            LEFT JOIN SensorTable s ON kg.sensor_id = s.id
            LEFT JOIN SensorGluingTable sg
                   ON sg.valid = 1 AND (sg.top_sensor_id = s.id OR sg.bottom_sensor_id = s.id)
            LEFT JOIN JigTable j ON kg.jig_id = j.id
            LEFT JOIN GlueTable gA ON kg.glue_part_A_id = gA.id
            LEFT JOIN GlueTable gB ON kg.glue_part_B_id = gB.id
            LEFT JOIN StationTable st ON kg.station_id = st.id
            LEFT JOIN TempHumiDewTable th ON kg.temp_humi_dew_id = th.id
            LEFT JOIN DateTimeTable d ON kg.date_time_id = d.id
            ORDER BY d.working_datetime DESC
        """
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        print("Columns Retrieved in Kapton Gluing:", columns)
        print("Total Records Retrieved:", len(results))

        for row in results:
            data = dict(zip(columns, row))
            data["all_files"] = process_uploaded_files(
                data.get("files"), base_url="/download_kapton_gluing_file"
            )
            kapton_gluing_tests.append(data)

    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    return kapton_gluing_tests


def download_kapton_gluing_file(filename):
    """
    Route to download files from the Kapton Gluing upload folder.
    """
    return serve_uploaded_file(KAPTON_GLUING_UPLOAD_FOLDER, filename)

def title_case_to_snake_case(s):
    """
    Insert an underscore before any uppercase letter that is followed by a lowercase letter,
    or before any uppercase letter that is preceded by a lowercase letter.
    Then convert the whole string to lowercase.
    """
    if "VTRx" in s:
        s = s.replace("VTRx", "vtrx")
    name = re.sub('(.)([A-Z][a-z]+)', r'\1_\2', s)
    return re.sub('([a-z0-9])([A-Z])', r'\1_\2', name).lower()

def get_sensor_hv_tail_encapsulation():
    """
    Fetch Sensor HV Tail Encapsulation data and return it as a list of dictionaries.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    sensor_hv_tail_encapsulations = []

    try:
        cursor.execute(
            """
            SELECT
                se."id" AS test_id, strftime('%Y-%m-%d %H:%M', se.glue_prepared_at) AS glue_prepared_at,
                COALESCE(se.comment, 'No Comment') AS test_comment,
                COALESCE(se.files, '') AS test_files,
                se.date_time_id AS test_date_time_id, se.user_id AS test_user_id,
                se.temp_humi_dew_id AS test_temp_humi_dew_id,
                se.sensor_id AS test_sensor_id, se.jig_id AS test_jig_id,
                se.glue_part_A_id AS test_glue_part_A_id, se.valid,
                se.glue_part_B_id AS test_glue_part_B_id, se.station_id AS test_station_id,
                s.sensor_position, s.sensor_orientation,

                COALESCE(s.sensor_id, 'Unknown Sensor') AS sensor_name,
                COALESCE(j.name, 'Unknown Jig') AS jig_name,
                COALESCE(gA.glue_batch_id, 'Unknown Glue A') AS glue_part_A_batch,
                COALESCE(gB.glue_batch_id, 'Unknown Glue B') AS glue_part_B_batch,
                COALESCE(st.station_name, 'Unknown Station') AS station_name,
                COALESCE(u.username, 'Unknown User') AS username,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,
                COALESCE(th.temperature, 'N/A') AS temperature,
                COALESCE(th.humidity, 'N/A') AS humidity,
                COALESCE(th.dew_point, 'N/A') AS dew_point,
                COALESCE(sg.module_id, '') AS module_id


            FROM SensorHVTailEncapsulationTable se
            LEFT JOIN DateTimeTable d ON se.date_time_id = d.id
            LEFT JOIN SensorTable s ON se.sensor_id = s.id
            LEFT JOIN SensorGluingTable sg
                   ON sg.valid = 1 AND (sg.top_sensor_id = s.id OR sg.bottom_sensor_id = s.id)
            LEFT JOIN JigTable j ON se.jig_id = j.id
            LEFT JOIN GlueTable gA ON se.glue_part_A_id = gA.id
            LEFT JOIN GlueTable gB ON se.glue_part_B_id = gB.id
            LEFT JOIN StationTable st ON se.station_id = st.id
            LEFT JOIN UserTable u ON se.user_id = u.id
            LEFT JOIN TempHumiDewTable th ON se.temp_humi_dew_id = th.id
            ORDER BY d.working_datetime DESC
        """
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        for row in results:
            data = dict(zip(columns, row))
            data["all_files"] = process_uploaded_files(
                data.get("test_files"),
                base_url="/download_sensor_hv_tail_encapsulation_file",
            )

            sensor_hv_tail_encapsulations.append(data)

    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    print(f"Total Records Retrieved: {len(sensor_hv_tail_encapsulations)}")
    return sensor_hv_tail_encapsulations


def download_sensor_hv_tail_encapsulation_file(filename):
    """
    Route to download files from the Sensor HV Tail Encapsulation upload folder.
    """
    return serve_uploaded_file(SENSOR_HV_TAIL_ENCAPSULATION_UPLOAD_FOLDER, filename)

def get_sensor_hv_tail_pull_test():
    """
    Fetch Sensor HV Tail Pull Test data from SensorHVTailPullTestTable and return it as a list of dictionaries.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    sensor_hv_tail_pull_tests = []

    try:
        cursor.execute(
            """
            SELECT
                pt.id AS test_id,
                pt.comment AS test_comment,
                COALESCE(pt.files, '') AS test_files,
                pt.excel_file,
                pt.status,
                pt.status_history,
                pt.valid,
                pt.date_time_id AS test_date_time_id,
                pt.user_id AS test_user_id,
                pt.temp_humi_dew_id AS test_temp_humi_dew_id,
                pt.sensor_id AS test_sensor_id,
                pt.jig_id AS test_jig_id,
                pt.station_id AS test_station_id,
                s.sensor_position,
                s.sensor_orientation,

                COALESCE(s.sensor_id, 'Unknown Sensor') AS sensor_name,
                COALESCE(j.name, 'Unknown Jig') AS jig_name,
                COALESCE(st.station_name, 'Unknown Station') AS station_name,
                COALESCE(u.username, 'Unknown User') AS username,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,
                COALESCE(th.temperature, 'N/A') AS temperature,
                COALESCE(th.humidity, 'N/A') AS humidity,
                COALESCE(th.dew_point, 'N/A') AS dew_point,
                COALESCE(sg.module_id, '') AS module_id

            FROM SensorHVTailPullTestTable pt
            LEFT JOIN DateTimeTable d ON pt.date_time_id = d.id
            LEFT JOIN SensorTable s ON pt.sensor_id = s.id
            LEFT JOIN SensorGluingTable sg
                   ON sg.valid = 1 AND (sg.top_sensor_id = s.id OR sg.bottom_sensor_id = s.id)
            LEFT JOIN JigTable j ON pt.jig_id = j.id
            LEFT JOIN StationTable st ON pt.station_id = st.id
            LEFT JOIN UserTable u ON pt.user_id = u.id
            LEFT JOIN TempHumiDewTable th ON pt.temp_humi_dew_id = th.id
            ORDER BY d.working_datetime DESC
            """
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]

        for row in results:
            data = dict(zip(columns, row))

            # Handle named excel file separately
            data["named_files"] = []
            if data.get("excel_file"):
                data["named_files"].append(
                    {
                        "label": "Excel File",
                        "url": f"/download_sensor_hv_tail_pull_test_file/{data['excel_file']}",
                        "mime": mimetypes.guess_type(data["excel_file"])[0]
                        or "application/octet-stream",
                    }
                )

            data["all_files"] = process_uploaded_files(
                data.get("test_files"),
                base_url="/download_sensor_hv_tail_pull_test_file",
            )
            sensor_hv_tail_pull_tests.append(data)

    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    print(f"Total Sensor HV Tail Pull Test Records Retrieved: {len(sensor_hv_tail_pull_tests)}")
    return sensor_hv_tail_pull_tests


def download_sensor_hv_tail_pull_test_file(filename):
    """
    Route to download files from the Sensor HV Tail Pull Test upload folder.
    """
    return serve_uploaded_file(SENSOR_HV_TAIL_PULL_TEST_UPLOAD_FOLDER, filename)

def get_sensor_hv_isolation_tests():
    """Fetch all sensor HV isolation test rows as viewer row dicts.

    Read-only: one joined ``SELECT`` over ``HVTable`` (sensor, valid
    sensor-gluing module link, user, station, environment and date/time
    joins; unknown values coalesced to ``"Unknown ..."``/``"N/A"``, dates
    formatted ``%Y-%m-%d %H:%M``), newest working datetime first. Rows
    with an ``hv_csv`` value get a labeled ``named_files`` entry pointing
    at ``/download_sensor_hv_isolation_file``; ``all_files`` is rebuilt
    from the raw ``files`` column (the earlier ``hv_csv`` append is
    overwritten). Never writes.

    Returns:
        List of row dicts, one per HVTable row (including invalidated
        ones, ``valid`` key included); ``[]`` on ``sqlite3.Error`` (error
        printed).
    """
    import sqlite3

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    hv_tests = []

    try:
        cursor.execute(
            """
            SELECT i.id, i.hv_csv, i.files, i.comment, i.date_time_id, i.user_id, i.sensor_id, i.station_id, i.temp_humi_dew_id, i.valid,
            s.sensor_position, s.sensor_orientation,
                   COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                   COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,
                   COALESCE(s.sensor_id, 'Unknown Sensor') AS sensor_name,
                   COALESCE(u.username, 'Unknown User') AS username,
                   COALESCE(st.station_name, 'Unknown Station') AS station_name,
                   COALESCE(th.temperature, 'N/A') AS temperature,
                   COALESCE(th.humidity, 'N/A') AS humidity,
                   COALESCE(th.dew_point, 'N/A') AS dew_point,
                   COALESCE(sg.module_id, '') AS module_id
            FROM HVTable i
            LEFT JOIN DateTimeTable d ON i.date_time_id = d.id
            LEFT JOIN SensorTable s ON i.sensor_id = s.id
            LEFT JOIN SensorGluingTable sg
                   ON sg.valid = 1 AND (sg.top_sensor_id = s.id OR sg.bottom_sensor_id = s.id)
            LEFT JOIN UserTable u ON i.user_id = u.id
            LEFT JOIN StationTable st ON i.station_id = st.id
            LEFT JOIN TempHumiDewTable th ON i.temp_humi_dew_id = th.id
            ORDER BY d.working_datetime DESC
        """
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        print("Columns Retrieved In Sensor HV Isolation Test:", columns)
        print("Total Records Retrieved:", len(results))

        for row in results:
            data = dict(zip(columns, row))
            data["named_files"] = []
            data["all_files"] = []
            if data["hv_csv"]:
                data["named_files"].append(
                    {
                        "label": "HV CSV File",
                        "url": f"/download_sensor_hv_isolation_file/{data['hv_csv']}",
                    }
                )
                data["all_files"].append(data["hv_csv"])

            data["all_files"] = process_uploaded_files(
                data.get("files"), base_url="/download_sensor_hv_isolation_file"
            )
            hv_tests.append(data)

    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    return hv_tests


def download_sensor_hv_isolation_file(filename):
    """
    Route to download files from the IV test upload folder.
    """
    return serve_uploaded_file(HV_UPLOAD_FOLDER, filename)


def get_sensor_iv_tests():
    """Fetch all sensor IV test rows as viewer row dicts.

    Read-only: one joined ``SELECT`` over ``IVTable`` (sensor, optional
    sensor-gluing/hybrid-gluing lineage, user, station, environment and
    date/time joins), newest working datetime first. Also selects the DCA
    upload flag and logfile names. Rows with an ``iv_csv`` value get a
    labeled ``named_files`` entry for ``/download_sensor_iv_file``;
    ``all_files`` is rebuilt from the ``files`` column; non-empty
    ``dca_logfiles`` is converted into link dicts for
    ``/download_sensor_iv_dca_logs_file``. Never writes.

    Returns:
        List of row dicts, one per IVTable row (including invalidated
        ones, ``valid`` key included); ``[]`` on ``sqlite3.Error`` (error
        printed).
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    iv_tests = []

    try:
        cursor.execute(
            """
            SELECT i.id, i.iv_csv, i.files, i.comment, i.date_time_id, i.user_id, i.sensor_id, i.station_id, i.temp_humi_dew_id, i.valid, i.dca_upload_flag, i.dca_logfiles,
            s.sensor_position, s.sensor_orientation,

                   COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                   COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,
                   COALESCE(s.sensor_id, 'Unknown Sensor') AS sensor_name,
                   COALESCE(u.username, 'Unknown User') AS username,
                   COALESCE(st.station_name, 'Unknown Station') AS station_name,
                   COALESCE(th.temperature, 'N/A') AS temperature,
                   COALESCE(th.humidity, 'N/A') AS humidity,
                   COALESCE(th.dew_point, 'N/A') AS dew_point
            FROM IVTable i
            LEFT JOIN DateTimeTable d ON i.date_time_id = d.id
            LEFT JOIN SensorTable s ON i.sensor_id = s.id
            LEFT JOIN SensorGluingTable sg ON s.id = sg.top_sensor_id OR s.id = sg.bottom_sensor_id
            LEFT JOIN HybridGluingTable hg ON sg.id = hg.sensor_gluing_id
            LEFT JOIN UserTable u ON i.user_id = u.id
            LEFT JOIN StationTable st ON i.station_id = st.id
            LEFT JOIN TempHumiDewTable th ON i.temp_humi_dew_id = th.id
            ORDER BY d.working_datetime DESC
            """
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        for row in results:
            data = dict(zip(columns, row))
            data["named_files"] = []
            data["all_files"] = []
            if data["iv_csv"]:
                data["named_files"].append(
                    {
                        "label": "IV CSV File",
                        "url": f"/download_sensor_iv_file/{data['iv_csv']}",
                    }
                )
                data["all_files"].append(data["iv_csv"])

            data["all_files"] = process_uploaded_files(
                data.get("files"), base_url="/download_sensor_iv_file"
            )
            iv_tests.append(data)

            dca_logfiles = data.get("dca_logfiles")
            if dca_logfiles:
                data["dca_logfiles"] = process_uploaded_logfiles(
                    dca_logfiles, base_url="/download_sensor_iv_dca_logs_file"
                )
    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    return iv_tests


def download_sensor_iv_file(filename):
    """
    Route to download files from the IV test upload folder.
    """
    return serve_uploaded_file(IV_UPLOAD_FOLDER, filename)


def download_sensor_iv_dca_logs(filename):
    """
    Route to download files from the IV test upload folder.
    """
    file_path = os.path.join(DCA_LOGS_SENSOR_IV, filename)
    if os.path.exists(file_path):
        return send_from_directory(DCA_LOGS_SENSOR_IV, filename, as_attachment=True)
    else:
        return "File Not Found", 404


def get_sensor_gluing_data():
    """
    Fetch Sensor Gluing data from SensorGluingTable and return it as a list of dictionaries.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    sensor_gluing_tests = []

    cursor.execute(
        """
        SELECT
            sg.id AS test_id, sg.module_id, sg.module_spacing, sg.cooling_point, strftime('%Y-%m-%d %H:%M', sg.glue_prepared_at) AS glue_prepared_at, sg.files AS test_files, sg.valid,
            sg.comment AS test_comment, sg.user_id, sg.date_time_id AS test_date_time_id,
            sg.temp_humi_dew_id AS test_temp_humi_dew_id, sg.top_sensor_id, sg.bottom_sensor_id,
            sg.main_bridge_R_id, sg.main_bridge_L_id, sg.stump_bridge_seh_id, sg.stump_bridge_gb_id,
            sg.jig_id, sg.glue_part_A_id, sg.glue_part_B_id, sg.module_carrier_id, sg.station_id, sg.dca_upload_flag, sg.dca_logfiles,

            s.sensor_position AS top_sensor_position, s.sensor_orientation AS top_sensor_orientation,s2.sensor_position AS bottom_sensor_position, s2.sensor_orientation AS bottom_sensor_orientation,
            mc.module_carrier_id,
            st.station_name, u.username, s.sensor_id AS top_sensor_name, s2.sensor_id AS bottom_sensor_name,j.name AS jig_name, th.temperature, th.dew_point, th.humidity,
            COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
            COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,
            COALESCE(gA.glue_batch_id, 'Unknown Glue Batch A') AS glue_part_A_batch,
            COALESCE(gB.glue_batch_id, 'Unknown Glue Batch B') AS glue_part_B_batch,
            mbR.main_bridge_id AS main_bridge_R_name,
            mbL.main_bridge_id AS main_bridge_L_name,
            sbSEH.stump_bridge_id AS stump_bridge_seh_name,
            sbGB.stump_bridge_id AS stump_bridge_gb_name

        FROM SensorGluingTable sg
        LEFT JOIN DateTimeTable d ON sg.date_time_id = d.id
        LEFT JOIN ModuleCarrierTable mc ON sg.module_carrier_id = mc.id
        LEFT JOIN StationTable st ON sg.station_id = st.id
        LEFT JOIN UserTable u ON sg.user_id = u.id
        LEFT JOIN GlueTable gA ON sg.glue_part_A_id = gA.id
        LEFT JOIN GlueTable gB ON sg.glue_part_B_id = gB.id
        LEFT JOIN SensorTable s ON sg.top_sensor_id = s.id
        LEFT JOIN SensorTable s2 ON sg.bottom_sensor_id = s2.id
        LEFT JOIN JigTable j ON sg.jig_id = j.id
        LEFT JOIN TempHumiDewTable th ON sg.temp_humi_dew_id = th.id
        LEFT JOIN MainBridgeTable mbR ON sg.main_bridge_R_id = mbR.id
        LEFT JOIN MainBridgeTable mbL ON sg.main_bridge_L_id = mbL.id
        LEFT JOIN StumpBridgeTable sbSEH ON sg.stump_bridge_seh_id = sbSEH.id
        LEFT JOIN StumpBridgeTable sbGB ON sg.stump_bridge_gb_id = sbGB.id
        ORDER BY d.working_datetime DESC
    """
    )

    results = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]

    for row in results:
        data = dict(zip(columns, row))
        data["all_files"] = process_uploaded_files(
            data.get("test_files"), base_url="/download_sensor_gluing_file"
        )
        sensor_gluing_tests.append(data)

        dca_logfiles = data.get("dca_logfiles")
        # preview dca_logfiles
        data["dca_logfiles"] = process_uploaded_logfiles(
            dca_logfiles, base_url="/download_sensor_gluing_dca_logs_file"
        )

    cursor.close()
    conn.close()

    return sensor_gluing_tests


def download_sensor_gluing_file(filename):
    """
    Route to download files from the Sensor Gluing upload folder.
    """
    return serve_uploaded_file(SENSOR_GLUING_UPLOAD_FOLDER, filename)


def download_sensor_gluing_dca_logs(filename):
    """
    Route to download files from the Sensor Gluing upload folder.
    """
    file_path = os.path.join(DCA_LOGS_SENSOR_GLUING, filename)
    if os.path.exists(file_path):
        return send_from_directory(DCA_LOGS_SENSOR_GLUING, filename, as_attachment=True)
    else:
        return "File Not Found", 404


def get_needle_metrology():
    """Fetch all needle metrology rows as viewer row dicts.

    Read-only: one joined ``SELECT`` over ``NeedleMetrologyTable`` (jig,
    station, user, environment, sensor-gluing module link and date/time
    joins), newest working datetime first; also selects the DCA upload
    flag and logfiles. ``top_csv_file``/``bottom_csv_file`` become labeled
    ``named_files`` entries; remaining files in the ``files`` column are
    turned into ``all_files`` link dicts (both under
    ``/download_needle_metrology_file``), and ``dca_logfiles`` becomes
    link dicts via ``process_uploaded_logfiles`` (unconditionally, so an
    empty value yields ``[]``). Never writes.

    Returns:
        List of row dicts, one per NeedleMetrologyTable row (including
        invalidated ones, ``valid`` key included); ``[]`` on
        ``sqlite3.Error`` (error printed).
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    needle_metrology_tests = []

    try:
        cursor.execute(
            """
            SELECT n.id, n.user_id, n.delta_x, n.delta_y, n.rotation, n.top_csv_file, n.bottom_csv_file, n.files, n.comment, n.valid,
                   n.date_time_id, n.temp_humi_dew_id, n.sensor_gluing_id, n.jig_id, n.station_id, n.dca_upload_flag, n.dca_logfiles,
                   th.temperature, th.dew_point, th.humidity, sg.module_id,
                   COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                   COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,
                   COALESCE(j.name, 'Unknown Jig') AS jig_name,
                   COALESCE(st.station_name, 'Unknown Station') AS station_name,
                   COALESCE(u.username, 'Unknown User') AS username
            FROM NeedleMetrologyTable n
            LEFT JOIN DateTimeTable d ON n.date_time_id = d.id
            LEFT JOIN JigTable j ON n.jig_id = j.id
            LEFT JOIN StationTable st ON n.station_id = st.id
            LEFT JOIN UserTable u ON n.user_id = u.id
            LEFT JOIN TempHumiDewTable th ON n.temp_humi_dew_id = th.id
            LEFT JOIN SensorGluingTable sg ON n.sensor_gluing_id = sg.id

            ORDER BY d.working_datetime DESC
        """
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        print("Columns Retrieved in Needle Metrology:", columns)
        print("Total Records Retrieved:", len(results))

        for row in results:
            data = dict(zip(columns, row))

            base_url = "/download_needle_metrology_file"
            named_files = []
            named_file_names = set()

            # Handle named files
            for key in ["top_csv_file", "bottom_csv_file"]:
                if data.get(key):
                    named_files.append(
                        {
                            "label": key.replace("_", " ").title(),
                            "url": f"{base_url}/{data[key]}",
                        }
                    )
                    named_file_names.add(data[key])

            # Handle additional uploaded files
            extra_files = []
            if data.get("files"):
                extra_files = [
                    f.strip()
                    for f in data["files"].split(",")
                    if f.strip() and f.strip() not in named_file_names
                ]

            data["named_files"] = named_files
            data["all_files"] = [
                {
                    "url": f"{base_url}/{fname}",
                    "name": fname,
                    "ext": os.path.splitext(fname)[1].lower(),
                    "mime": mimetypes.guess_type(fname)[0]
                    or "application/octet-stream",
                }
                for fname in extra_files
            ]

            dca_logfiles = data.get("dca_logfiles")
            # preview dca_logfiles
            data["dca_logfiles"] = process_uploaded_logfiles(
                dca_logfiles, base_url="/download_module_metrology_dca_logs_file"
            )
            print("DCA Logfiles Processed:", data["dca_logfiles"])

            needle_metrology_tests.append(data)

    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    return needle_metrology_tests


def download_needle_metrology_file(filename):
    """
    Route to download files from the Needle Metrology upload folder.
    """
    return serve_uploaded_file(NEEDLE_METROLOGY_UPLOAD_FOLDER, filename)


def download_module_metrology_dca_logs(filename):
    """
    Route to download files from the Needle Metrology upload folder.
    """
    file_path = os.path.join(DCA_LOGS_NEEDLE_METROLOGY, filename)
    if os.path.exists(file_path):
        return send_from_directory(
            DCA_LOGS_NEEDLE_METROLOGY, filename, as_attachment=True
        )
    else:
        return "File Not Found", 404


def get_skeleton_tests(fetch_only_skeleton=False):
    """Fetch skeleton preparation (optionally plus test) rows for the viewer.

    Read-only: opens one raw ``sqlite3`` connection to ``DB_PATH`` and
    runs a joined ``SELECT``. With ``fetch_only_skeleton=True`` the query
    starts from ``SkeletonTable`` alone (preparation records, columns
    prefixed ``skeleton_``); with the default ``False`` it starts from
    ``SkeletonTestTable`` joined to ``SkeletonTable`` so each row carries
    both the test fields (``test_`` prefix) and the preparation fields.
    Both variants resolve attached parts (FEH left/right, SEH, VTRx,
    ground balancer, carrier/bending jigs) to their names and include
    ``valid``, the environment values and the hybrid-gluing ``module_id``
    link; unknown names coalesce to ``"Unknown ..."`` labels. Every row
    gets ``named_files`` (entries for any of ``arduino_yml_file``,
    ``lv_yml_file``, ``root_file`` under ``/download_skeleton_test_file``)
    and ``all_files`` (remaining ``test_files`` names as link dicts).
    Never writes.

    Args:
        fetch_only_skeleton: When True, return SkeletonTable
            (preparation-only) rows; when False (default), return
            SkeletonTestTable rows joined to their preparation data.

    Returns:
        List of row dicts (invalidated rows included, ``valid`` key
        included); ``[]`` on ``sqlite3.Error`` (error printed).
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    skeleton_tests = []

    try:
        if fetch_only_skeleton:
            # Fetch ONLY Skeleton Preparation records (No Test Data)
            query = """
                SELECT
                    s.id AS skeleton_id,
                    s.skeleton_id AS skeleton_skeleton_id,
                    s.status AS skeleton_status,
                    s.comment AS skeleton_comment, s.user_id AS skeleton_user_id,
                    s.date_time_id AS skeleton_date_time_id, s.temp_humi_dew_id AS skeleton_temp_humi_dew_id,
                    s.vtrx_id, s.carrier_id, s.bending_tool_seh_id, s.bending_tool_gb_id,
                    s.ground_balancer_id, s.feh_R_id, s.feh_L_id, s.seh_id,s.valid,
                    th.temperature, th.dew_point, th.humidity, hg.module_id,

                    COALESCE(fehL.feh_id, 'Unknown FEH Left') AS feh_left_name,
                    COALESCE(fehR.feh_id, 'Unknown FEH Right') AS feh_right_name,
                    COALESCE(seh.seh_id, 'Unknown SEH') AS seh_name,
                    COALESCE(vtrx.vtrx_id, 'Unknown VTRX') AS vtrx_name,
                    COALESCE(gb.ground_balancer_id, 'Unknown Ground Balancer') AS gb_name,
                    COALESCE(carrier.name, 'Unknown Carrier') AS carrier_name,
                    COALESCE(sehtool.name, 'Unknown SEH Tool') AS bending_tool_seh_name,
                    COALESCE(gbtool.name, 'Unknown GB Tool') AS bending_tool_gb_name,
                    COALESCE(strftime('%Y-%m-%d %H:%M', d2.working_datetime), 'N/A') AS skeleton_working_datetime,
                    COALESCE(strftime('%Y-%m-%d %H:%M',d2.record_insertion_datetime), 'N/A') AS skeleton_record_insertion_datetime,
                    COALESCE(u.username, 'Unknown User') AS username


                FROM SkeletonTable s
                LEFT JOIN DateTimeTable d2 ON s.date_time_id = d2.id
                LEFT JOIN UserTable u ON s.user_id = u.id
                LEFT JOIN FEHTable fehL ON s.feh_L_id = fehL.id
                LEFT JOIN FEHTable fehR ON s.feh_R_id = fehR.id
                LEFT JOIN SEHTable seh ON s.seh_id = seh.id
                LEFT JOIN VTRXTable vtrx ON s.vtrx_id = vtrx.id
                LEFT JOIN GroundBalancerTable gb ON s.ground_balancer_id = gb.id
                LEFT JOIN TempHumiDewTable th ON s.temp_humi_dew_id = th.id
                LEFT JOIN HybridGluingTable hg ON s.id = hg.skeleton_id
                LEFT JOIN JigTable carrier ON s.carrier_id = carrier.id
                LEFT JOIN JigTable sehtool ON s.bending_tool_seh_id = sehtool.id
                LEFT JOIN JigTable gbtool ON s.bending_tool_gb_id = gbtool.id


                ORDER BY d2.working_datetime DESC
            """
        else:
            # Fetch Skeleton Test + Preparation Records (Original Query)
            query = """
                SELECT
                    st.id AS test_id, st.gipht_version,
                    st.lv_yml_file, st.arduino_yml_file, st.root_file,
                    st.files AS test_files, st.comment AS test_comment,
                    st.user_id AS test_user_id, st.date_time_id AS test_date_time_id,
                    st.temp_humi_dew_id AS test_temp_humi_dew_id, st.skeleton_id AS test_skeleton_id,
                    st.station_id AS test_station_id,st.valid,

                    s.id AS skeleton_id, s.skeleton_id AS skeleton_skeleton_id,
                    s.comment AS skeleton_comment, s.user_id AS skeleton_user_id,
                    s.status AS skeleton_status,
                    s.date_time_id AS skeleton_date_time_id, s.temp_humi_dew_id AS skeleton_temp_humi_dew_id,
                    s.vtrx_id, s.carrier_id, s.bending_tool_seh_id, s.bending_tool_gb_id,
                    s.ground_balancer_id, s.feh_R_id, s.feh_L_id, s.seh_id,
                    th.temperature, th.dew_point, th.humidity, hg.module_id,

                    COALESCE(fehL.feh_id, 'Unknown FEH Left') AS feh_left_name,
                    COALESCE(fehR.feh_id, 'Unknown FEH Right') AS feh_right_name,
                    COALESCE(seh.seh_id, 'Unknown SEH') AS seh_name,
                    COALESCE(vtrx.vtrx_id, 'Unknown VTRX') AS vtrx_name,
                    COALESCE(gb.ground_balancer_id, 'Unknown Ground Balancer') AS gb_name,

                    COALESCE(strftime('%Y-%m-%d %H:%M', d1.working_datetime), 'N/A') AS test_working_datetime,
                    COALESCE(strftime('%Y-%m-%d %H:%M', d1.record_insertion_datetime), 'N/A') AS test_record_insertion_datetime,
                    COALESCE(strftime('%Y-%m-%d %H:%M', d2.working_datetime), 'N/A') AS skeleton_working_datetime,
                    COALESCE(strftime('%Y-%m-%d %H:%M', d2.record_insertion_datetime), 'N/A') AS skeleton_record_insertion_datetime,

                    COALESCE(u.username, 'Unknown User') AS username,
                    COALESCE(station.station_name, 'Unknown Station') AS station_name

                FROM SkeletonTestTable st
                LEFT JOIN SkeletonTable s ON st.skeleton_id = s.id
                LEFT JOIN DateTimeTable d1 ON st.date_time_id = d1.id
                LEFT JOIN DateTimeTable d2 ON s.date_time_id = d2.id
                LEFT JOIN UserTable u ON st.user_id = u.id
                LEFT JOIN StationTable station ON st.station_id = station.id
                LEFT JOIN FEHTable fehL ON s.feh_L_id = fehL.id
                LEFT JOIN FEHTable fehR ON s.feh_R_id = fehR.id
                LEFT JOIN SEHTable seh ON s.seh_id = seh.id
                LEFT JOIN VTRXTable vtrx ON s.vtrx_id = vtrx.id
                LEFT JOIN GroundBalancerTable gb ON s.ground_balancer_id = gb.id
                LEFT JOIN TempHumiDewTable th ON st.temp_humi_dew_id = th.id
                LEFT JOIN HybridGluingTable hg ON s.id = hg.skeleton_id

                ORDER BY d1.working_datetime DESC
            """

        cursor.execute(query)
        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]

        # file_keys = ["arduino_yml_file", "lv_yml_file", "root_file"]

        for row in results:
            data = dict(zip(columns, row))

            base_url = "/download_skeleton_test_file"
            file_keys = ["arduino_yml_file", "lv_yml_file", "root_file"]
            named_files = [
                {
                    "label": key,
                    "url": f"{base_url}/{data[key]}",
                    "mime": mimetypes.guess_type(data[key])[0]
                    or "application/octet-stream",
                }
                for key in file_keys
                if data.get(key)
            ]

            named_file_names = {data[key] for key in file_keys if data.get(key)}

            # Remaining files parsed with reusable function
            raw_file_string = data.get("test_files", "")
            all_files = [
                file
                for file in process_uploaded_files(raw_file_string, base_url)
                if file["name"] not in named_file_names
            ]

            data["named_files"] = named_files
            data["all_files"] = all_files

            skeleton_tests.append(data)

    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    return skeleton_tests


def download_skeleton_test_file(filename):
    """Route to download files from the Skeleton Test upload folder.

    Thin wrapper delegating to ``serve_uploaded_file`` with
    ``SKELETON_TEST_UPLOAD_FOLDER``.
    """
    return serve_uploaded_file(SKELETON_TEST_UPLOAD_FOLDER, filename)


def get_hybrid_gluing():
    """Fetch all hybrid gluing workflow rows as viewer row dicts.

    Read-only: one joined ``SELECT`` over ``HybridGluingTable`` resolving
    the module tree (sensor gluing -> top/bottom sensors, skeleton with
    its FEHs/SEH/VTRx/ground balancer, module carrier, jigs), glue
    batches, station, user, environment and date/time joins; unknown names
    coalesce to ``"Unknown ..."`` labels, ordered newest working datetime
    first. Rows get ``all_files`` link dicts for
    ``/download_hybrid_gluing_file``, and a non-empty ``dca_logfiles``
    value is converted to link dicts for
    ``/download_hybrid_gluing_dca_logs_file``. Never writes. Unlike most
    siblings there is no try/except: an ``sqlite3.Error`` propagates to
    the caller.

    Returns:
        List of row dicts, one per HybridGluingTable row (including
        invalidated ones, ``valid`` key included).
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    hybrid_gluing = []

    cursor.execute(
        """
        SELECT
            hg.id AS test_id, hg.module_id, strftime('%Y-%m-%d %H:%M', hg.glue_prepared_at) AS glue_prepared_at, hg.files AS test_files,
            hg.comment AS test_comment, hg.user_id, hg.date_time_id, hg.valid,
            hg.temp_humi_dew_id AS test_temp_humi_dew_id, hg.glue_part_A_id, hg.glue_part_B_id,
            hg.sensor_gluing_id, hg.skeleton_id, hg.jig_id, hg.station_id, sg.module_carrier_id,
            hg.dca_upload_flag, hg.dca_logfiles,

            top_sensor.sensor_position AS top_sensor_position, top_sensor.sensor_orientation AS top_sensor_orientation,bottom_sensor.sensor_position AS bottom_sensor_position, bottom_sensor.sensor_orientation AS bottom_sensor_orientation,

            st.station_name, u.username, th.temperature, th.dew_point, th.humidity,
            sk.skeleton_id,sk.vtrx_id AS sk_vtrx_id,sk.carrier_id,sk.bending_tool_seh_id,sk.bending_tool_gb_id,sk.ground_balancer_id AS sk_ground_balancer_id,sk.feh_R_id AS sk_feh_r_id,sk.feh_L_id AS sk_feh_l_id,sk.seh_id AS sk_seh_id,j.name, sg.module_id,

            COALESCE(top_sensor.sensor_id, 'Unknown Top Sensor') AS top_sensor_name,
            COALESCE(bottom_sensor.sensor_id, 'Unknown Bottom Sensor') AS bottom_sensor_name,
            COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
            COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,

            COALESCE(gA.glue_batch_id, 'Unknown Glue Batch A') AS glue_part_A_batch,
            COALESCE(gB.glue_batch_id, 'Unknown Glue Batch B') AS glue_part_B_batch,
            COALESCE(mc.module_carrier_id, 'Unknown Module Carrier ID') AS module_carrier_name,
            COALESCE(fehL.feh_id, 'Unknown FEH Left') AS feh_left_name,
            COALESCE(fehR.feh_id, 'Unknown FEH Right') AS feh_right_name,
            COALESCE(seh.seh_id, 'Unknown SEH') AS seh_name,
            COALESCE(vtrx.vtrx_id, 'Unknown VTRX') AS vtrx_name,
            COALESCE(groundb.ground_balancer_id, 'Unknown Ground Balancer') AS ground_balancer_name

            FROM HybridGluingTable hg
            LEFT JOIN DateTimeTable d ON hg.date_time_id = d.id
            LEFT JOIN SensorTable s ON hg.sensor_gluing_id = s.id
            LEFT JOIN StationTable st ON hg.station_id = st.id
            LEFT JOIN UserTable u ON hg.user_id = u.id
            LEFT JOIN SensorGluingTable sg ON hg.sensor_gluing_id = sg.id
            LEFT JOIN SensorTable top_sensor ON sg.top_sensor_id = top_sensor.id
            LEFT JOIN SensorTable bottom_sensor ON sg.bottom_sensor_id = bottom_sensor.id
            LEFT JOIN SkeletonTable sk ON hg.skeleton_id = sk.id
            LEFT JOIN FEHTable fehL ON sk.feh_L_id = fehL.id
            LEFT JOIN FEHTable fehR ON sk.feh_R_id = fehR.id
            LEFT JOIN SEHTable seh ON sk.seh_id = seh.id
            LEFT JOIN VTRXTable vtrx ON sk.vtrx_id = vtrx.id
            LEFT JOIN GroundBalancerTable groundb ON sk.ground_balancer_id = groundb.id
            LEFT JOIN JigTable j ON hg.jig_id = j.id
            LEFT JOIN ModuleCarrierTable mc ON sg.module_carrier_id = mc.id
            LEFT JOIN GlueTable gA ON hg.glue_part_A_id = gA.id
            LEFT JOIN GlueTable gB ON hg.glue_part_B_id = gB.id
            LEFT JOIN TempHumiDewTable th ON hg.temp_humi_dew_id = th.id
            ORDER BY d.working_datetime DESC
    """
    )

    results = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]

    print("Columns Retrieved Hybrid Gluing:", columns)
    print("Total Records Retrieved:", len(results))

    for row in results:
        data = dict(zip(columns, row))
        data["all_files"] = process_uploaded_files(
            data.get("test_files"), base_url="/download_hybrid_gluing_file"
        )
        hybrid_gluing.append(data)

        dca_logfiles = data.get("dca_logfiles")
        if dca_logfiles:
            data["dca_logfiles"] = process_uploaded_logfiles(
                dca_logfiles, base_url="/download_hybrid_gluing_dca_logs_file"
            )

    cursor.close()
    conn.close()

    print(f"Total Hybrid Gluing Records Retrieved: {len(hybrid_gluing)}")
    return hybrid_gluing


def download_hybrid_gluing_file(filename):
    """
    Route to download files from the Hybrid Gluing upload folder.
    """
    return serve_uploaded_file(HYBRID_GLUING_UPLOAD_FOLDER, filename)


def download_hybrid_gluing_dca_logs(filename):
    """
    Route to download files from the Hybrid Gluing upload folder.
    """
    file_path = os.path.join(DCA_LOGS_HYBRID_GLUING, filename)
    if os.path.exists(file_path):
        return send_from_directory(DCA_LOGS_HYBRID_GLUING, filename, as_attachment=True)
    else:
        return "File Not Found", 404


def get_pull_test_data():
    """
    Fetch Pull Test data from PullTestTable and return it as a list of dictionaries.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    pull_test = []

    cursor.execute(
        """
        SELECT
            pt.id AS test_id,
            pt.comment AS test_comment, pt.user_id, pt.date_time_id AS test_date_time_id, pt.quadrant AS quadrant, pt.excel_file AS excel_file, pt.valid,
            pt.temp_humi_dew_id AS test_temp_humi_dew_id, pt.files, j.name AS jig_name, hg.id AS hybrid_gluing,
            pt.station_id, pt.dca_upload_flag, pt.dca_logfiles,
            th.temperature, th.dew_point, th.humidity,hg.module_id,
            COALESCE(st.station_name, 'Unknown Station') AS station_name,
            COALESCE(u.username, 'Unknown User') AS username,
            COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
            COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime

        FROM PullTestTable pt
        LEFT JOIN DateTimeTable d ON pt.date_time_id = d.id
        LEFT JOIN JigTable j ON pt.jig_id = j.id
        LEFT JOIN UserTable u ON pt.user_id = u.id
        LEFT JOIN StationTable st ON pt.station_id = st.id
        LEFT JOIN TempHumiDewTable th ON pt.temp_humi_dew_id = th.id
        LEFT JOIN HybridGluingTable hg ON pt.hybrid_gluing_id = hg.id

        ORDER BY d.working_datetime DESC
    """
    )

    results = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]

    for row in results:
        data = dict(zip(columns, row))
        data["named_files"] = []
        if data["excel_file"]:
            data["named_files"].append(
                {
                    "label": "Excel File",
                    "url": f"/download_pull_test_file/{data['excel_file']}",
                    "mime": mimetypes.guess_type(data["excel_file"])[0]
                    or "application/octet-stream",
                }
            )

        data["all_files"] = process_uploaded_files(
            data.get("files"), base_url="/download_pull_test_file"
        )
        pull_test.append(data)

        dca_logfiles = data.get("dca_logfiles")
        if dca_logfiles:
            data["dca_logfiles"] = process_uploaded_logfiles(
                dca_logfiles, base_url="/download_pull_test_dca_logs_file"
            )

    cursor.close()
    conn.close()

    return pull_test


def download_pull_test_file(filename):
    """
    Route to download files from the Pull Test upload folder.
    """
    return serve_uploaded_file(PULL_TEST_UPLOAD_FOLDER, filename)


def get_wire_bonding_data():
    """
    Fetch Wire Bonding data from WireBondingTable and return it as a list of dictionaries.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    wire_bonding_data = []

    cursor.execute(
        """
        SELECT
            wb.id AS test_id,
            wb.comment AS test_comment,
            wb.files AS test_files,
            wb.status,
            wb.valid,

            COALESCE(u.username, 'Unknown User') AS username,
            COALESCE(th.temperature, 'N/A') AS temperature,
            COALESCE(th.humidity, 'N/A') AS humidity,
            COALESCE(th.dew_point, 'N/A') AS dew_point,
            COALESCE(hg.module_id, 'Unknown Module') AS module_id,
            COALESCE(topj.name, 'Unknown Top Jig') AS top_jig_name,
            COALESCE(botj.name, 'Unknown Bottom Jig') AS bottom_jig_name,
            COALESCE(bw.spool_id, 'Unknown Bond Wire') AS bond_wire_batch_id,
            COALESCE(wt.wedge_tool_id, 'Unknown Wedge Tool') AS wedge_tool_id,
            COALESCE(st.station_name, 'Unknown Station') AS station_name,
            COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
            COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime

        FROM WireBondingTable wb
        LEFT JOIN UserTable u ON wb.user_id = u.id
        LEFT JOIN DateTimeTable d ON wb.date_time_id = d.id
        LEFT JOIN TempHumiDewTable th ON wb.temp_humi_dew_id = th.id
        LEFT JOIN HybridGluingTable hg ON wb.hybrid_gluing_id = hg.id
        LEFT JOIN JigTable topj ON wb.top_jig_id = topj.id
        LEFT JOIN JigTable botj ON wb.bottom_jig_id = botj.id
        LEFT JOIN BondWireTable bw ON wb.bond_wire_id = bw.id
        LEFT JOIN WireBonderWedgeToolTable wt ON wb.wire_bonder_wedge_tool_id = wt.id
        LEFT JOIN StationTable st ON wb.station_id = st.id
        ORDER BY d.working_datetime DESC
        """
    )

    results = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]

    for row in results:
        data = dict(zip(columns, row))
        data["all_files"] = process_uploaded_files(
            data.get("test_files"), base_url="/download_wire_bonding_file"
        )
        wire_bonding_data.append(data)

    cursor.close()
    conn.close()

    return wire_bonding_data


def download_wire_bonding_file(filename):
    """
    Route to download files from the Wire Bonding upload folder.
    """
    return serve_uploaded_file(WIRE_BONDING_UPLOAD_FOLDER, filename)


def download_pull_test_dca_logs(filename):
    """
    Route to download files from the Pull Test upload folder.
    """
    file_path = os.path.join(DCA_LOGS_PULL_TEST, filename)
    if os.path.exists(file_path):
        return send_from_directory(DCA_LOGS_PULL_TEST, filename, as_attachment=True)
    else:
        return "File Not Found", 404


def get_module_encapsulation_data():
    """
    Fetch Module Encapsulation data from ModuleEncapsulationTable and return it as a list of dictionaries.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    module_encapsulation_data = []

    cursor.execute(
        """
        SELECT
            me.id AS test_id,
            me.glue_prepared_at,
            me.comment as test_comment,
            me.files AS test_files,
            me.valid,
            me.encapsulation_side,

            COALESCE(u.username, 'Unknown User') AS username,
            COALESCE(th.temperature, 'N/A') AS temperature,
            COALESCE(th.humidity, 'N/A') AS humidity,
            COALESCE(th.dew_point, 'N/A') AS dew_point,
            COALESCE(hg.module_id, 'Unknown Module') AS module_id,
            COALESCE(j.name, 'Unknown Jig') AS jig_name,
            COALESCE(st.station_name, 'Unknown Station') AS station_name,
            COALESCE(gA.glue_batch_id, 'Unknown Glue Batch A') AS glue_part_A_batch,
            COALESCE(gB.glue_batch_id, 'Unknown Glue Batch B') AS glue_part_B_batch,
            COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
            COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime

        FROM ModuleEncapsulationTable me
        LEFT JOIN DateTimeTable d ON me.date_time_id = d.id
        LEFT JOIN UserTable u ON me.user_id = u.id
        LEFT JOIN TempHumiDewTable th ON me.temp_humi_dew_id = th.id
        LEFT JOIN HybridGluingTable hg ON me.hybrid_gluing_id = hg.id
        LEFT JOIN JigTable j ON me.jig_id = j.id
        LEFT JOIN StationTable st ON me.station_id = st.id
        LEFT JOIN GlueTable gA ON me.glue_part_A_id = gA.id
        LEFT JOIN GlueTable gB ON me.glue_part_B_id = gB.id
        ORDER BY d.working_datetime DESC
    """
    )

    results = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]

    for row in results:
        data = dict(zip(columns, row))
        data["all_files"] = process_uploaded_files(
            data.get("test_files"), base_url="/download_module_encapsulation_file"
        )
        module_encapsulation_data.append(data)

    cursor.close()
    conn.close()

    return module_encapsulation_data


def download_module_encapsulation_file(filename):
    """
    Route to download files from the Module Encapsulation upload folder.
    """
    return serve_uploaded_file(MODULE_ENCAPSULATION_UPLOAD_FOLDER, filename)


def get_module_encapsulation_glue_height_tests():
    """Fetch all module encapsulation glue-height test rows as viewer dicts.

    Read-only: one joined ``SELECT`` over
    ``ModuleEncapsulationGlueHeightTestTable`` (encapsulation step, the
    hybrid-gluing module link, jig, user, environment, date/time joins),
    newest working datetime first. The ``test_passed`` column is coerced
    to a real bool. Rows get ``all_files`` link dicts for
    ``/download_module_encapsulation_glue_height_file`` and
    ``dca_logfiles`` link dicts for
    ``/download_module_encapsulation_glue_height_dca_logs_file``. Never
    writes. No except clause: an ``sqlite3.Error`` propagates to the
    caller (cursor/connection still closed via ``finally``).

    Returns:
        List of row dicts, one per glue-height test row (including
        invalidated ones, ``valid`` key included).
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    records = []

    try:
        cursor.execute(
            """
            SELECT
                ght.id AS test_id,
                ght.test_side,
                ght.test_passed,
                ght.height_test,
                ght.comment AS test_comment,
                ght.files AS test_files,
                ght.valid,
                ght.module_encapsulation_id,
                ght.dca_upload_flag,
                ght.dca_logfiles,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,
                COALESCE(u.username, 'Unknown User') AS username,
                COALESCE(th.temperature, 'N/A') AS temperature,
                COALESCE(th.humidity, 'N/A') AS humidity,
                COALESCE(th.dew_point, 'N/A') AS dew_point,
                COALESCE(hg.module_id, 'Unknown Module') AS module_id,
                COALESCE(me.encapsulation_side, 'N/A') AS encapsulation_side,
                COALESCE(j.name, 'Unknown Jig') AS jig_name
            FROM ModuleEncapsulationGlueHeightTestTable ght
            LEFT JOIN DateTimeTable d ON ght.date_time_id = d.id
            LEFT JOIN UserTable u ON ght.user_id = u.id
            LEFT JOIN TempHumiDewTable th ON ght.temp_humi_dew_id = th.id
            LEFT JOIN ModuleEncapsulationTable me ON ght.module_encapsulation_id = me.id
            LEFT JOIN HybridGluingTable hg ON me.hybrid_gluing_id = hg.id
            LEFT JOIN JigTable j ON ght.jig_id = j.id
            ORDER BY d.working_datetime DESC
            """
        )

        rows = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]

        for i in range(len(rows)):
            row = list(rows[i])
            row[2] = bool(row[2])
            rows[i] = tuple(row)

        for row in rows:
            data = dict(zip(columns, row))
            data["all_files"] = process_uploaded_files(
                data.get("test_files"),
                base_url="/download_module_encapsulation_glue_height_file",
            )
            data["dca_logfiles"] = process_uploaded_logfiles(
                data.get("dca_logfiles"),
                base_url="/download_module_encapsulation_glue_height_dca_logs_file",
            )
            records.append(data)

    finally:
        cursor.close()
        conn.close()

    return records


def download_module_encapsulation_glue_height_file(filename):
    """Route to download glue-height test files from the uploads folder.

    Thin wrapper delegating to ``serve_uploaded_file`` with
    ``MODULE_ENCAPSULATION_UPLOAD_FOLDER``.
    """
    return serve_uploaded_file(MODULE_ENCAPSULATION_UPLOAD_FOLDER, filename)


def get_noise_test():
    """
    Fetch Noise Test GIPHT data from NoiseTestGIPHTTable and return it as a list of dictionaries.
    """
    import os

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    noise_test_gipht = []

    try:
        cursor.execute(
            """
            SELECT
                nt.id AS test_id, nt.arduino_yml_file, nt.hv_yml_file, nt.lv_yml_file, nt.iv_yml_file, nt.root_file, nt.gipht_version, nt.run_type, nt.valid,
                nt.comment AS test_comment, nt.files AS test_files,
                nt.user_id AS test_user_id, nt.date_time_id AS test_date_time_id,
                nt.temp_humi_dew_id AS test_temp_humi_dew_id, nt.hybrid_gluing_id AS test_hybrid_gluing_id,
                nt.station_id AS test_station_id,
                nt.dca_upload_flag, nt.dca_logfiles,
                nt.test_type, nt.test_path,
                st.station_name, u.username,th.temperature, th.dew_point, th.humidity, hg.module_id,
                rfe.hybrid_gluing_id AS rfe_hybrid_gluing_id,

                pt.grade AS potato_grade,
                pt.status AS potato_status,
                pt.grader_version AS potato_grader_version,
                pt.analysis_version AS potato_analysis_version,
                pt.problem_type AS potato_problem_type,
                pt.comment AS potato_comment,
                pt.dca_upload_flag AS potato_dca_upload_flag,
                pt.temperature AS potato_temperature,
                pt.test_type AS potato_test_type,
                pt.run_type AS potato_run_type,
                pt.working_datetime AS potato_working_datetime,

                COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime

            FROM NoiseTestGIPHTTable nt
            LEFT JOIN DateTimeTable d ON nt.date_time_id = d.id
            LEFT JOIN StationTable st ON nt.station_id = st.id
            LEFT JOIN UserTable u ON nt.user_id = u.id
            LEFT JOIN TempHumiDewTable th ON nt.temp_humi_dew_id = th.id
            LEFT JOIN HybridGluingTable hg ON nt.hybrid_gluing_id = hg.id
            LEFT JOIN ReadyForEncapsulationTable rfe ON nt.hybrid_gluing_id = rfe.hybrid_gluing_id
            LEFT JOIN (
                        SELECT *
                        FROM (
                            SELECT *,
                                ROW_NUMBER() OVER (
                                    PARTITION BY workflow_row
                                    ORDER BY grader_version DESC
                                ) AS rn
                            FROM PotatoTable
                            WHERE workflow_table = 'NoiseTestGIPHTTable'
                        )
                        WHERE rn = 1
                    ) pt
                    ON pt.workflow_row = nt.id
            ORDER BY d.working_datetime DESC
        """
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]

        for row in results:
            data = dict(zip(columns, row))

            base_url = "/download_noise_test_file"
            file_keys = [
                "arduino_yml_file",
                "hv_yml_file",
                "lv_yml_file",
                "iv_yml_file",
                "root_file",
            ]

            named_files = [
                {
                    "label": key,
                    "url": f"{base_url}/{data[key]}",
                    "mime": mimetypes.guess_type(data[key])[0]
                    or "application/octet-stream",
                }
                for key in file_keys
                if data.get(key)
            ]
            # Exclude already handled file names
            named_file_names = {data[key] for key in file_keys if data.get(key)}

            # Remaining files parsed with reusable function
            raw_file_string = data.get("test_files", "")
            all_files = [
                file
                for file in process_uploaded_files(raw_file_string, base_url)
                if file["name"] not in named_file_names
            ]

            data["named_files"] = named_files
            data["all_files"] = all_files

            noise_test_gipht.append(data)

            dca_logfiles = data.get("dca_logfiles")
            if dca_logfiles:
                logfiles = process_uploaded_logfiles(
                    dca_logfiles, base_url="/download_noise_test_dca_logs_file"
                )
                data["dca_logfiles"] = logfiles

            # print("DCA Logfiles Processed:", data["dca_logfiles"])

    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    return noise_test_gipht


def download_noise_test_file(filename):
    """
    Route to download files from the Noise Test GIPHT upload folder.
    """
    return serve_uploaded_file(NOISE_TEST_UPLOAD_FOLDER, filename)


def download_noise_test_dca_logs_file(filename):
    """
    Route to download files from the Noise Test GIPHT dca logs folder.
    """
    file_path = os.path.join(DCA_LOGS_NOISE_TEST, filename)
    if os.path.exists(file_path):
        return send_from_directory(DCA_LOGS_NOISE_TEST, filename, as_attachment=True)
    else:
        return "File Not Found", 404


def get_module_final_data():
    """
    Fetch Module Final data and join it with all relevant tables.
    Returns a list of dictionaries with structured data.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    module_final_data = []

    try:
        cursor.execute(
            """
            SELECT
                mf.id AS module_final_id,
                mf.module_name,
                mf.production_date,
                mf.files AS module_final_files,
                mf.comment AS module_final_comment,
                mf.status,
                mf.valid,
                mf.dca_upload_flag,
                mf.dca_logfiles,

                COALESCE(u.username, 'Unknown User') AS module_final_username,
                COALESCE(strftime('%Y-%m-%d %H:%M', dt.working_datetime), 'N/A') AS module_final_working_datetime,
                COALESCE(strftime('%Y-%m-%d %H:%M', dt.record_insertion_datetime), 'N/A') AS module_final_record_insertion_datetime,

                sg.module_id,

                COALESCE(s_top.sensor_id, 'Unknown Top Sensor') AS top_sensor_name,
                COALESCE(s_bottom.sensor_id, 'Unknown Bottom Sensor') AS bottom_sensor_name

            FROM ModuleFinalTable mf
            LEFT JOIN DateTimeTable dt ON mf.date_time_id = dt.id
            LEFT JOIN UserTable u ON mf.user_id = u.id
            LEFT JOIN SensorGluingTable sg ON mf.sensor_gluing_id = sg.id
            LEFT JOIN SensorTable s_top ON sg.top_sensor_id = s_top.id
            LEFT JOIN SensorTable s_bottom ON sg.bottom_sensor_id = s_bottom.id
            ORDER BY dt.working_datetime DESC
            """
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]

        for row in results:
            data = dict(zip(columns, row))
            data["all_files"] = process_uploaded_files(
                data.get("module_final_files"),
                base_url="/download_module_final_file",
            )
            module_final_data.append(data)

    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    print(f"Total Module Final Records Retrieved: {len(module_final_data)}")
    return module_final_data


def get_burnin_test_data():
    """
    Fetch Burn‑in Test data from BurninTestTable, join it with relevant tables, and return it as a list of dictionaries.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    burnin = []

    try:
        cur.execute(
            """
            SELECT
                b.id                AS primary_id,
                b.run,
                b.iteration_plan,
                b.run_status,
                b.files             AS test_files,
                b.comment,
                b.module_placement,
                b.burnin_box_root_file,
                b.power_supply_root_file,
                b.tracker_root_file,
                b.tracker_monitor_root_file,
                b.iteration_list,
                b.cycle_count,
                b.module1L_dca_upload_flag,
                b.module2L_dca_upload_flag,
                b.module3L_dca_upload_flag,
                b.module4L_dca_upload_flag,
                b.module5L_dca_upload_flag,
                b.module1R_dca_upload_flag,
                b.module2R_dca_upload_flag,
                b.module3R_dca_upload_flag,
                b.module4R_dca_upload_flag,
                b.module5R_dca_upload_flag,
                b.station_id,
                b.run_start_user_id,
                b.run_stop_user_id,
                COALESCE(us.username, 'Unknown User')          AS run_start_user,
                COALESCE(ue.username, 'Unknown User')          AS run_stop_user,
                COALESCE(ds.working_datetime, 'N/A')          AS run_start_date_time,
                COALESCE(ds.record_insertion_datetime, 'N/A') AS record_insertion_datetime,
                COALESCE(de.working_datetime, '')             AS run_stop_date_time,
                hg1l.module_id AS module1L_id,
                hg2l.module_id AS module2L_id,
                hg3l.module_id AS module3L_id,
                hg4l.module_id AS module4L_id,
                hg5l.module_id AS module5L_id,
                hg1r.module_id AS module1R_id,
                hg2r.module_id AS module2R_id,
                hg3r.module_id AS module3R_id,
                hg4r.module_id AS module4R_id,
                hg5r.module_id AS module5R_id
            FROM BurninTestTable b
            LEFT JOIN DateTimeTable ds ON b.run_start_date_time_id = ds.id
            LEFT JOIN DateTimeTable de ON b.run_stop_date_time_id = de.id
            LEFT JOIN UserTable us ON b.run_start_user_id = us.id
            LEFT JOIN UserTable ue ON b.run_stop_user_id = ue.id
            LEFT JOIN HybridGluingTable hg1l ON b.module1L_id = hg1l.id
            LEFT JOIN HybridGluingTable hg2l ON b.module2L_id = hg2l.id
            LEFT JOIN HybridGluingTable hg3l ON b.module3L_id = hg3l.id
            LEFT JOIN HybridGluingTable hg4l ON b.module4L_id = hg4l.id
            LEFT JOIN HybridGluingTable hg5l ON b.module5L_id = hg5l.id
            LEFT JOIN HybridGluingTable hg1r ON b.module1R_id = hg1r.id
            LEFT JOIN HybridGluingTable hg2r ON b.module2R_id = hg2r.id
            LEFT JOIN HybridGluingTable hg3r ON b.module3R_id = hg3r.id
            LEFT JOIN HybridGluingTable hg4r ON b.module4R_id = hg4r.id
            LEFT JOIN HybridGluingTable hg5r ON b.module5R_id = hg5r.id
            WHERE b.valid = 1
            ORDER BY ds.working_datetime DESC, b.id DESC
            """
        )
        rows = [dict(r) for r in cur.fetchall()]

        # ------------------------------------------------------------------
        # Query 2
        # ------------------------------------------------------------------
        potato_lookup = defaultdict(list)

        if rows:
            burnin_ids = [r["primary_id"] for r in rows]
            placeholders = ",".join("?" * len(burnin_ids))

            cur.execute(f"""
                SELECT
                    workflow_row,
                    module_name,
                    grade,
                    temperature,
                    run_type,
                    test_type,
                    dca_upload_flag,
                    working_datetime,
                    problem_type
                FROM (
                    SELECT
                        p.*,
                        RANK() OVER (
                            PARTITION BY
                                p.workflow_row,
                                p.module_name,
                                p.temperature,
                                p.run_type,
                                p.test_type
                            ORDER BY
                                p.grader_version DESC
                        ) AS rnk
                    FROM POTATOTABLE p
                    WHERE p.workflow_table = 'BurninTestTable'
                      AND p.workflow_row IN ({placeholders})
                )
                WHERE rnk = 1
                ORDER BY
                    workflow_row,
                    module_name,
                    working_datetime ASC;
            """, burnin_ids)

            for p in cur.fetchall():
                p = dict(p)

                potato_lookup[
                    (p["workflow_row"], p["module_name"])
                ].append({
                    "grade": p["grade"],
                    "temperature": p["temperature"],
                    "run_type": p["run_type"],
                    "test_type": p["test_type"],
                    "dca_upload_flag": bool(p["dca_upload_flag"]),
                    "working_datetime": p["working_datetime"],
                    "problem_type": p["problem_type"],
                })

        # ------------------------------------------------------------------
        # Build output
        # ------------------------------------------------------------------
        slots = (
            "1L", "2L", "3L", "4L", "5L",
            "1R", "2R", "3R", "4R", "5R",
        )

        for row in rows:
            for key in (
                "module1L_dca_upload_flag",
                "module2L_dca_upload_flag",
                "module3L_dca_upload_flag",
                "module4L_dca_upload_flag",
                "module5L_dca_upload_flag",
                "module1R_dca_upload_flag",
                "module2R_dca_upload_flag",
                "module3R_dca_upload_flag",
                "module4R_dca_upload_flag",
                "module5R_dca_upload_flag",
            ):
                row[key] = bool(row[key])

            row["all_files"] = process_uploaded_files(
                row.get("test_files"),
                base_url="/download_burnin_file",
            )

            # Attach all POTATOTABLE entries for each module
            for slot in slots:
                module_id = row[f"module{slot}_id"]

                row[f"module{slot}"] = potato_lookup.get(
                    (row["primary_id"], module_id),
                    []
                )

            burnin.append(row)
    finally:
        cur.close()
        conn.close()
    return burnin

def download_burnin_file(filename):
    """
    Route to download files from the Burn‑in Test upload folder.
    """
    return serve_uploaded_file(BURNIN_TEST_UPLOAD_FOLDER, filename)


def get_sensor_process_summary(sensor_name):
    """Collect one sensor's links across the whole sensor pipeline.

    Read-only chain of ``SELECT``s on ``DB_PATH``: resolves the sensor's
    row id, its (optional) sensor-gluing ``module_id`` and skeleton id,
    then lists rows for every sensor/assembly workflow table the sensor
    participates in (Kapton Gluing, HV Tail Bonding/Encapsulation/Pull
    Test, HV Isolation, IV Test, Sensor Gluing). Result rows point at the
    matching ``/workflow_viewer`` page via ``sensor_id=<sensor_name>``.

    Notes as coded: "Sensor Gluing" is queried by ``module_id`` and is
    skipped when the sensor has no module yet; the literal dict contains
    repeated "Sensor HV Tail Pull Test" entries, which collapse into a
    single dict key at construction. Never writes.

    Args:
        sensor_name: Exact ``SensorTable.sensor_id`` value; unknown or
            orientation-less sensors yield ``[]`` (message printed).

    Returns:
        List of dicts ``{"process", "record_id", "datetime", "url"}``,
        newest-first as returned by each query in table order.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    summary = []

    try:
        # Step 1: Get sensor_id from sensor_name
        cursor.execute(
            "SELECT id FROM SensorTable WHERE sensor_id = ? AND sensor_orientation IS NOT NULL",
            (sensor_name,),
        )

        result = cursor.fetchone()
        if not result:
            print(f"No sensor found with name: {sensor_name}")
            return []
        sensor_id = result[0]

        # Step 2: Get module_id from SensorGluingTable
        cursor.execute(
            """
            SELECT module_id FROM SensorGluingTable
            WHERE top_sensor_id = ? OR bottom_sensor_id = ?
        """,
            (sensor_id, sensor_id),
        )
        module_result = cursor.fetchone()
        module_id = module_result[0] if module_result else None

        # Step 3: Get skeleton_id from HybridGluingTable → SensorGluingTable
        cursor.execute(
            """
            SELECT sk.skeleton_id FROM SkeletonTable sk
            JOIN HybridGluingTable hg ON hg.skeleton_id = sk.skeleton_id
            JOIN SensorGluingTable sg ON hg.sensor_gluing_id = sg.id
            WHERE sg.top_sensor_id = ? OR sg.bottom_sensor_id = ?
        """,
            (sensor_id, sensor_id),
        )
        skeleton_result = cursor.fetchone()
        skeleton_id = skeleton_result[0] if skeleton_result else None

        # Step 4: Queries per process
        queries = {
            "Kapton Gluing": (
                """
                SELECT k.id, d.working_datetime
                FROM KaptonGluingTable k
                LEFT JOIN DateTimeTable d ON k.date_time_id = d.id
                WHERE k.sensor_id = ?
            """,
                sensor_id,
            ),
            "Sensor HV Tail Bonding": (
                """
                SELECT b.id, d.working_datetime
                FROM SensorHVTailBondingTable b
                LEFT JOIN DateTimeTable d ON b.date_time_id = d.id
                WHERE b.sensor_id = ?
            """,
                sensor_id,
            ),
            "Sensor HV Tail Encapsulation": (
                """
                SELECT e."id", d.working_datetime
                FROM SensorHVTailEncapsulationTable e
                LEFT JOIN DateTimeTable d ON e.date_time_id = d.id
                WHERE e.sensor_id = ?
            """,
                sensor_id,
            ),
            "Sensor HV Tail Pull Test": (
                """
                SELECT p.id, d.working_datetime
                FROM SensorHVTailPullTestTable p
                LEFT JOIN DateTimeTable d ON p.date_time_id = d.id
                WHERE p.sensor_id = ?
            """,
                sensor_id,
            ),
            "Sensor HV Tail Pull Test": (
                """
                SELECT p.id, d.working_datetime
                FROM SensorHVTailPullTestTable p
                LEFT JOIN DateTimeTable d ON p.date_time_id = d.id
                WHERE p.sensor_id = ?
            """,
                sensor_id,
            ),
            "Sensor HV Tail Pull Test": (
                """
                SELECT p.id, d.working_datetime
                FROM SensorHVTailPullTestTable p
                LEFT JOIN DateTimeTable d ON p.date_time_id = d.id
                WHERE p.sensor_id = ?
            """,
                sensor_id,
            ),
            "Sensor HV Tail Pull Test": (
                """
                SELECT p.id, d.working_datetime
                FROM SensorHVTailPullTestTable p
                LEFT JOIN DateTimeTable d ON p.date_time_id = d.id
                WHERE p.sensor_id = ?
            """,
                sensor_id,
            ),
            "Sensor-Kapton HV Isolation Test": (
                """
                SELECT h.id, d.working_datetime
                FROM HVTable h
                LEFT JOIN DateTimeTable d ON h.date_time_id = d.id
                WHERE h.sensor_id = ?
            """,
                sensor_id,
            ),
            "Sensor IV Test": (
                """
                SELECT i.id, d.working_datetime
                FROM IVTable i
                LEFT JOIN DateTimeTable d ON i.date_time_id = d.id
                WHERE i.sensor_id = ?
            """,
                sensor_id,
            ),
            "Sensor Gluing": (
                """
                SELECT sg.id, d.working_datetime
                FROM SensorGluingTable sg
                LEFT JOIN DateTimeTable d ON sg.date_time_id = d.id
                WHERE sg.module_id = ?
            """,
                module_id,
            ),
        }

        # Step 5: Execute queries
        seen_processes = set()
        for process, (query, value) in queries.items():
            if value is None or process in seen_processes:
                continue  # skip if mapping not found
            cursor.execute(query, (value,))
            rows = cursor.fetchall()
            for row in rows:
                summary.append(
                    {
                        "process": process,
                        "record_id": row[0],
                        "datetime": row[1],
                        "url": f"/workflow_viewer?workflow_name={process.replace(' ', '+')}&sensor_id={sensor_name}",
                    }
                )

    finally:
        cursor.close()
        conn.close()

    return summary


MODULE_COMMENT_QUERIES = [
    {
        "process": "Kapton Gluing",
        "sql": (
            "SELECT sg.module_id AS module_id, "
            "       kg.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       COALESCE(s.sensor_id, '') AS sensor_name, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       NULL AS side, "
            "       NULL AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info, "
            "       kg.files AS comment_files "
            "FROM KaptonGluingTable kg "
            "LEFT JOIN DateTimeTable d ON kg.date_time_id = d.id "
            "LEFT JOIN UserTable u ON kg.user_id = u.id "
            "LEFT JOIN SensorTable s ON kg.sensor_id = s.id "
            "LEFT JOIN SensorGluingTable sg "
            "       ON (sg.top_sensor_id = s.id OR sg.bottom_sensor_id = s.id) "
            "      AND sg.valid = 1 "
            "WHERE kg.valid = 1 "
            "  AND sg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(kg.comment, '')) <> ''"
        ),
        "module_filter": "sg.module_id = ?",
    },
    {
        "process": "Sensor HV Tail Bonding",
        "sql": (
            "SELECT sg.module_id AS module_id, "
            "       shb.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       COALESCE(s.sensor_id, '') AS sensor_name, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       NULL AS side, "
            "       NULL AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info, "
            "       shb.files AS comment_files "
            "FROM SensorHVTailBondingTable shb "
            "LEFT JOIN DateTimeTable d ON shb.date_time_id = d.id "
            "LEFT JOIN UserTable u ON shb.user_id = u.id "
            "LEFT JOIN SensorTable s ON shb.sensor_id = s.id "
            "LEFT JOIN SensorGluingTable sg "
            "       ON (sg.top_sensor_id = s.id OR sg.bottom_sensor_id = s.id) "
            "      AND sg.valid = 1 "
            "WHERE shb.valid = 1 "
            "  AND sg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(shb.comment, '')) <> ''"
        ),
        "module_filter": "sg.module_id = ?",
    },
    {
        "process": "Sensor HV Tail Encapsulation",
        "sql": (
            "SELECT sg.module_id AS module_id, "
            "       she.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       COALESCE(s.sensor_id, '') AS sensor_name, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       NULL AS side, "
            "       NULL AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info, "
            "       she.files AS comment_files "
            "FROM SensorHVTailEncapsulationTable she "
            "LEFT JOIN DateTimeTable d ON she.date_time_id = d.id "
            "LEFT JOIN UserTable u ON she.user_id = u.id "
            "LEFT JOIN SensorTable s ON she.sensor_id = s.id "
            "LEFT JOIN SensorGluingTable sg "
            "       ON (sg.top_sensor_id = s.id OR sg.bottom_sensor_id = s.id) "
            "      AND sg.valid = 1 "
            "WHERE she.valid = 1 "
            "  AND sg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(she.comment, '')) <> ''"
        ),
        "module_filter": "sg.module_id = ?",
    },
    {
        "process": "Sensor-Kapton HV Isolation Test",
        "sql": (
            "SELECT sg.module_id AS module_id, "
            "       hv.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       COALESCE(s.sensor_id, '') AS sensor_name, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       NULL AS side, "
            "       NULL AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info, "
            "       hv.files AS comment_files "
            "FROM HVTable hv "
            "LEFT JOIN DateTimeTable d ON hv.date_time_id = d.id "
            "LEFT JOIN UserTable u ON hv.user_id = u.id "
            "LEFT JOIN SensorTable s ON hv.sensor_id = s.id "
            "LEFT JOIN SensorGluingTable sg "
            "       ON (sg.top_sensor_id = s.id OR sg.bottom_sensor_id = s.id) "
            "      AND sg.valid = 1 "
            "WHERE hv.valid = 1 "
            "  AND sg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(hv.comment, '')) <> ''"
        ),
        "module_filter": "sg.module_id = ?",
    },
    {
        "process": "Sensor IV Test",
        "sql": (
            "SELECT sg.module_id AS module_id, "
            "       iv.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       COALESCE(s.sensor_id, '') AS sensor_name, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       NULL AS side, "
            "       NULL AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info, "
            "       iv.files AS comment_files "
            "FROM IVTable iv "
            "LEFT JOIN DateTimeTable d ON iv.date_time_id = d.id "
            "LEFT JOIN UserTable u ON iv.user_id = u.id "
            "LEFT JOIN SensorTable s ON iv.sensor_id = s.id "
            "LEFT JOIN SensorGluingTable sg "
            "       ON (sg.top_sensor_id = s.id OR sg.bottom_sensor_id = s.id) "
            "      AND sg.valid = 1 "
            "WHERE iv.valid = 1 "
            "  AND sg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(iv.comment, '')) <> ''"
        ),
        "module_filter": "sg.module_id = ?",
    },
    {
        "process": "Sensor Gluing",
        "sql": (
            "SELECT sg.module_id AS module_id, "
            "       sg.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       NULL AS sensor_name, "
            "       top_s.sensor_id AS top_sensor, "
            "       bottom_s.sensor_id AS bottom_sensor, "
            "       NULL AS side, "
            "       NULL AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info, "
            "       sg.files AS comment_files "
            "FROM SensorGluingTable sg "
            "LEFT JOIN DateTimeTable d ON sg.date_time_id = d.id "
            "LEFT JOIN UserTable u ON sg.user_id = u.id "
            "LEFT JOIN SensorTable top_s ON sg.top_sensor_id = top_s.id "
            "LEFT JOIN SensorTable bottom_s ON sg.bottom_sensor_id = bottom_s.id "
            "WHERE sg.valid = 1 "
            "  AND sg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(sg.comment, '')) <> ''"
        ),
        "module_filter": "sg.module_id = ?",
    },
    {
        "process": "Needle Metrology",
        "sql": (
            "SELECT sg.module_id AS module_id, "
            "       nm.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       NULL AS sensor_name, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       NULL AS side, "
            "       NULL AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info, "
            "       nm.files AS comment_files "
            "FROM NeedleMetrologyTable nm "
            "JOIN SensorGluingTable sg ON nm.sensor_gluing_id = sg.id "
            "LEFT JOIN DateTimeTable d ON nm.date_time_id = d.id "
            "LEFT JOIN UserTable u ON nm.user_id = u.id "
            "WHERE nm.valid = 1 "
            "  AND sg.valid = 1 "
            "  AND sg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(nm.comment, '')) <> ''"
        ),
        "module_filter": "sg.module_id = ?",
    },
    {
        "process": "Skeleton Preparation",
        "sql": (
            "SELECT hg.module_id AS module_id, "
            "       sk.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       NULL AS sensor_name, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       NULL AS side, "
            "       NULL AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info, "
            "       sk.files AS comment_files "
            "FROM SkeletonTable sk "
            "JOIN HybridGluingTable hg ON hg.skeleton_id = sk.id "
            "LEFT JOIN DateTimeTable d ON sk.date_time_id = d.id "
            "LEFT JOIN UserTable u ON sk.user_id = u.id "
            "WHERE sk.valid = 1 "
            "  AND hg.valid = 1 "
            "  AND hg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(sk.comment, '')) <> ''"
        ),
        "module_filter": "hg.module_id = ?",
    },
    {
        "process": "Skeleton Test",
        "sql": (
            "SELECT hg.module_id AS module_id, "
            "       st.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       NULL AS sensor_name, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       NULL AS side, "
            "       NULL AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info, "
            "       st.files AS comment_files "
            "FROM SkeletonTestTable st "
            "JOIN HybridGluingTable hg ON st.skeleton_id = hg.skeleton_id "
            "LEFT JOIN DateTimeTable d ON st.date_time_id = d.id "
            "LEFT JOIN UserTable u ON st.user_id = u.id "
            "WHERE st.valid = 1 "
            "  AND hg.valid = 1 "
            "  AND hg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(st.comment, '')) <> ''"
        ),
        "module_filter": "hg.module_id = ?",
    },
    {
        "process": "Hybrid Gluing",
        "sql": (
            "SELECT hg.module_id AS module_id, "
            "       hg.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       NULL AS sensor_name, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       NULL AS side, "
            "       NULL AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info, "
            "       hg.files AS comment_files "
            "FROM HybridGluingTable hg "
            "LEFT JOIN DateTimeTable d ON hg.date_time_id = d.id "
            "LEFT JOIN UserTable u ON hg.user_id = u.id "
            "WHERE hg.valid = 1 "
            "  AND hg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(hg.comment, '')) <> ''"
        ),
        "module_filter": "hg.module_id = ?",
    },
    {
        "process": "Pull Test",
        "sql": (
            "SELECT hg.module_id AS module_id, "
            "       pt.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       NULL AS sensor_name, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       NULL AS side, "
            "       pt.quadrant AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info, "
            "       pt.files AS comment_files "
            "FROM PullTestTable pt "
            "JOIN HybridGluingTable hg ON pt.hybrid_gluing_id = hg.id "
            "LEFT JOIN DateTimeTable d ON pt.date_time_id = d.id "
            "LEFT JOIN UserTable u ON pt.user_id = u.id "
            "WHERE pt.valid = 1 "
            "  AND hg.valid = 1 "
            "  AND hg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(pt.comment, '')) <> ''"
        ),
        "module_filter": "hg.module_id = ?",
    },
    {
        "process": "Wire Bonding",
        "sql": (
            "SELECT hg.module_id AS module_id, "
            "       wb.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       NULL AS sensor_name, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       NULL AS side, "
            "       NULL AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info, "
            "       wb.files AS comment_files "
            "FROM WireBondingTable wb "
            "JOIN HybridGluingTable hg ON wb.hybrid_gluing_id = hg.id "
            "LEFT JOIN DateTimeTable d ON wb.date_time_id = d.id "
            "LEFT JOIN UserTable u ON wb.user_id = u.id "
            "WHERE wb.valid = 1 "
            "  AND hg.valid = 1 "
            "  AND hg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(wb.comment, '')) <> ''"
        ),
        "module_filter": "hg.module_id = ?",
    },
    {
        "process": "Module Encapsulation",
        "sql": (
            "SELECT hg.module_id AS module_id, "
            "       me.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       NULL AS sensor_name, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       me.encapsulation_side AS side, "
            "       NULL AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info, "
            "       me.files AS comment_files "
            "FROM ModuleEncapsulationTable me "
            "JOIN HybridGluingTable hg ON me.hybrid_gluing_id = hg.id "
            "LEFT JOIN DateTimeTable d ON me.date_time_id = d.id "
            "LEFT JOIN UserTable u ON me.user_id = u.id "
            "WHERE me.valid = 1 "
            "  AND hg.valid = 1 "
            "  AND hg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(me.comment, '')) <> ''"
        ),
        "module_filter": "hg.module_id = ?",
    },
    {
        "process": "Module Encapsulation Glue Height Test",
        "sql": (
            "SELECT hg.module_id AS module_id, "
            "       ght.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       NULL AS sensor_name, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       ght.test_side AS side, "
            "       NULL AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info "
            "FROM ModuleEncapsulationGlueHeightTestTable ght "
            "JOIN ModuleEncapsulationTable me ON ght.module_encapsulation_id = me.id "
            "JOIN HybridGluingTable hg ON me.hybrid_gluing_id = hg.id "
            "LEFT JOIN DateTimeTable d ON ght.date_time_id = d.id "
            "LEFT JOIN UserTable u ON ght.user_id = u.id "
            "WHERE ght.valid = 1 "
            "  AND me.valid = 1 "
            "  AND hg.valid = 1 "
            "  AND hg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(ght.comment, '')) <> ''"
        ),
        "module_filter": "hg.module_id = ?",
    },
    {
        "process": "Noise Test GIPHT",
        "sql": (
            "SELECT hg.module_id AS module_id, "
            "       nt.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       NULL AS sensor_name, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       NULL AS side, "
            "       NULL AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info, "
            "       nt.files AS comment_files "
            "FROM NoiseTestGiphtTable nt "
            "JOIN HybridGluingTable hg ON nt.hybrid_gluing_id = hg.id "
            "LEFT JOIN DateTimeTable d ON nt.date_time_id = d.id "
            "LEFT JOIN UserTable u ON nt.user_id = u.id "
            "WHERE nt.valid = 1 "
            "  AND hg.valid = 1 "
            "  AND hg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(nt.comment, '')) <> ''"
        ),
        "module_filter": "hg.module_id = ?",
    },
    {
        "process": "Module Additional Comment",
        "sql": (
            "SELECT sg.module_id AS module_id, "
            "       mac.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), \n"
            "                COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), '')) AS recorded_at, \n"
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       NULL AS sensor_name, "
            "       NULL AS side, "
            "       NULL AS quadrant, "
            "       NULL AS status, "
            "       NULL AS extra_info, "
            "       mac.files AS comment_files "
            "FROM ModuleAdditionalCommentTable mac "
            "JOIN SensorGluingTable sg ON mac.sensor_gluing_id = sg.id "
            "LEFT JOIN DateTimeTable d ON mac.date_time_id = d.id "
            "LEFT JOIN UserTable u ON mac.user_id = u.id "
            "WHERE mac.valid = 1 "
            "  AND sg.valid = 1 "
            "  AND sg.module_id IS NOT NULL "
            "  AND (TRIM(COALESCE(mac.comment, '')) <> '' OR mac.files IS NOT NULL)"
        ),
        "module_filter": "sg.module_id = ?",
    },
    {
        "process": "Module Final",
        "sql": (
            "SELECT sg.module_id AS module_id, "
            "       mf.comment AS comment_text, "
            "       COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), '') AS recorded_at, "
            "       COALESCE(u.username, 'Unknown User') AS username, "
            "       NULL AS sensor_name, "
            "       NULL AS top_sensor, "
            "       NULL AS bottom_sensor, "
            "       NULL AS side, "
            "       NULL AS quadrant, "
            "       mf.status AS status, "
            "       NULL AS extra_info "
            "FROM ModuleFinalTable mf "
            "JOIN SensorGluingTable sg ON mf.sensor_gluing_id = sg.id "
            "LEFT JOIN DateTimeTable d ON mf.date_time_id = d.id "
            "LEFT JOIN UserTable u ON mf.user_id = u.id "
            "WHERE mf.valid = 1 "
            "  AND sg.valid = 1 "
            "  AND sg.module_id IS NOT NULL "
            "  AND TRIM(COALESCE(mf.comment, '')) <> ''"
        ),
        "module_filter": "sg.module_id = ?",
    },
]


def _parse_datetime_safe(value: str):
    """Parse a viewer datetime string, returning ``None`` on any mismatch.

    Read-only helper for sorting/merging viewer rows.

    Args:
        value: Datetime string in ``"%Y-%m-%d %H:%M:%S"`` or
            ``"%Y-%m-%d %H:%M"`` format; ``None``, ``""`` and ``"N/A"``
            return ``None`` immediately.

    Returns:
        The parsed ``datetime``, or ``None`` when no format matches
        (callers must treat ``None`` as unparseable, not as a fallback
        datetime).
    """
    if not value or value in {"", "N/A"}:
        return None

    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


COMMENT_FILES_BASE_URL_MAP = {
    "Kapton Gluing": "kapton_gluing",
    "Sensor HV Tail Bonding": "sensor_hv_tail_bonding",
    "Sensor HV Tail Encapsulation": "sensor_hv_tail_encapsulation",
    "Sensor-Kapton HV Isolation Test": "sensor_hv_isolation",
    "Sensor IV Test": "sensor_iv",
    "Sensor Gluing": "sensor_gluing",
    "Needle Metrology": "needle_metrology",
    "Skeleton Preparation": "skeleton",
    "Skeleton Test": "skeleton_test",
    "Hybrid Gluing": "hybrid_gluing",
    "Pull Test": "pull_test",
    "Wire Bonding": "wire_bonding",
    "Module Encapsulation": "module_encapsulation",
    "Noise Test GIPHT": "noise_test",
    "Module Additional Comment": "module_additional_comment",
}


def get_module_comments(module_id=None):
    """Collect all workflow comments across processes, one entry per comment.

    Read-only: runs every ``SELECT`` in ``MODULE_COMMENT_QUERIES`` against
    ``DB_PATH`` (each already restricted to valid rows with non-empty
    comment text; ``module_id`` given adds the query's ``module_filter``
    condition). Duplicate comments — same (module, process, text,
    recorded_at, username) — are dropped via a seen-set; comment files are
    turned into download link dicts using
    ``COMMENT_FILES_BASE_URL_MAP`` (``/download_<folder>_file``). Never
    writes.

    Sort: ascending by module id, then recorded datetime (unparseable
    dates sort as ``datetime.min``), then process name; the private
    ``_sort_key`` helper field is removed before returning.

    Args:
        module_id: Optional module name to restrict comments to; ``None``
            (default) collects comments for every module.

    Returns:
        List of comment dicts with keys ``module_id``, ``process``,
        ``comment``, ``recorded_at``, ``username``, ``sensor_name``,
        ``top_sensor``, ``bottom_sensor``, ``files``, ``side``,
        ``quadrant``, ``status`` and ``extra_info``.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    all_comments = []
    seen_entries = set()

    try:
        for query_info in MODULE_COMMENT_QUERIES:
            sql = query_info["sql"]
            params = []

            if module_id and query_info.get("module_filter"):
                sql = f"{sql} AND {query_info['module_filter']}"
                params.append(module_id)

            cursor.execute(sql, params)
            rows = cursor.fetchall()

            for row in rows:
                row_dict = dict(row)
                module_value = row_dict.get("module_id")
                comment_text = row_dict.get("comment_text")

                if not module_value or not comment_text or not comment_text.strip():
                    continue

                recorded_at = row_dict.get("recorded_at") or ""
                sort_key = _parse_datetime_safe(recorded_at)

                key = (
                    module_value,
                    query_info["process"],
                    comment_text.strip(),
                    recorded_at,
                    row_dict.get("username") or "",
                )

                if key in seen_entries:
                    continue
                files_folder = COMMENT_FILES_BASE_URL_MAP.get(query_info["process"])
                comment_files_raw = row_dict.get("comment_files")
                if files_folder and comment_files_raw:
                    entry_files = process_uploaded_files(
                        comment_files_raw, base_url=f"/download_{files_folder}_file"
                    )
                else:
                    entry_files = []
                seen_entries.add(key)

                entry = {
                    "module_id": module_value,
                    "process": query_info["process"],
                    "comment": comment_text.strip(),
                    "recorded_at": recorded_at,
                    "username": row_dict.get("username") or "",
                    "sensor_name": row_dict.get("sensor_name") or "",
                    "top_sensor": row_dict.get("top_sensor") or "",
                    "bottom_sensor": row_dict.get("bottom_sensor") or "",
                    "files": entry_files,
                    "side": row_dict.get("side") or "",
                    "quadrant": row_dict.get("quadrant") or "",
                    "status": row_dict.get("status") or "",
                    "extra_info": row_dict.get("extra_info") or "",
                    "_sort_key": sort_key,
                }

                all_comments.append(entry)
    finally:
        cursor.close()
        conn.close()

    all_comments.sort(
        key=lambda item: (
            item["module_id"],
            item["_sort_key"] or datetime.min,
            item["process"],
        ),
        reverse=True,
    )

    for entry in all_comments:
        entry.pop("_sort_key", None)

    return all_comments


def get_module_process_summary(module_id):
    """Collect one module's links across the whole module pipeline.

    Read-only: runs one ``SELECT`` per workflow (Kapton Gluing, sensor
    HV-tail steps, HV Isolation, IV Test, Sensor Gluing, Needle Metrology,
    Skeleton Preparation/Test, Hybrid Gluing, Pull Test, Wire Bonding,
    Module Encapsulation (+ glue height), Noise Test, Module Additional
    Comment, Module Final) against ``DB_PATH``, each following the
    module's lineage (top/bottom sensors, sensor-gluing id, skeleton,
    hybrid-gluing, module final row) and restricted to valid rows; the
    sensor-scoped tables bind ``module_id`` twice (top and bottom
    subselects). Every hit becomes an entry pointing at the matching
    ``/workflow_viewer`` page (``module_id=<module_id>``; Skeleton
    Preparation also pins ``id=<record_id>``). Never writes. No except
    clause: an ``sqlite3.Error`` propagates (cursor/connection closed via
    ``finally``).

    Args:
        module_id: Module name (``SensorGluingTable.module_id`` /
            ``HybridGluingTable.module_id`` value).

    Returns:
        List of dicts ``{"process", "record_id", "datetime", "url"}`` in
        ``queries`` order, rows in query order.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    summary = []

    try:
        queries = {
            "Kapton Gluing": """
                SELECT kg.id, d.working_datetime, s.sensor_id AS sensor_name
                FROM KaptonGluingTable kg
                LEFT JOIN DateTimeTable d ON kg.date_time_id = d.id
                LEFT JOIN SensorTable s ON kg.sensor_id = s.id
                WHERE kg.valid = 1 AND kg.sensor_id IN (
                      SELECT top_sensor_id FROM SensorGluingTable WHERE module_id = ? AND valid = 1
                      UNION
                      SELECT bottom_sensor_id FROM SensorGluingTable WHERE module_id = ? AND valid = 1
                  )
            """,
            "Sensor HV Tail Bonding": """
                SELECT b.id, d.working_datetime,s.sensor_id AS sensor_name
                FROM SensorHVTailBondingTable b
                LEFT JOIN DateTimeTable d ON b.date_time_id = d.id
                LEFT JOIN SensorTable s ON b.sensor_id = s.id
                WHERE b.sensor_id IN (
                      SELECT top_sensor_id FROM SensorGluingTable WHERE module_id = ? AND valid = 1
                      UNION
                      SELECT bottom_sensor_id FROM SensorGluingTable WHERE module_id = ? AND valid = 1
                  )
            """,
            "Sensor HV Tail Encapsulation": """
                SELECT e.id, d.working_datetime, s.sensor_id AS sensor_name
                FROM SensorHVTailEncapsulationTable e
                LEFT JOIN DateTimeTable d ON e.date_time_id = d.id
                LEFT JOIN SensorTable s ON e.sensor_id = s.id
                WHERE e.sensor_id IN (
                      SELECT top_sensor_id FROM SensorGluingTable WHERE module_id = ? AND valid = 1
                      UNION
                      SELECT bottom_sensor_id FROM SensorGluingTable WHERE module_id = ? AND valid = 1
                  )
            """,
            "Sensor HV Tail Pull Test": """
                SELECT p.id, d.working_datetime, s.sensor_id AS sensor_name
                FROM SensorHVTailPullTestTable p
                LEFT JOIN DateTimeTable d ON p.date_time_id = d.id
                LEFT JOIN SensorTable s ON p.sensor_id = s.id
                WHERE p.sensor_id IN (
                      SELECT top_sensor_id FROM SensorGluingTable WHERE module_id = ? AND valid = 1
                      UNION
                      SELECT bottom_sensor_id FROM SensorGluingTable WHERE module_id = ? AND valid = 1
                  )
            """,
            "Sensor-Kapton HV Isolation Test": """
                SELECT h.id, d.working_datetime, s.sensor_id AS sensor_name
                FROM HVTable h
                LEFT JOIN DateTimeTable d ON h.date_time_id = d.id
                LEFT JOIN SensorTable s ON h.sensor_id = s.id
                WHERE h.sensor_id IN (
                      SELECT top_sensor_id FROM SensorGluingTable WHERE module_id = ? AND valid = 1
                      UNION
                      SELECT bottom_sensor_id FROM SensorGluingTable WHERE module_id = ? AND valid = 1
                  )
            """,
            "Sensor IV Test": """
                SELECT i.id, d.working_datetime,s.sensor_id AS sensor_name
                FROM IVTable i
                LEFT JOIN DateTimeTable d ON i.date_time_id = d.id
                LEFT JOIN SensorTable s ON i.sensor_id = s.id
                WHERE i.sensor_id IN (
                    SELECT top_sensor_id FROM SensorGluingTable WHERE module_id = ? AND valid = 1
                    UNION
                    SELECT bottom_sensor_id FROM SensorGluingTable WHERE module_id = ? AND valid = 1
                )
            """,
            "Sensor Gluing": """
                SELECT sg.id, d.working_datetime
                FROM SensorGluingTable sg
                LEFT JOIN DateTimeTable d ON sg.date_time_id = d.id
                WHERE sg.module_id = ? AND sg.valid = 1
            """,
            "Needle Metrology": """
                SELECT nm.id, d.working_datetime
                FROM NeedleMetrologyTable nm
                LEFT JOIN DateTimeTable d ON nm.date_time_id = d.id
                WHERE nm.sensor_gluing_id = (
                    SELECT id FROM SensorGluingTable WHERE module_id = ? AND valid = 1
                )
            """,
            "Skeleton Preparation": """
                SELECT sk.id, d.working_datetime
                FROM SkeletonTable sk
                LEFT JOIN DateTimeTable d ON sk.date_time_id = d.id
                WHERE sk.id = (
                    SELECT skeleton_id FROM HybridGluingTable
                    WHERE module_id = ? AND valid = 1
                )
            """,
            "Skeleton Test": """
                SELECT st.id, d.working_datetime
                FROM SkeletonTestTable st
                LEFT JOIN DateTimeTable d ON st.date_time_id = d.id
                WHERE st.skeleton_id = (
                    SELECT skeleton_id FROM HybridGluingTable
                    WHERE module_id = ? AND valid = 1
                )
            """,
            "Hybrid Gluing": """
                SELECT hg.id, d.working_datetime
                FROM HybridGluingTable hg
                LEFT JOIN DateTimeTable d ON hg.date_time_id = d.id
                WHERE hg.module_id = ? AND hg.valid = 1
            """,
            "Pull Test": """
                SELECT pt.id, d.working_datetime
                FROM PullTestTable pt
                LEFT JOIN DateTimeTable d ON pt.date_time_id = d.id
                WHERE pt.hybrid_gluing_id = (
                    SELECT id FROM HybridGluingTable WHERE module_id = ? AND valid = 1
                )
            """,
            "Wire Bonding": """
                SELECT wb.id, d.working_datetime
                FROM WireBondingTable wb
                JOIN HybridGluingTable hg ON wb.hybrid_gluing_id = hg.id
                LEFT JOIN DateTimeTable d ON wb.date_time_id = d.id
                WHERE wb.valid = 1 AND hg.module_id = ?
            """,
            "Module Encapsulation": """
                SELECT me.id, d.working_datetime
                FROM ModuleEncapsulationTable me
                JOIN HybridGluingTable hg ON me.hybrid_gluing_id = hg.id
                LEFT JOIN DateTimeTable d ON me.date_time_id = d.id
                WHERE me.valid = 1 AND hg.module_id = ?
            """,
            "Module Encapsulation Glue Height Test": """
                SELECT ght.id, d.working_datetime
                FROM ModuleEncapsulationGlueHeightTestTable ght
                JOIN ModuleEncapsulationTable me ON ght.module_encapsulation_id = me.id
                JOIN HybridGluingTable hg ON me.hybrid_gluing_id = hg.id
                LEFT JOIN DateTimeTable d ON ght.date_time_id = d.id
                WHERE ght.valid = 1 AND me.valid = 1 AND hg.module_id = ?
            """,
            "Noise Test GIPHT": """
                SELECT nt.id, d.working_datetime
                FROM NoiseTestGIPHTTable nt
                LEFT JOIN DateTimeTable d ON nt.date_time_id = d.id
                WHERE nt.hybrid_gluing_id = (
                    SELECT id FROM HybridGluingTable WHERE module_id = ? AND valid = 1
                )
            """,
            "Burnin Test": """
                SELECT bt.id,
                       d.working_datetime
                FROM BurninTestTable bt
                LEFT JOIN DateTimeTable d ON bt.run_stop_date_time_id = d.id
                WHERE bt.valid = 1
                  AND ? IN (
                      SELECT hg.module_id
                      FROM HybridGluingTable hg
                      WHERE hg.valid = 1
                        AND hg.id IN (
                            bt.module1L_id, bt.module2L_id, bt.module3L_id, bt.module4L_id, bt.module5L_id,
                            bt.module1R_id, bt.module2R_id, bt.module3R_id, bt.module4R_id, bt.module5R_id
                        )
                  )
            """,
            "Module Final": """
                SELECT mf.id, d.working_datetime
                FROM ModuleFinalTable mf
                LEFT JOIN DateTimeTable d ON mf.date_time_id = d.id
                WHERE mf.valid = 1 AND mf.module_name = ?
            """,
            "Module Additional Comment": """
                SELECT mac.id, d.working_datetime
                FROM ModuleAdditionalCommentTable mac
                JOIN SensorGluingTable sg ON mac.sensor_gluing_id = sg.id
                LEFT JOIN DateTimeTable d ON mac.date_time_id = d.id
                WHERE mac.valid = 1 AND sg.valid = 1 AND sg.module_id = ?
            """,
        }

        for process, query in queries.items():
            if process in {
                "Sensor IV Test",
                "Sensor HV Tail Bonding",
                "Sensor HV Tail Encapsulation",
                "Sensor HV Tail Pull Test",
                "Sensor-Kapton HV Isolation Test",
                "Kapton Gluing",
            }:
                cursor.execute(query, (module_id, module_id))
            elif process == "Module Final":
                cursor.execute(query, (module_id,))
            else:
                cursor.execute(query, (module_id,))

            rows = cursor.fetchall()
            for row in rows:
                if process == "Skeleton Preparation":
                    url = f"/workflow_viewer?workflow_name={process.replace(' ', '+')}&id={row[0]}&module_id={module_id}"
                else:
                    url = f"/workflow_viewer?workflow_name={process.replace(' ', '+')}&module_id={module_id}"

                summary.append(
                    {
                        "process": process,
                        "record_id": row[0],
                        "datetime": row[1],
                        "url": url,
                        # "url": f"/workflow_viewer?workflow_name={process.replace(' ', '+')}&module_id={module_id}",
                    }
                )

    finally:
        cursor.close()
        conn.close()

    return summary


def get_elog_data():
    """
    Fetch ELOG data from ElogTable and return it as a list of dictionaries.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    module_lookup_conn = None
    module_lookup_cursor = None
    elog_data = []

    try:
        cursor.execute(
            """
            SELECT
                e.id,
                e.action,
                e.date_time_id,
                e.user_id,
                e.table_name,
                e.table_rows,
                e.remarks_material_receiver,

                COALESCE(u.username, 'Unknown User') AS username,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime
            FROM ElogTable e
            LEFT JOIN DateTimeTable d ON e.date_time_id = d.id
            LEFT JOIN UserTable u ON e.user_id = u.id
            ORDER BY d.record_insertion_datetime DESC
        """
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]

        module_lookup_conn = sqlite3.connect(DB_PATH)
        module_lookup_cursor = module_lookup_conn.cursor()

        def build_map_sql(query):
            """Run a SELECT on the lookup connection and build an id-to-value map.

            Private helper of ``get_elog_data`` (closes over its separate
            ``module_lookup_conn`` sqlite3 connection). Executes a
            two-column query — first column the workflow-table id, second
            the module id/name — and returns ``{column1: column2}``,
            skipping rows whose key or value is NULL/empty.

            Args:
                query: SQL SELECT string returning at least two columns;
                    only the first two values of each row are used.

            Returns:
                Dict mapping row id (first column) to module id/name
                (second column); entries with NULL keys or falsy values
                are dropped. An empty dict when the query yields no rows.
            """
            cur = module_lookup_conn.cursor()
            cur.execute(query)
            rows = cur.fetchall()
            cur.close()
            return {
                row[0]: row[1] for row in rows if row and row[0] is not None and row[1]
            }

        def build_map_from_helper(helper_func, key_field, value_field):
            """Build an id-to-module map from a ``get_*`` helper's record dicts.

            Private helper of ``get_elog_data``; the SQL-free counterpart
            of ``build_map_sql``. Calls ``helper_func()`` (one of the
            module's ``get_*`` read-model functions returning a list of
            dicts) and maps each record's ``key_field`` (workflow-table id)
            to its ``value_field`` (module id). Records with a None key or
            falsy value are skipped.

            Args:
                helper_func: zero-argument callable returning a list of
                    dicts (or None).
                key_field: dict key holding the workflow-table row id.
                value_field: dict key holding the module id.

            Returns:
                Dict mapping row id to module id; None when
                ``helper_func()`` raises; empty dict when it returns None
                or no usable records.
            """
            try:
                data = helper_func()
            except Exception:
                return None

            mapping = {}
            for item in data or []:
                key = item.get(key_field)
                value = item.get(value_field)
                if key is not None and value:
                    mapping[key] = value
            return mapping

        module_map_builders = {
            "ModuleAdditionalCommentTable": lambda: build_map_sql(
                """
                SELECT mac.id, sg.module_id
                FROM ModuleAdditionalCommentTable mac
                JOIN SensorGluingTable sg ON mac.sensor_gluing_id = sg.id
                """
            ),
            "HybridGluingTable": lambda: build_map_from_helper(
                get_hybrid_gluing, "test_id", "module_id"
            ),
            "ModuleEncapsulationTable": lambda: build_map_from_helper(
                get_module_encapsulation_data, "test_id", "module_id"
            ),
            "ModuleEncapsulationGlueHeightTestTable": lambda: build_map_from_helper(
                get_module_encapsulation_glue_height_tests, "test_id", "module_id"
            ),
            "NoiseTestGiphtTable": lambda: build_map_from_helper(
                get_noise_test, "test_id", "module_id"
            ),
            "PullTestTable": lambda: build_map_from_helper(
                get_pull_test_data, "test_id", "module_id"
            ),
            "WireBondingTable": lambda: build_map_from_helper(
                get_wire_bonding_data, "test_id", "module_id"
            ),
            "NeedleMetrologyTable": lambda: build_map_from_helper(
                get_needle_metrology, "id", "module_id"
            ),
            "SensorGluingTable": lambda: build_map_from_helper(
                get_sensor_gluing_data, "test_id", "module_id"
            ),
            "SkeletonTable": lambda: build_map_from_helper(
                lambda: get_skeleton_tests(fetch_only_skeleton=True),
                "skeleton_id",
                "module_id",
            ),
            "SkeletonTestTable": lambda: build_map_from_helper(
                get_skeleton_tests,
                "test_id",
                "module_id",
            ),
            "KaptonGluingTable": lambda: build_map_sql(
                """
                SELECT kg.id,
                       sg.module_id
                FROM KaptonGluingTable kg
                JOIN SensorGluingTable sg
                       ON sg.top_sensor_id = kg.sensor_id OR sg.bottom_sensor_id = kg.sensor_id
                WHERE sg.module_id IS NOT NULL
                """
            ),
            "SensorHVTailBondingTable": lambda: build_map_sql(
                """
                SELECT sb.id,
                       sg.module_id
                FROM SensorHVTailBondingTable sb
                JOIN SensorGluingTable sg
                       ON sg.top_sensor_id = sb.sensor_id OR sg.bottom_sensor_id = sb.sensor_id
                WHERE sg.module_id IS NOT NULL
                """
            ),
            "SensorHVTailEncapsulationTable": lambda: build_map_sql(
                """
                SELECT se.id,
                       sg.module_id
                FROM SensorHVTailEncapsulationTable se
                JOIN SensorGluingTable sg
                       ON sg.top_sensor_id = se.sensor_id OR sg.bottom_sensor_id = se.sensor_id
                WHERE sg.module_id IS NOT NULL
                """
            ),
            "HVTable": lambda: build_map_sql(
                """
                SELECT hv.id,
                       sg.module_id
                FROM HVTable hv
                JOIN SensorGluingTable sg
                       ON sg.top_sensor_id = hv.sensor_id OR sg.bottom_sensor_id = hv.sensor_id
                WHERE sg.module_id IS NOT NULL
                """
            ),
            "IVTable": lambda: build_map_sql(
                """
                SELECT iv.id,
                       sg.module_id
                FROM IVTable iv
                JOIN SensorGluingTable sg
                       ON sg.top_sensor_id = iv.sensor_id OR sg.bottom_sensor_id = iv.sensor_id
                WHERE sg.module_id IS NOT NULL
                """
            ),
            "BurninTestTable": lambda: build_map_sql(
                """
                SELECT bt.id,
                       TRIM(
                           COALESCE('module1L=' || hg1l.module_id || ', ', '') ||
                           COALESCE('module2L=' || hg2l.module_id || ', ', '') ||
                           COALESCE('module3L=' || hg3l.module_id || ', ', '') ||
                           COALESCE('module4L=' || hg4l.module_id || ', ', '') ||
                           COALESCE('module5L=' || hg5l.module_id || ', ', '') ||
                           COALESCE('module1R=' || hg1r.module_id || ', ', '') ||
                           COALESCE('module2R=' || hg2r.module_id || ', ', '') ||
                           COALESCE('module3R=' || hg3r.module_id || ', ', '') ||
                           COALESCE('module4R=' || hg4r.module_id || ', ', '') ||
                           COALESCE('module5R=' || hg5r.module_id, '')
                       , ', ')
                FROM BurninTestTable bt
                LEFT JOIN HybridGluingTable hg1l ON bt.module1L_id = hg1l.id
                LEFT JOIN HybridGluingTable hg2l ON bt.module2L_id = hg2l.id
                LEFT JOIN HybridGluingTable hg3l ON bt.module3L_id = hg3l.id
                LEFT JOIN HybridGluingTable hg4l ON bt.module4L_id = hg4l.id
                LEFT JOIN HybridGluingTable hg5l ON bt.module5L_id = hg5l.id
                LEFT JOIN HybridGluingTable hg1r ON bt.module1R_id = hg1r.id
                LEFT JOIN HybridGluingTable hg2r ON bt.module2R_id = hg2r.id
                LEFT JOIN HybridGluingTable hg3r ON bt.module3R_id = hg3r.id
                LEFT JOIN HybridGluingTable hg4r ON bt.module4R_id = hg4r.id
                LEFT JOIN HybridGluingTable hg5r ON bt.module5R_id = hg5r.id
                """
            ),
            "ModuleFinalTable": lambda: build_map_sql(
                "SELECT id, module_name FROM ModuleFinalTable"
            ),
        }

        cached_module_maps = {}

        def get_or_build_module_map(table_name):
            """Return the cached id-to-module map for a table, building it once.

            Private helper of ``get_elog_data``. Resolves the elog row's
            ``table_name`` to the mapping used to translate ``table_rows``
            ids into module names. The first call for a table runs its
            builder from ``module_map_builders`` (a raw-SQL or ``get_*``
            helper based map) and stores the result in the enclosing
            ``cached_module_maps`` dict; later calls return the cached
            value, so each table's lookup query runs at most once per
            ``get_elog_data`` call.

            Args:
                table_name: elog ``table_name`` value, e.g.
                    ``"HybridGluingTable"``; unknown names have no builder.

            Returns:
                Dict mapping workflow-table row id to module id/name; None
                when ``table_name`` has no builder in
                ``module_map_builders``. Results (including None) are
                cached, so a None is returned on every later call too.
            """
            if table_name in cached_module_maps:
                return cached_module_maps[table_name]

            builder = module_map_builders.get(table_name)
            mapping = builder() if builder else None
            cached_module_maps[table_name] = mapping
            return mapping

        def shorten_burnin_module_names(module_names):
            """Shorten a burn-in slot list to bare module serial suffixes.

            Private helper of ``get_elog_data`` for BurninTestTable rows.
            Takes the comma-separated module-name string produced by the
            burn-in map builder (slot-labelled entries like
            ``"module1L=2S_18_C_NIS-101, module2R=..."`` or plain module
            names) and replaces each full module name with the serial
            suffix from ``split_module_name`` (e.g. ``"101"`` for
            ``"2S_18_C_NIS-101"``), dropping slot labels. Empty entries
            are skipped.

            Args:
                module_names: comma-separated slot-labelled or plain
                    module names, or None/empty.

            Returns:
                Comma-joined string of bare serial suffixes; the input
                unchanged when it is falsy or yields no parsable entries
                (so None stays None).
            """
            if not module_names:
                return module_names

            shortened = []
            for name in str(module_names).split(","):
                cleaned = name.strip()
                if not cleaned:
                    continue
                if "=" in cleaned:
                    slot, module_name = cleaned.split("=", 1)
                    _, suffix = split_module_name(module_name.strip())
                    shortened.append(suffix or module_name.strip())
                else:
                    _, suffix = split_module_name(cleaned)
                    shortened.append(suffix or cleaned)
            return ", ".join(shortened) if shortened else module_names

        def filter_burnin_modules_for_action(module_names, action):
            """Keep only the burn-in slots named in the elog action text.

            Private helper of ``get_elog_data`` for BurninTestTable DCA
            rows. Scans ``action`` for slot tokens (``module1L`` …
            ``module5R``, case-insensitive, in first-occurrence order),
            then reorders the slot-labelled module list to match those
            tokens, keeping each slot's module (or ``"-"`` when the slot
            has no entry in the list).

            Args:
                module_names: comma-separated slot-labelled module names
                    (``"module1L=<name>, ..."``), or None/empty.
                action: elog action string naming the affected slots;
                    None/empty or a string without slot tokens leaves the
                    input unchanged.

            Returns:
                Comma-joined subset of module names in action order; the
                input unchanged when it or ``action`` is falsy, when the
                action names no slots, or when nothing remains after
                filtering.
            """
            if not module_names or not action:
                return module_names

            selected_slots = []
            for match in re.findall(r"\bmodule[1-5][lr]\b", str(action), re.IGNORECASE):
                slot = match.lower()
                if slot not in selected_slots:
                    selected_slots.append(slot)
            if not selected_slots:
                return module_names

            modules_by_slot = {}
            for module_label in str(module_names).split(","):
                cleaned = module_label.strip()
                if not cleaned:
                    continue
                parts = cleaned.split("=", 1)
                slot = parts[0].strip().lower()
                modules_by_slot[slot] = parts[1].strip() if len(parts) > 1 else cleaned

            filtered = [modules_by_slot.get(slot, "-") for slot in selected_slots]
            return ", ".join(filtered) if filtered else module_names

        def format_burnin_dca_action(action):
            """Rewrite a burn-in DCA elog action into a slot summary line.

            Private helper of ``get_elog_data`` for BurninTestTable rows
            whose action mentions a DCA upload. Collects the slot tokens
            (``module1L`` … ``module5R``) appearing in ``action``,
            case-preserved and deduplicated in first-occurrence order, and
            replaces the raw action text with the fixed summary
            ``"Marked DCA uploaded: <slots>"``.

            Args:
                action: elog action string; expected to contain ``"dca"``
                    (case-insensitive). The falsy/no-DCA/no-slot cases
                    return the input unchanged but are unreachable via
                    the only caller, which pre-checks for ``"dca"``.

            Returns:
                The formatted ``"Marked DCA uploaded: ..."`` string, or
                the input unchanged when it is falsy, lacks ``"dca"`` (the
                input's original case), or names no slots.
            """
            # Caller (line 3283) pre-checks "dca" in action, so this guard's
            # False arc is unreachable (root AGENTS.md §12, Unreachable Code).
            if not action or "dca" not in str(action).lower():  # pragma: no cover
                return action

            cleaned_slots = []
            for slot_match in re.finditer(
                r"\bmodule[1-5][lr]\b", str(action), re.IGNORECASE
            ):
                slot = slot_match.group(0)
                if slot not in cleaned_slots:
                    cleaned_slots.append(slot)

            if not cleaned_slots:
                return action

            return f"Marked DCA uploaded: {', '.join(cleaned_slots)}"

        for row in results:
            data = dict(zip(columns, row))

            table_name = data.get("table_name")
            row_id = data.get("table_rows")
            module_name = None

            try:
                row_id_int = int(row_id)
            except (TypeError, ValueError):
                row_id_int = None

            if row_id_int is not None:
                module_map = get_or_build_module_map(table_name)
                if module_map:
                    module_name = module_map.get(row_id_int)
                    if module_name is None:
                        module_name = module_map.get(str(row_id_int))

            if table_name == "BurninTestTable":
                if "dca" in str(data.get("action", "")).lower():
                    module_name = filter_burnin_modules_for_action(
                        module_name, data.get("action")
                    )
                    data["action"] = format_burnin_dca_action(data.get("action"))
                module_name = shorten_burnin_module_names(module_name)

            data["module_name"] = module_name
            elog_data.append(data)

    except sqlite3.Error as e:
        print(f"Database Error: {e}")
    finally:
        if module_lookup_cursor:
            module_lookup_cursor.close()
        if module_lookup_conn:
            module_lookup_conn.close()
        cursor.close()
        conn.close()

    print("Fetched ELog entries:", len(elog_data))
    return elog_data


def download_elog_file(filename):
    """
    Route to download files from the ELOG upload folder.
    """
    return serve_uploaded_file(ELOG_UPLOAD_FOLDER, filename)

def get_module_additional_comment_data():
    """
    Fetch Module Additional Comment data from ModuleAdditionalCommentTable.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    records = []

    try:
        cursor.execute(
            """
            SELECT
                mac.id,
                mac.comment,
                mac.files,
                mac.valid,
                mac.sensor_gluing_id,
                COALESCE(u.username, 'Unknown User') AS username,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,
                COALESCE(sg.module_id, '') AS module_id
            FROM ModuleAdditionalCommentTable mac
            LEFT JOIN DateTimeTable d ON mac.date_time_id = d.id
            LEFT JOIN UserTable u ON mac.user_id = u.id
            LEFT JOIN SensorGluingTable sg ON mac.sensor_gluing_id = sg.id
            ORDER BY d.working_datetime DESC
            """
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]

        for row in results:
            data = dict(zip(columns, row))
            data["all_files"] = process_uploaded_files(
                data.get("files"),
                base_url="/download_module_additional_comment_file",
            )
            records.append(data)

    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    print(f"Total Module Additional Comment Records Retrieved: {len(records)}")
    return records


def download_module_additional_comment_file(filename):
    """
    Route to download files from the Module Additional Comment upload folder.
    """
    upload_folder = "DATABASE/UPLOADS/module_additional_comment_resources/"
    return serve_uploaded_file(upload_folder, filename)

def get_sensor_hv_tail_bonding():
    """
    Fetch Sensor HV Tail Bonding data from SensorHVTailBondingTable and return it as a list of dictionaries.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    sensor_hv_tail_bonding_tests = []

    try:
        cursor.execute(
            """
            SELECT
                shb.id AS test_id,
                shb.comment AS test_comment,
                COALESCE(shb.files, '') AS test_files,
                shb.status,
                shb.status_history,
                shb.valid,
                shb.date_time_id AS test_date_time_id,
                shb.user_id AS test_user_id,
                shb.temp_humi_dew_id AS test_temp_humi_dew_id,
                shb.sensor_id AS test_sensor_id,
                shb.jig_id AS test_jig_id,
                shb.station_id AS test_station_id,
                s.sensor_position,
                s.sensor_orientation,

                COALESCE(s.sensor_id, 'Unknown Sensor') AS sensor_name,
                COALESCE(j.name, 'Unknown Jig') AS jig_name,
                COALESCE(st.station_name, 'Unknown Station') AS station_name,
                COALESCE(u.username, 'Unknown User') AS username,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,
                COALESCE(th.temperature, 'N/A') AS temperature,
                COALESCE(th.humidity, 'N/A') AS humidity,
                COALESCE(th.dew_point, 'N/A') AS dew_point,
                COALESCE(bw.spool_id, 'Unknown Bond Wire') AS bond_wire_batch_id,
                COALESCE(wt.wedge_tool_id, 'Unknown Wedge Tool') AS wedge_tool_id,
                COALESCE(sg.module_id, '') AS module_id

            FROM SensorHVTailBondingTable shb
            LEFT JOIN DateTimeTable d ON shb.date_time_id = d.id
            LEFT JOIN SensorTable s ON shb.sensor_id = s.id
            LEFT JOIN SensorGluingTable sg
                   ON sg.valid = 1 AND (sg.top_sensor_id = s.id OR sg.bottom_sensor_id = s.id)
            LEFT JOIN JigTable j ON shb.jig_id = j.id
            LEFT JOIN StationTable st ON shb.station_id = st.id
            LEFT JOIN UserTable u ON shb.user_id = u.id
            LEFT JOIN TempHumiDewTable th ON shb.temp_humi_dew_id = th.id
            LEFT JOIN BondWireTable bw ON shb.bond_wire_id = bw.id
            LEFT JOIN WireBonderWedgeToolTable wt ON shb.wire_bonder_wedge_tool_id = wt.id
            ORDER BY d.working_datetime DESC
            """
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]

        for row in results:
            data = dict(zip(columns, row))
            data["all_files"] = process_uploaded_files(
                data.get("test_files"),
                base_url="/download_sensor_hv_tail_bonding_file",
            )
            sensor_hv_tail_bonding_tests.append(data)

    except sqlite3.Error as e:  # pragma: no cover -- unreachable except: static schema, SELECT-only query (root AGENTS.md §12, Unreachable Code).
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    print(f"Total Sensor HV Tail Bonding Records Retrieved: {len(sensor_hv_tail_bonding_tests)}")
    return sensor_hv_tail_bonding_tests


def download_sensor_hv_tail_bonding_file(filename):
    """
    Route to download files from the Sensor HV Tail Bonding upload folder.
    """
    return serve_uploaded_file(SENSOR_HV_TAIL_BONDING_UPLOAD_FOLDER, filename)