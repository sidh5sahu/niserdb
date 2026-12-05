"""Workflow viewer pages: read-only browser for all workflow tables.

This module implements the ``/workflow_viewer`` URL area (the Flask route in
``app.py`` delegates here). It selects rows from the SQLite database passed to
the ORM app (``DATABASE/DB/nisers.db``, the path baked into ``query_db`` and
``DB_PATH``; the same file the SQLAlchemy app uses) via raw ``sqlite3``
queries (``query_db``) and helpers from ``utilities/viewer_tools.py``, then
renders one ``viewer_template/*.html`` page per workflow. Everything here is
read-only: it only runs ``SELECT``s and never writes, inserts, or updates —
the app writes exclusively through the form routes.

The selected workflow arrives via the ``workflow_name`` query parameter and
dispatches to a per-workflow branch (Material Receiver, Visual Inspection,
Kapton Gluing, ...); each branch applies optional id/user/sort filters and
returns a paginated template render. The elog page is not a workflow branch:
it is served by ``elog_viewer()`` at ``/elog_viewer``.
"""
import sqlite3
from flask import render_template, request, redirect, url_for
from utilities.viewer_tools import (
    get_sensor_hv_tail_bonding,
    get_module_additional_comment_data,
    get_module_final_data,
    get_material_receiver_data,
    get_sensor_iv_tests,
    get_sensor_hv_isolation_tests,
    get_needle_metrology,
    get_skeleton_tests,
    get_kapton_gluing_data,
    get_noise_test,
    get_sensor_hv_tail_encapsulation,
    get_hybrid_gluing,
    get_sensor_gluing_data,
    get_pull_test_data,
    get_wire_bonding_data,
    get_module_encapsulation_data,
    get_module_encapsulation_glue_height_tests,
    get_burnin_test_data,
    get_elog_data,
    get_sensor_hv_tail_pull_test
)
from operator import itemgetter
from datetime import datetime
from urllib.parse import quote
import re

visual_inspection_item_mapping = {
    "VSensorTable": "sensor_id",
    "VFEHTable": "feh_id",
    "VSEHTable": "seh_id",
    "VMainBridgeTable": "main_bridge_id",
    "VStumpBridgeTable": "stump_bridge_id",
}

DB_PATH = "DATABASE/DB/nisers.db"


def _paginate_list(data, page: int, per_page: int):
    """Slice ``data`` into one page and describe the resulting pagination.

    Read-only helper used by every workflow-viewer page. ``per_page`` of 0 or
    negative disables pagination (the whole list is returned as page 1).

    Args:
        data: Full list of row dicts for the page.
        page: 1-based page number requested by the user; clamped to
            ``[1, total_pages]`` (or forced to 1 when ``data`` is empty).
        per_page: Rows per page; 0 or negative returns everything.

    Returns:
        Tuple ``(sliced, pagination)`` where ``sliced`` is the list of rows
        for this page and ``pagination`` is a dict with keys ``page``,
        ``per_page``, ``total``, ``total_pages``, ``has_prev``, ``has_next``,
        ``prev_page``, ``next_page``, ``first_page``, ``last_page`` (pagination
        URLs are added later by ``_render_paginated``).
    """
    total = len(data)

    # 0 -> show everything,  -1 -> also show everything (just in case)
    if per_page == 0 or per_page < 0:
        # No real pagination – everything fits on one page
        per_page = total if total else 1   # avoid division‑by‑zero later
        page = 1
        sliced = data                      # whole list
        pagination = {
            "page": 1,
            "per_page": per_page,
            "total": total,
            "total_pages": 1,
            "has_prev": False,
            "has_next": False,
            "prev_page": 1,
            "next_page": 1,
            "first_page": 1,
            "last_page": 1,
            # URLs will be generated later in _render_paginated()
        }
        return sliced, pagination

    total_pages = max(1, (total + per_page - 1) // per_page) if total else 1

    if page is None or page < 1:
        page = 1
    if total:
        page = min(page, total_pages)
        start = (page - 1) * per_page
        end = start + per_page
        sliced = data[start:end]
    else:
        page = 1
        sliced = []

    has_prev = page > 1
    has_next = total > 0 and page < total_pages

    pagination = {
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages if total else 1,
        "has_prev": has_prev,
        "has_next": has_next,
        "prev_page": page - 1 if has_prev else 1,
        "next_page": page + 1 if has_next else (total_pages if total else 1),
        "first_page": 1,
        "last_page": total_pages if total else 1,
    }

    return sliced, pagination


def _render_paginated(template_name, data_key, data, extra_context, page, per_page):
    """Paginate ``data`` and render ``template_name`` with the result.

    Wraps ``_paginate_list`` and adds first/prev/next/last pagination URLs
    (built with ``url_for`` for the current endpoint while preserving all
    other query parameters), then renders the template. Read-only.

    Args:
        template_name: Template path, e.g. ``viewer_template/elog_viewer.html``.
        data_key: Context variable name under which the page's row list is
            passed to the template.
        data: Full (filtered and sorted) list of row dicts to paginate.
        extra_context: Additional template context; ``None`` means none.
            Overridden if it contains ``data_key`` or ``pagination``.
        page: 1-based page number (from the ``page`` query parameter).
        per_page: Rows per page; 0 or negative shows everything.

    Returns:
        Rendered template response for the requested page.
    """
    items, pagination = _paginate_list(list(data), page, per_page)

    base_params = request.args.to_dict(flat=True)
    base_params.pop("page", None)
    base_params["per_page"] = per_page

    def _build_url(target_page):
        return url_for(request.endpoint, **base_params, page=target_page)

    pagination.update(
        {
            "first_url": _build_url(pagination["first_page"]),
            "prev_url": _build_url(pagination["prev_page"]),
            "next_url": _build_url(pagination["next_page"]),
            "last_url": _build_url(pagination["last_page"]),
        }
    )

    context = dict(extra_context or {})
    context[data_key] = items
    context["pagination"] = pagination

    return render_template(template_name, **context)


def sort_by_datetime(data, order="asc"):
    """Sort workflow rows by ``working_datetime``.

    Tries the ``"%Y-%m-%d %H:%M:%S"`` format first, then falls back to
    ``"%Y-%m-%d %H:%M"``. If neither parses, the error is printed and the
    original, unsorted ``data`` is returned. Read-only; returns a new list.

    Args:
        data: List of row dicts, each with a ``working_datetime`` key.
        order: ``"asc"`` (default) or ``"desc"``; any other value sorts
            ascending.

    Returns:
        A new sorted list, or ``data`` unchanged if parsing failed.
    """
    try:
        return sorted(
            data,
            key=lambda t: datetime.strptime(t["working_datetime"], "%Y-%m-%d %H:%M:%S"),
            reverse=(order == "desc"),
        )
    except ValueError:
        try:
            return sorted(
                data,
                key=lambda t: datetime.strptime(
                    t["working_datetime"], "%Y-%m-%d %H:%M"
                ),
                reverse=(order == "desc"),
            )
        except Exception as e:
            print("⚠️ Sorting failed:", e)
            return data


def sort_by_insertion_datetime(data, order="asc"):
    """Sort workflow rows by ``record_insertion_datetime``.

    Each row's value (defaulting to ``"N/A"`` when the key is missing) is
    parsed as ``"%Y-%m-%d %H:%M:%S"`` or ``"%Y-%m-%d %H:%M"``; unparseable
    values sort first (``datetime.min``). Read-only; returns a new list.

    Args:
        data: List of row dicts, each with a ``record_insertion_datetime``
            key (missing keys tolerated).
        order: ``"asc"`` (default) or ``"desc"``; any other value sorts
            ascending.

    Returns:
        The list sorted by insertion datetime.
    """
    def parse_datetime(val):
        try:
            return datetime.strptime(val, "%Y-%m-%d %H:%M:%S")
        except:
            try:
                return datetime.strptime(val, "%Y-%m-%d %H:%M")
            except:
                return datetime.min

    try:
        return sorted(
            data,
            key=lambda t: parse_datetime(t.get("record_insertion_datetime", "N/A")),
            reverse=(order == "desc"),
        )
    except Exception as e:  # pragma: no cover -- unreachable: parse_datetime never raises, so sorted() over dicts with .get cannot throw (root AGENTS.md §12)
        print("⚠️ Final fallback: Insertion datetime sort failed:", e)
        return data


def sort_by_field(data, field, order="asc", tiebreaker="record_insertion_datetime"):
    """Sort workflow rows by a custom field using a natural-sort key.

    The primary key is a "natural" sort of the row's ``field`` value (digits
    compared numerically, letters case-insensitively), broken by
    ``tiebreaker`` parsed as ``"%Y-%m-%d %H:%M"`` (unparseable or missing
    values sort first via ``datetime.min``). Read-only; returns a new list.

    Args:
        data: List of row dicts.
        field: Dict key to sort by (e.g. ``"material_name"``).
        order: ``"asc"`` (default) or ``"desc"``; any other value sorts
            ascending.
        tiebreaker: Key used as secondary sort when ``field`` values are
            equal; defaults to ``"record_insertion_datetime"``.

    Returns:
        The list sorted by ``(natural_key(field), tiebreaker datetime)``.
    """
    def natural_key(s):
        try:
            s = str(s or "")
            return [
                int(text) if text.isdigit() else text.lower()
                for text in re.split(r"(\d+)", s)
            ]
        except Exception as e:  # pragma: no cover -- unreachable: str()/.isdigit()/re.split cannot raise here (root AGENTS.md §12)
            print(f"⚠️ natural_key error: {e} → value: {s}")
            return [s]

    def parse_datetime_safe(entry):
        try:
            return datetime.strptime(entry.get(tiebreaker, ""), "%Y-%m-%d %H:%M")
        except Exception:
            return datetime.min

    try:
        return sorted(
            data,
            key=lambda x: (natural_key(x.get(field)), parse_datetime_safe(x)),
            reverse=(order == "desc"),
        )
    except Exception as e:  # pragma: no cover -- unreachable: natural_key/parse_datetime_safe never raise, so sorted() cannot throw (root AGENTS.md §12)
        print(f"⚠️ Field sort failed for '{field}':", e)
        return data


def query_db(query, args=(), one=False):
    """Run one read-only SQLite query against ``DATABASE/DB/nisers.db``.

    Opens a fresh ``sqlite3`` connection to the database backing the app
    (the same file the SQLAlchemy app writes through its ``db_dir``
    configuration), executes ``query``, fetches all rows, and closes the
    connection. Used only for ``SELECT`` statements by the workflow-viewer
    pages; never commits or writes.

    Args:
        query: SQL statement to execute (should be a ``SELECT``).
        args: Positional parameters bound into the query.
        one: When True, return the first row only.

    Returns:
        A list of ``sqlite3.Row`` objects, the first row (or ``None`` if
        the query returned no rows) when ``one`` is True, or an empty list
        if the query raised an ``sqlite3.Error`` (the error is printed).
    """
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    try:
        cur.execute(query, args)
        rv = cur.fetchall()
        return (rv[0] if rv else None) if one else rv
    except sqlite3.Error as e:
        print(f"SQL Error: {e}")
        return []
    finally:
        cur.close()
        conn.close()


def workflow_viewer():
    """GET /workflow_viewer -- render the page for the selected workflow.

    Reached through the ``workflow_viewer_route`` wrapper in ``app.py``
    (login required there); this function itself carries no decorator.

    Inputs (query parameters): ``workflow_name`` (required selector; e.g.
    ``"Material Receiver"``, ``"Visual Inspection"``, ``"Kapton Gluing"``,
    ``"Sensor Gluing"``, ``"Needle Metrology"``, ``"Skeleton Test"``,
    ``"Wire Bonding"``, ``"Noise Test Gipht"`` and other workflow labels), plus
    filters that vary per workflow: ``id`` (row or part id),
    ``user`` (username, matched case-insensitively), ``sort_by``
    (``"date"`` or ``"insertion"``, or a field name for the natural sort),
    ``order`` (``"asc"``/``"desc"``, default ``asc``), ``page`` (default 1),
    ``per_page`` (default 30; <=0 resets to 30), and workflow-specific keys
    such as ``sensor_id``, ``module_id``, ``station``, ``category``.

    Dispatches on ``workflow_name``: each branch pulls rows via
    ``utilities.viewer_tools.get_*`` helpers or raw ``query_db`` SELECTs
    against ``DATABASE/DB/nisers.db`` (all read-only; nothing is written,
    invalidated, or consumed here), drops rows with a falsy ``valid`` flag
    where a valid column exists, applies the given filters and sorting,
    and returns ``_render_paginated`` with the workflow's
    ``viewer_template/*.html`` template. Unknown/empty ``workflow_name``
    renders the ``viewer_template/workflow_viewer.html`` index.

    Response:
        200 with the rendered workflow page (paginated table); no
        redirects.
    """
    workflow_name = request.args.get("workflow_name", "")
    raw_id = request.args.get("id")
    username = request.args.get("user", "").lower()
    sort_by = request.args.get("sort_by")
    order = request.args.get("order", "asc")
    page = request.args.get("page", default=1, type=int) or 1
    per_page = request.args.get("per_page", default=30, type=int) or 30
    if per_page <= 0:
        per_page = 30
    materials = []
    inspections = []

    if workflow_name == "Material Receiver":
        category = request.args.get("category")
        material_data = get_material_receiver_data()
        material_data = [t for t in material_data if t.get("valid", True) == True]

        if raw_id:
            try:
                raw_id = int(raw_id)
                material_data = [t for t in material_data if t["test_id"] == raw_id]
            except ValueError:
                material_data = []
        if username:
            material_data = [
                t for t in material_data if t.get("username", "").lower() == username
            ]
        if category:
            material_data = [
                t
                for t in material_data
                if t["material_name"].lower() == category.lower()
            ]
        if sort_by == "date":
            material_data = sort_by_datetime(material_data, order)
        elif sort_by == "insertion":
            material_data = sort_by_insertion_datetime(material_data, order)

        return _render_paginated(
            "viewer_template/material_receiver_viewer.html",
            "material_data",
            material_data,
            {
                "workflow_name": "Material Receiver",
                "sort_enabled": True,
                "custom_sort_fields": ["material_name"],
                "category_selected": category,
            },
            page,
            per_page,
        )

    elif workflow_name == "Visual Inspection":
        inspections = []
        materials = set()  # Collect unique material names
        selected_material_id = request.args.get("id", None)

        for table, id_column in visual_inspection_item_mapping.items():
            # Collect unique material IDs for dropdown
            material_ids_query = f"SELECT DISTINCT {id_column} FROM {table} WHERE {id_column} IS NOT NULL;"
            print(f"Executing query: {material_ids_query}")
            material_ids = query_db(material_ids_query)
            print(f"Material IDs from {table}: {material_ids}")
            materials.update(m[id_column] for m in material_ids)

            # Query data (filtered if a material is selected)
            if selected_material_id:
                query = f"""
                    SELECT v.id, v.files, v.comment, v.user_id, v.{id_column} AS material_id,
                        v.station_id, v.temp_humi_dew_id,
                        COALESCE(d.working_datetime, 'N/A') AS working_datetime,
                        COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime,
                        '{table}' AS material_type
                    FROM {table} v
                    LEFT JOIN DateTimeTable d ON v.date_time_id = d.id
                    WHERE v.{id_column} = ?;  -- Filter by selected material ID
                """
                print(
                    f"Executing query: {query} with parameter: {selected_material_id}"
                )
                inspections.extend(query_db(query, (selected_material_id,)))
            else:
                query = f"""
                    SELECT v.id, v.files, v.comment, v.user_id, v.{id_column} AS material_id,
                        v.station_id, v.temp_humi_dew_id,
                        COALESCE(d.working_datetime, 'N/A') AS working_datetime,
                        COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime,
                        '{table}' AS material_type
                    FROM {table} v
                    LEFT JOIN DateTimeTable d ON v.date_time_id = d.id;
                """
                print(f"Executing query: {query}")
                inspections.extend(query_db(query))

        print(f"Inspections: {inspections}")
        print(f"Materials: {sorted(materials)}")
        print(f"Selected Material ID: {selected_material_id}")

        material_options = sorted(materials)
        return _render_paginated(
            "viewer_template/visual_inspection_viewer.html",
            "inspections",
            inspections,
            {
                "workflow_name": workflow_name,
                "materials": material_options,
                "selected_material_id": selected_material_id,
            },
            page,
            per_page,
        )

    elif workflow_name == "Kapton Gluing":
        sensor_id = request.args.get("sensor_id")
        module_id_filter = request.args.get("module_id")
        kapton_gluing = get_kapton_gluing_data()
        kapton_gluing = [t for t in kapton_gluing if t.get("valid", True) == True]


        if raw_id:
            try:
                raw_id = int(raw_id)
                kapton_gluing = [t for t in kapton_gluing if t["id"] == raw_id]
            except ValueError:
                kapton_gluing = []
        if username:
            kapton_gluing = [
                t for t in kapton_gluing if t.get("username", "").lower() == username
            ]
        if sensor_id:
            kapton_gluing = [t for t in kapton_gluing if t["sensor_name"] == sensor_id]
        if module_id_filter:
            kapton_gluing = [t for t in kapton_gluing if t.get("module_id") == module_id_filter]
        if sort_by == "date":
            kapton_gluing = sort_by_datetime(kapton_gluing, order)
        elif sort_by == "insertion":
            kapton_gluing = sort_by_insertion_datetime(kapton_gluing, order)
        if sort_by == "sensor_name":
            kapton_gluing = sort_by_field(kapton_gluing, "sensor_name", order)

        return _render_paginated(
            "viewer_template/kapton_gluing_viewer.html",
            "kapton_gluing",
            kapton_gluing,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["sensor_name"],
            },
            page,
            per_page,
        )

    elif workflow_name == "Sensor HV Tail Bonding":
        sensor_id = request.args.get("sensor_id")
        module_id_filter = request.args.get("module_id")
        sensor_hv_tail_bonding = get_sensor_hv_tail_bonding()
        sensor_hv_tail_bonding = [
            t for t in sensor_hv_tail_bonding if t.get("valid", True) == True
        ]

        if raw_id:
            try:
                raw_id = int(raw_id)
                sensor_hv_tail_bonding = [
                    t for t in sensor_hv_tail_bonding if t["test_id"] == raw_id
                ]
            except ValueError:
                sensor_hv_tail_bonding = []
        if username:
            sensor_hv_tail_bonding = [
                t
                for t in sensor_hv_tail_bonding
                if t.get("username", "").lower() == username
            ]
        if module_id_filter:
            sensor_hv_tail_bonding = [
                t
                for t in sensor_hv_tail_bonding
                if t.get("module_id") == module_id_filter
            ]
        if sensor_id:
            sensor_hv_tail_bonding = [
                t for t in sensor_hv_tail_bonding if t["sensor_name"] == sensor_id
            ]
        if sort_by == "date":
            sensor_hv_tail_bonding = sort_by_datetime(sensor_hv_tail_bonding, order)
        elif sort_by == "insertion":
            sensor_hv_tail_bonding = sort_by_insertion_datetime(
                sensor_hv_tail_bonding, order
            )
        if sort_by == "sensor_id":
            sensor_hv_tail_bonding = sort_by_field(
                sensor_hv_tail_bonding, "sensor_name", order
            )

        return _render_paginated(
            "viewer_template/sensor_hv_tail_bonding_viewer.html",
            "sensor_hv_tail_bonding",
            sensor_hv_tail_bonding,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["sensor_id"],
            },
            page,
            per_page,
        )

    elif workflow_name == "Sensor HV Tail Encapsulation":
        sensor_id = request.args.get("sensor_id")
        module_id_filter = request.args.get("module_id")
        sensor_hv_tail_encapsulation = get_sensor_hv_tail_encapsulation()
        sensor_hv_tail_encapsulation = [
            t for t in sensor_hv_tail_encapsulation if t.get("valid", True) == True
        ]

        if raw_id:
            try:
                raw_id = int(raw_id)
                sensor_hv_tail_encapsulation = [
                    t for t in sensor_hv_tail_encapsulation if t["test_id"] == raw_id
                ]
            except ValueError:
                sensor_hv_tail_encapsulation = []
        if username:
            sensor_hv_tail_encapsulation = [
                t
                for t in sensor_hv_tail_encapsulation
                if t.get("username", "").lower() == username
            ]
        if module_id_filter:
            sensor_hv_tail_encapsulation = [
                t
                for t in sensor_hv_tail_encapsulation
                if t.get("module_id") == module_id_filter
            ]
        if sensor_id:
            sensor_hv_tail_encapsulation = [
                t for t in sensor_hv_tail_encapsulation if t["sensor_name"] == sensor_id
            ]
        if sort_by == "date":
            sensor_hv_tail_encapsulation = sort_by_datetime(
                sensor_hv_tail_encapsulation, order
            )
        elif sort_by == "insertion":
            sensor_hv_tail_encapsulation = sort_by_insertion_datetime(
                sensor_hv_tail_encapsulation, order
            )
        if sort_by == "sensor_name":
            sensor_hv_tail_encapsulation = sort_by_field(
                sensor_hv_tail_encapsulation, "sensor_name", order
            )

        return _render_paginated(
            "viewer_template/sensor_hv_tail_encapsulation_viewer.html",
            "sensor_hv_tail_encapsulation",
            sensor_hv_tail_encapsulation,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["sensor_name"],
            },
            page,
            per_page,
        )
    elif workflow_name == "Sensor HV Tail Pull Test":
        sensor_id = request.args.get("sensor_id")
        module_id_filter = request.args.get("module_id")
        sensor_hv_tail_pull_test = get_sensor_hv_tail_pull_test()
        sensor_hv_tail_pull_test = [
            t for t in sensor_hv_tail_pull_test if t.get("valid", True) == True
        ]
        if raw_id:
            try:
                raw_id = int(raw_id)
                sensor_hv_tail_pull_test = [
                    t for t in sensor_hv_tail_pull_test if t["test_id"] == raw_id
                ]
            except ValueError:
                sensor_hv_tail_pull_test = []
        if username:
            sensor_hv_tail_pull_test = [
                t
                for t in sensor_hv_tail_pull_test
                if t.get("username", "").lower() == username
            ]
        if module_id_filter:
            sensor_hv_tail_pull_test = [
                t
                for t in sensor_hv_tail_pull_test
                if t.get("module_id") == module_id_filter
            ]
        if sensor_id:
            sensor_hv_tail_pull_test = [
                t for t in sensor_hv_tail_pull_test if t["sensor_name"] == sensor_id
            ]
        if sort_by == "date":
            sensor_hv_tail_pull_test = sort_by_datetime(
                sensor_hv_tail_pull_test, order
            )
        elif sort_by == "insertion":
            sensor_hv_tail_pull_test = sort_by_insertion_datetime(
                sensor_hv_tail_pull_test, order
            )
        if sort_by == "sensor_name":
            sensor_hv_tail_pull_test = sort_by_field(
                sensor_hv_tail_pull_test, "sensor_name", order
            )

        return _render_paginated(
            "viewer_template/sensor_hv_tail_pull_test_viewer.html",
            "records",
            sensor_hv_tail_pull_test,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["sensor_name"],
            },
            page,
            per_page,
        )
    elif workflow_name == "Sensor-Kapton HV Isolation Test":
        hv_tests = []
        sensor_id = request.args.get("sensor_id")
        module_id_filter = request.args.get("module_id")
        hv_tests = get_sensor_hv_isolation_tests()
        hv_tests = [t for t in hv_tests if t.get("valid", True) == True]

        if raw_id:
            try:
                raw_id = int(raw_id)
                hv_tests = [t for t in hv_tests if t["id"] == raw_id]
            except ValueError:
                hv_tests = []
        if username:
            hv_tests = [
                t for t in hv_tests if t.get("username", "").lower() == username
            ]
        if sensor_id:
            hv_tests = [t for t in hv_tests if t["sensor_name"] == sensor_id]
        if module_id_filter:
            hv_tests = [t for t in hv_tests if t.get("module_id") == module_id_filter]
        print(hv_tests)
        if sort_by == "date":
            hv_tests = sort_by_datetime(hv_tests, order)
        elif sort_by == "insertion":
            hv_tests = sort_by_insertion_datetime(hv_tests, order)
        if sort_by == "sensor_name":
            hv_tests = sort_by_field(hv_tests, "sensor_name", order)

        return _render_paginated(
            "viewer_template/sensor_kapton_hv_isolation_test_viewer.html",
            "hv_tests",
            hv_tests,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["sensor_name"],
            },
            page,
            per_page,
        )

    elif workflow_name == "Sensor IV Test":
        sensor_id = request.args.get("sensor_id")
        module_id_filter = request.args.get("module_id")
        iv_tests = get_sensor_iv_tests()
        iv_tests = [t for t in iv_tests if t.get("valid", True) == True]

        conn = sqlite3.connect("DATABASE/DB/nisers.db")
        cursor = conn.cursor()
        for iv in iv_tests:
            sensor = iv.get("sensor_id")
            cursor.execute(
                """
                SELECT module_id FROM SensorGluingTable
                WHERE top_sensor_id = ? OR bottom_sensor_id = ?
                """,
                (sensor, sensor),
            )
            result = cursor.fetchone()
            iv["module_id"] = result[0] if result else None

        cursor.close()
        conn.close()

        if raw_id:
            try:
                raw_id = int(raw_id)
                iv_tests = [t for t in iv_tests if t["id"] == raw_id]
            except ValueError:
                iv_tests = []
        if username:
            iv_tests = [
                t for t in iv_tests if t.get("username", "").lower() == username
            ]
        if module_id_filter:
            iv_tests = [t for t in iv_tests if t.get("module_id") == module_id_filter]
        if sensor_id:
            iv_tests = [t for t in iv_tests if t["sensor_name"] == sensor_id]
        if sort_by == "date":
            iv_tests = sort_by_datetime(iv_tests, order)
        elif sort_by == "insertion":
            iv_tests = sort_by_insertion_datetime(iv_tests, order)
        if sort_by == "sensor_name":
            iv_tests = sort_by_field(iv_tests, "sensor_name", order)

        return _render_paginated(
            "viewer_template/sensor_iv_test_viewer.html",
            "iv_tests",
            iv_tests,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["sensor_name"],
            },
            page,
            per_page,
        )

    elif workflow_name == "Sensor Gluing":
        sensor_id = request.args.get("sensor_id")
        module_id = request.args.get("module_id")
        sensor_gluing = get_sensor_gluing_data()
        sensor_gluing = [t for t in sensor_gluing if t.get("valid", True) == True]

        for row in sensor_gluing:
            # 1) Needle-Metrology dependency
            needle = query_db(
                "SELECT valid FROM NeedleMetrologyTable "
                "WHERE sensor_gluing_id = ? AND valid = 1 LIMIT 1",
                (row["test_id"],),
                one=True,
            )
            row["needle_metrology_invalidated"] = needle is None

            # 2) Hybrid-Gluing dependency
            hybrid = query_db(
                "SELECT valid FROM HybridGluingTable "
                "WHERE module_id = ? AND valid = 1 LIMIT 1",
                (row["module_id"],),
                one=True,
            )
            row["hybrid_gluing_invalidated"] = hybrid is None

            # 3) Pull-Test dependency
            pull = query_db(
                """
                SELECT 1
                FROM   PullTestTable
                WHERE  hybrid_gluing_id = (
                        SELECT id
                        FROM   HybridGluingTable
                        WHERE  module_id = ?
                    )
                AND  valid = 1
                LIMIT 1
                """,
                (row["module_id"],),
                one=True,
            )
            row["pull_test_invalidated"] = pull is None

        if raw_id:
            try:
                raw_id = int(raw_id)
                sensor_gluing = [t for t in sensor_gluing if t["test_id"] == raw_id]
            except ValueError:
                sensor_gluing = []
        if username:
            sensor_gluing = [
                t for t in sensor_gluing if t.get("username", "").lower() == username
            ]
        if sensor_id:
            sensor_gluing = [
                t
                for t in sensor_gluing
                if t["top_sensor_name"] == sensor_id
                or t["bottom_sensor_name"] == sensor_id
            ]

        if module_id:
            sensor_gluing = [
                t for t in sensor_gluing if t.get("module_id") == module_id
            ]
        if sort_by == "date":
            sensor_gluing = sort_by_datetime(sensor_gluing, order)
        elif sort_by == "insertion":
            sensor_gluing = sort_by_insertion_datetime(sensor_gluing, order)
        if sort_by == "module_id":
            sensor_gluing = sort_by_field(sensor_gluing, "module_id", order)

        return _render_paginated(
            "viewer_template/sensor_gluing_viewer.html",
            "sensor_gluing",
            sensor_gluing,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["module_id"],
            },
            page,
            per_page,
        )

    elif workflow_name == "Needle Metrology":
        module_id = request.args.get("module_id")
        needle_metrology = get_needle_metrology()
        needle_metrology = [t for t in needle_metrology if t.get("valid", True) == True]

        if raw_id:
            try:
                raw_id = int(raw_id)
                needle_metrology = [t for t in needle_metrology if t["id"] == raw_id]
            except ValueError:
                needle_metrology = []
        if username:
            needle_metrology = [
                t for t in needle_metrology if t.get("username", "").lower() == username
            ]
        if module_id:
            conn = sqlite3.connect("DATABASE/DB/nisers.db")
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id FROM SensorGluingTable WHERE module_id = ?",
                (module_id,),
            )
            result = cursor.fetchone()
            cursor.close()
            conn.close()

            if result:
                sensor_gluing_id = result[0]
                needle_metrology = [
                    n
                    for n in needle_metrology
                    if n.get("sensor_gluing_id") == sensor_gluing_id
                ]

        if sort_by == "date":
            needle_metrology = sort_by_datetime(needle_metrology, order)
        elif sort_by == "insertion":
            needle_metrology = sort_by_insertion_datetime(needle_metrology, order)
        if sort_by == "module_id":
            needle_metrology = sort_by_field(needle_metrology, "module_id", order)

        return _render_paginated(
            "viewer_template/needle_metrology_viewer.html",
            "needle_metrology",
            needle_metrology,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["module_id"],
            },
            page,
            per_page,
        )

    elif workflow_name == "Skeleton Preparation":
        module_id = request.args.get("module_id")
        skeleton_preparation = [
            p
            for p in get_skeleton_tests(fetch_only_skeleton=True)
            if p.get("valid", True)
        ]
        still_valid_ids = {
            t["skeleton_skeleton_id"]
            for t in get_skeleton_tests(fetch_only_skeleton=False)
            if t.get("valid", True)
        }

        for p in skeleton_preparation:
            p["skeleton_test_invalidated"] = (
                p["skeleton_skeleton_id"] not in still_valid_ids
            )
            print(
                "[DBG] prep",
                p["skeleton_skeleton_id"],
                "flag=",
                p["skeleton_test_invalidated"],
            )
            if "skeleton_working_datetime" in p:  # pragma: no branch -- COALESCE always yields the key; false arc unreachable (root AGENTS.md §12)
                p["working_datetime"] = p["skeleton_working_datetime"]

            if "skeleton_record_insertion_datetime" in p:  # pragma: no branch -- COALESCE always yields the key; false arc unreachable (root AGENTS.md §12)
                p["record_insertion_datetime"] = p["skeleton_record_insertion_datetime"]

            print("DBG field:", p.get("skeleton_id"), "→", type(p.get("skeleton_id")))
            print("DBG skeleton_skeleton_id:", p.get("skeleton_skeleton_id"))

        if raw_id:
            try:
                raw_id = int(raw_id)
                skeleton_preparation = [
                    p for p in skeleton_preparation if p["skeleton_id"] == raw_id
                ]
            except ValueError:
                skeleton_preparation = []
        if username:
            skeleton_preparation = [
                p
                for p in skeleton_preparation
                if p.get("username", "").lower() == username
            ]
        if module_id:
            skeleton_preparation = [
                p for p in skeleton_preparation if p["module_id"] == module_id
            ]

        if sort_by == "date":
            skeleton_preparation = sort_by_datetime(skeleton_preparation, order)
        elif sort_by == "insertion":
            skeleton_preparation = sort_by_insertion_datetime(
                skeleton_preparation, order
            )
        if sort_by == "skeleton_id":
            skeleton_preparation = sort_by_field(
                skeleton_preparation, "skeleton_skeleton_id", order
            )

        return _render_paginated(
            "viewer_template/skeleton_preparation_viewer.html",
            "skeleton_preparation",
            skeleton_preparation,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["skeleton_id"],
            },
            page,
            per_page,
        )

    elif workflow_name == "Skeleton Test":
        module_id = request.args.get("module_id")
        skeleton_id = request.args.get("skeleton_id")
        skeleton_test = get_skeleton_tests(fetch_only_skeleton=False)
        skeleton_test = [nt for nt in skeleton_test if nt.get("valid", True)]
        for entry in skeleton_test:
            row = query_db(
                "SELECT valid FROM SkeletonTable WHERE skeleton_id = ?",
                (entry["skeleton_skeleton_id"],),
                one=True,
            )
            entry["skeleton_invalidated"] = bool(row and row["valid"] == 0)
            if "test_working_datetime" in entry:  # pragma: no branch -- COALESCE always yields the key; false arc unreachable (root AGENTS.md §12)
                entry["working_datetime"] = entry["test_working_datetime"]

            if "test_record_insertion_datetime" in entry:  # pragma: no branch -- COALESCE always yields the key; false arc unreachable (root AGENTS.md §12)
                entry["record_insertion_datetime"] = entry[
                    "test_record_insertion_datetime"
                ]

        if raw_id:
            try:
                raw_id = int(raw_id)
                skeleton_test = [nt for nt in skeleton_test if nt["test_id"] == raw_id]
            except ValueError:
                skeleton_test = []
        if username:
            skeleton_test = [
                nt for nt in skeleton_test if nt.get("username", "").lower() == username
            ]
        if module_id:
            skeleton_test = [nt for nt in skeleton_test if nt["module_id"] == module_id]
        elif skeleton_id:
            skeleton_test = [
                nt for nt in skeleton_test if nt["skeleton_skeleton_id"] == skeleton_id
            ]

        if sort_by == "date":
            skeleton_test = sort_by_datetime(skeleton_test, order)
        elif sort_by == "insertion":
            skeleton_test = sort_by_insertion_datetime(skeleton_test, order)
        if sort_by == "skeleton_id":
            skeleton_test = sort_by_field(skeleton_test, "skeleton_skeleton_id", order)

        return _render_paginated(
            "viewer_template/skeleton_test_viewer.html",
            "skeleton_tests",
            skeleton_test,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["skeleton_id"],
            },
            page,
            per_page,
        )

    elif workflow_name == "Hybrid Gluing":
        module_id = request.args.get("module_id")
        hybrid_gluing = get_hybrid_gluing()
        hybrid_gluing = [t for t in hybrid_gluing if t.get("valid", True) == True]
        for entry in hybrid_gluing:
            noise = query_db(
                "SELECT valid FROM NoiseTestGIPHTTable WHERE hybrid_gluing_id = ? AND valid = 1 LIMIT 1",
                (entry["test_id"],),
                one=True,
            )
            entry["noise_test_invalidated"] = noise is None

        if raw_id:
            try:
                raw_id = int(raw_id)
                hybrid_gluing = [nt for nt in hybrid_gluing if nt["test_id"] == raw_id]
            except ValueError:
                hybrid_gluing = []
        if username:
            hybrid_gluing = [
                nt for nt in hybrid_gluing if nt.get("username", "").lower() == username
            ]
        if module_id:
            hybrid_gluing = [
                nt for nt in hybrid_gluing if nt.get("module_id") == module_id
            ]
        if sort_by == "date":
            hybrid_gluing = sort_by_datetime(hybrid_gluing, order)
        elif sort_by == "insertion":
            hybrid_gluing = sort_by_insertion_datetime(hybrid_gluing, order)
        if sort_by == "module_id":
            hybrid_gluing = sort_by_field(hybrid_gluing, "module_id", order)

        return _render_paginated(
            "viewer_template/hybrid_gluing_viewer.html",
            "hybrid_gluing",
            hybrid_gluing,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["module_id"],
            },
            page,
            per_page,
        )

    elif workflow_name == "Pull Test":
        module_id = request.args.get("module_id")
        pull_test = get_pull_test_data()
        pull_test = [p for p in pull_test if p.get("valid", True) == True]

        for entry in pull_test:
            hybrid = query_db(
                "SELECT valid FROM HybridGluingTable WHERE module_id = ?",
                (entry["module_id"],),
                one=True,
            )
            entry["hybrid_gluing_invalidated"] = (
                hybrid is not None and hybrid["valid"] == 0
            )

        if raw_id:
            try:
                raw_id = int(raw_id)
                pull_test = [p for p in pull_test if p["test_id"] == raw_id]
            except ValueError:
                pull_test = []
        if username:
            pull_test = [
                p for p in pull_test if p.get("username", "").lower() == username
            ]
        if module_id:
            pull_test = [p for p in pull_test if p.get("module_id") == module_id]
        if sort_by == "date":
            pull_test = sort_by_datetime(pull_test, order)
        elif sort_by == "insertion":
            pull_test = sort_by_insertion_datetime(pull_test, order)
        if sort_by == "module_id":
            pull_test = sort_by_field(pull_test, "module_id", order)

        return _render_paginated(
            "viewer_template/pull_test_viewer.html",
            "pull_test",
            pull_test,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["module_id"],
            },
            page,
            per_page,
        )

    elif workflow_name == "Wire Bonding":
        module_id = request.args.get("module_id")
        record_id = request.args.get("record_id")

        wire_bonding_data = get_wire_bonding_data()
        wire_bonding_data = [
            w for w in wire_bonding_data if w.get("valid", True) == True
        ]

        for entry in wire_bonding_data:
            hybrid = query_db(
                "SELECT valid FROM HybridGluingTable WHERE module_id = ?",
                (entry["module_id"],),
                one=True,
            )
            entry["hybrid_gluing_invalidated"] = (
                hybrid is not None and hybrid["valid"] == 0
            )

        if raw_id:
            try:
                raw_id = int(raw_id)
                wire_bonding_data = [
                    w for w in wire_bonding_data if w["test_id"] == raw_id
                ]
            except ValueError:
                wire_bonding_data = []

        if username:
            wire_bonding_data = [
                w
                for w in wire_bonding_data
                if w.get("username", "").lower() == username
            ]

        if module_id:
            wire_bonding_data = [
                w for w in wire_bonding_data if w["module_id"] == module_id
            ]

        if record_id:
            wire_bonding_data = [
                w for w in wire_bonding_data if str(w["test_id"]) == str(record_id)
            ]

        if sort_by == "date":
            wire_bonding_data = sort_by_datetime(wire_bonding_data, order)
        elif sort_by == "insertion":
            wire_bonding_data = sort_by_insertion_datetime(wire_bonding_data, order)
        elif sort_by == "module_id":
            wire_bonding_data = sort_by_field(wire_bonding_data, "module_id", order)

        return _render_paginated(
            "viewer_template/wire_bonding_viewer.html",
            "wire_bonding_data",
            wire_bonding_data,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
            },
            page,
            per_page,
        )

    elif workflow_name == "Module Encapsulation":
        module_id = request.args.get("module_id")
        module_encapsulation = get_module_encapsulation_data()
        module_encapsulation = [
            m for m in module_encapsulation if m.get("valid", True) == True
        ]

        for entry in module_encapsulation:
            hybrid = query_db(
                "SELECT valid FROM HybridGluingTable WHERE module_id = ?",
                (entry["module_id"],),
                one=True,
            )
            entry["hybrid_gluing_invalidated"] = (
                hybrid is not None and hybrid["valid"] == 0
            )

        if raw_id:
            try:
                raw_id = int(raw_id)
                module_encapsulation = [
                    m for m in module_encapsulation if m["test_id"] == raw_id
                ]
            except ValueError:
                module_encapsulation = []
        if username:
            module_encapsulation = [
                m
                for m in module_encapsulation
                if m.get("username", "").lower() == username
            ]
        if module_id:
            module_encapsulation = [
                m for m in module_encapsulation if m.get("module_id") == module_id
            ]

        if sort_by == "date":
            module_encapsulation = sort_by_datetime(module_encapsulation, order)
        elif sort_by == "insertion":
            module_encapsulation = sort_by_insertion_datetime(
                module_encapsulation, order
            )
        if sort_by == "module_id":
            module_encapsulation = sort_by_field(
                module_encapsulation, "module_id", order
            )

        return _render_paginated(
            "viewer_template/module_encapsulation_viewer.html",
            "module_encapsulation",
            module_encapsulation,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["module_id"],
            },
            page,
            per_page,
        )

    elif workflow_name == "Module Encapsulation Glue Height Test":
        module_id = request.args.get("module_id")
        record_id = request.args.get("id")

        glue_height_tests = get_module_encapsulation_glue_height_tests()
        glue_height_tests = [
            g for g in glue_height_tests if g.get("valid", True) == True
        ]

        if raw_id:
            try:
                raw_id = int(raw_id)
                glue_height_tests = [
                    g for g in glue_height_tests if g["test_id"] == raw_id
                ]
            except ValueError:
                glue_height_tests = []
        if username:
            glue_height_tests = [
                g
                for g in glue_height_tests
                if g.get("username", "").lower() == username
            ]
        if module_id:
            glue_height_tests = [
                g for g in glue_height_tests if g.get("module_id") == module_id
            ]
        if record_id:
            glue_height_tests = [
                g for g in glue_height_tests if str(g.get("test_id")) == str(record_id)
            ]

        if sort_by == "date":
            glue_height_tests = sort_by_datetime(glue_height_tests, order)
        elif sort_by == "insertion":
            glue_height_tests = sort_by_insertion_datetime(glue_height_tests, order)
        if sort_by == "module_id":
            glue_height_tests = sort_by_field(glue_height_tests, "module_id", order)

        for entry in glue_height_tests:
            entry["result_badge"] = entry.get("result_label", "").upper()

        return _render_paginated(
            "viewer_template/module_encapsulation_glue_height_test_viewer.html",
            "glue_height_tests",
            glue_height_tests,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["module_id"],
            },
            page,
            per_page,
        )

    elif workflow_name == "Noise Test Gipht":
        module_id = request.args.get("module_id")
        record_id = request.args.get("record_id")

        noise_test_gipht = get_noise_test()
        noise_test_gipht = [n for n in noise_test_gipht if n.get("valid", True) == True]

        for entry in noise_test_gipht:
            hybrid = query_db(
                "SELECT valid FROM HybridGluingTable WHERE module_id = ?",
                (entry["module_id"],),
                one=True,
            )
            entry["hybrid_gluing_invalidated"] = (
                hybrid is not None and hybrid["valid"] == 0
            )

        if raw_id:
            try:
                raw_id = int(raw_id)
                noise_test_gipht = [
                    n for n in noise_test_gipht if n["test_id"] == raw_id
                ]
            except ValueError:
                noise_test_gipht = []
        if username:
            noise_test_gipht = [
                n for n in noise_test_gipht if n.get("username", "").lower() == username
            ]
        if module_id:
            noise_test_gipht = [
                n for n in noise_test_gipht if n["module_id"] == module_id
            ]
        if record_id:
            noise_test_gipht = [
                n for n in noise_test_gipht if str(n["id"]) == str(record_id)
            ]
        if sort_by == "date":
            noise_test_gipht = sort_by_datetime(noise_test_gipht, order)
        elif sort_by == "insertion":
            noise_test_gipht = sort_by_insertion_datetime(noise_test_gipht, order)
        if sort_by == "module_id":
            noise_test_gipht = sort_by_field(noise_test_gipht, "module_id", order)


        return _render_paginated(
            "viewer_template/noise_test_gipht_viewer.html",
            "noise_test_gipht",
            noise_test_gipht,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["module_id"],
            },
            page,
            per_page,
        )
    elif workflow_name == "Module Additional Comment":
        module_id = request.args.get("module_id")
        records = get_module_additional_comment_data()
        records = [t for t in records if t.get("valid", True) == True]
        if raw_id:
            try:
                raw_id = int(raw_id)
                records = [t for t in records if t["id"] == raw_id]
            except ValueError:
                records = []
        if username:
            records = [t for t in records if t.get("username", "").lower() == username]
        if module_id:
            records = [t for t in records if t.get("module_id") == module_id]
        if sort_by == "date":
            records = sort_by_datetime(records, order)
        elif sort_by == "insertion":
            records = sort_by_insertion_datetime(records, order)
        return _render_paginated(
            "viewer_template/module_additional_content_viewer.html",
            "records",
            records,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
            },
            page,
            per_page,
        )
    elif workflow_name == "Module Final":
        module_id = request.args.get("module_id")
        module_final = get_module_final_data()
        module_final = [t for t in module_final if t.get("valid", True) == True]
        if raw_id:
            try:
                raw_id = int(raw_id)
                module_final = [t for t in module_final if t["module_final_id"] == raw_id]
            except ValueError:
                module_final = []
        if username:
            module_final = [t for t in module_final if t.get("module_final_username", "").lower() == username]
        if module_id:
            module_final = [t for t in module_final if t.get("module_id") == module_id]
        if sort_by == "date":
            module_final = sort_by_datetime(module_final, order)
        elif sort_by == "insertion":
            module_final = sort_by_insertion_datetime(module_final, order)
        return _render_paginated(
            "viewer_template/module_final_viewer.html",
            "records",
            module_final,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
            },
            page,
            per_page,
        )

    elif workflow_name == "Burnin Test":
        #  Burn‑in Test viewer – analogous to the Noise‑test viewer
        burnin_tests = get_burnin_test_data()
        module_id_filter = request.args.get("module_id")
        if module_id_filter:
            module_slot_fields = [
                "module1L_id", "module2L_id", "module3L_id", "module4L_id", "module5L_id",
                "module1R_id", "module2R_id", "module3R_id", "module4R_id", "module5R_id",
            ]
            burnin_tests = [
                b for b in burnin_tests
                if module_id_filter in [b.get(f) for f in module_slot_fields]
            ]
        # Optional filtering – the same pattern used by other viewers
        if raw_id:
            try:
                raw_id = int(raw_id)
                burnin_tests = [b for b in burnin_tests if b["primary_id"] == raw_id]
            except ValueError:
                burnin_tests = []
        if username:
            # The Burn‑in table stores the user in `user_id`; we join the
            # username via the DateTimeTable in the helper, but we still
            # honour the filter here for consistency.
            burnin_tests = [
                b for b in burnin_tests
                if str(b.get("user_id")) == username.lower()
            ]

        # Sorting – we support the generic “date” and “insertion” options
        if sort_by == "date":
            burnin_tests = sort_by_datetime(burnin_tests, order)
        elif sort_by == "insertion":
            burnin_tests = sort_by_insertion_datetime(burnin_tests, order)

        return _render_paginated(
            "viewer_template/burnin_test_viewer.html",
            "burnin_tests",
            burnin_tests,
            {
                "workflow_name": workflow_name,
                "sort_enabled": True,
                "custom_sort_fields": ["run", "iteration_plan"],
            },
            page,
            per_page,
        )



    return render_template(
        "viewer_template/workflow_viewer.html",
        workflow_name=workflow_name,
    )


def elog_viewer():
    """GET /elog_viewer -- render the paginated elog entries.

    Reached through the ``elog_viewer_route`` wrapper in ``app.py`` (login
    required there); this function itself carries no decorator.

    Inputs (query parameters): ``id`` (elog row id), ``user`` (username,
    matched case-insensitively), ``sort_by`` (``"date"`` or ``"insertion"``),
    ``order`` (``"asc"``/``"desc"``, default ``asc``), ``page`` (default 1),
    ``per_page`` (default 30; <=0 resets to 30).

    Pulls rows via ``utilities.viewer_tools.get_elog_data`` (read-only), adds
    a ``viewer_url`` per entry pointing at the row in its workflow viewer,
    database table or station page, paginates, then enriches only the current
    page with ``comment`` and ``files_count`` from the backing model rows.

    Response:
        200 with ``viewer_template/elog_viewer.html``; no redirects.
    """
    raw_id = request.args.get("id")
    username = request.args.get("user", "").lower()
    sort_by = request.args.get("sort_by")
    order = request.args.get("order", "asc")
    page = request.args.get("page", default=1, type=int) or 1
    per_page = request.args.get("per_page", default=30, type=int) or 30
    if per_page <= 0:
        per_page = 30

    elog_data = get_elog_data()
    from app import workflow_model_map
    from database_tables import db

    model_to_workflow_name = {v.__name__: k for k, v in workflow_model_map.items()}
    for entry in elog_data:
        for field in ["record_insertion_datetime", "working_datetime"]:
            if isinstance(entry.get(field), datetime):  # pragma: no branch -- unreachable true-arc: get_elog_data strftime/COALESCE always yields str (root AGENTS.md §12)
                entry[field] = entry[field].strftime(  # pragma: no cover -- unreachable: see guard above (root AGENTS.md §12)
                    "%Y-%m-%d %H:%M:%S"
                )

        table_name = entry.get("table_name")
        row_id = entry.get("table_rows")
        action = entry.get("action", "").lower()

        workflow_display_name = model_to_workflow_name.get(table_name)

        try:
            row_id = int(row_id)
        except (ValueError, TypeError):
            entry["viewer_url"] = "#"
            continue

        if action == "invalidated":
            entry["viewer_url"] = url_for(
                "show_database_table", table_name=table_name, invert=True, id=row_id
            )
        elif workflow_display_name:
            entry["viewer_url"] = url_for(
                "workflow_viewer_route",
                workflow_name=workflow_display_name,
                id=row_id,
            )
        elif table_name == "StationTable":
            entry["viewer_url"] = url_for(
                "stations", id=row_id
            )
        else:
            entry["viewer_url"] = "#"

    if raw_id:
        try:
            raw_id = int(raw_id)
            elog_data = [e for e in elog_data if e["id"] == raw_id]
        except ValueError:
            elog_data = []
    if username:
        elog_data = [
            e for e in elog_data if e.get("username", "").lower() == username
        ]
    if sort_by == "date":
        elog_data = sort_by_datetime(elog_data, order)
    elif sort_by == "insertion":
        elog_data = sort_by_insertion_datetime(elog_data, order)

    # Paginate first, then enrich only the current page with comment/files
    items, pagination = _paginate_list(list(elog_data), page, per_page)

    for entry in items:
        table_name = entry.get("table_name")
        row_id = entry.get("table_rows")
        entry["comment"] = ""
        entry["files_count"] = 0
        model_class = workflow_model_map.get(
            model_to_workflow_name.get(table_name)
        )
        if model_class is None or not row_id:
            continue
        try:
            row_id_int = int(row_id)
        except (ValueError, TypeError):
            continue
        try:
            row_obj = db.session.get(model_class, row_id_int)
        except Exception:  # pragma: no cover -- unreachable: session.get on a mapped model with an int pk cannot raise (root AGENTS.md §12)
            row_obj = None
        if row_obj is None:
            continue
        comment_val = getattr(row_obj, "comment", None)
        if comment_val:
            entry["comment"] = comment_val
        files_val = getattr(row_obj, "files", None)
        if files_val:
            entry["files_count"] = len(
                [f for f in files_val.split(",") if f.strip()]
            )

    base_params = request.args.to_dict(flat=True)
    base_params.pop("page", None)
    base_params["per_page"] = per_page

    def _build_url(target_page):
        return url_for(request.endpoint, **base_params, page=target_page)

    pagination.update(
        {
            "first_url": _build_url(pagination["first_page"]),
            "prev_url": _build_url(pagination["prev_page"]),
            "next_url": _build_url(pagination["next_page"]),
            "last_url": _build_url(pagination["last_page"]),
        }
    )

    return render_template(
        "viewer_template/elog_viewer.html",
        elog_entries=items,
        pagination=pagination,
        workflow_name="elog",
        sort_enabled=True,
        custom_sort_fields=["username", "record_insertion_datetime"],
    )
