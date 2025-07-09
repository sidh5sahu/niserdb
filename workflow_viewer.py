import sqlite3
from flask import render_template, request, redirect, url_for
from utilities.tools import (
    get_material_receiver_data,
    get_sensor_iv_tests,
    get_sensor_hv_isolation_tests,
    get_needle_metrology,
    get_skeleton_tests,
    get_kapton_gluing_data,
    get_sensor_hv_tail_bonding,
    get_noise_test,
    get_sensor_hv_tail_encapsulation,
    get_hybrid_gluing,
    get_sensor_gluing_data,
    get_pull_test_data,
    get_module_encapsulation_data,
    get_elog_data,
)
from operator import itemgetter
from datetime import datetime
from urllib.parse import quote
import re

MATERIAL_ID_MAPPING = {
    "VSensorTable": "sensor_id",
    "VFEHTable": "feh_id",
    "VSEHTable": "seh_id",
    "VMainBridgeTable": "main_bridge_id",
    "VStumpBridgeTable": "stump_bridge_id",
}

DB_PATH = "DATABASE/DB/nisers.db"

def sort_by_datetime(data, order="asc"):
    try:
        return sorted(
            data,
            key=lambda t: datetime.strptime(t["working_datetime"], "%Y-%m-%d %H:%M:%S"),
            reverse=(order == "desc")
        )
    except ValueError:
        try:
            return sorted(
                data,
                key=lambda t: datetime.strptime(t["working_datetime"], "%Y-%m-%d %H:%M"),
                reverse=(order == "desc")
            )
        except Exception as e:
            print("⚠️ Sorting failed:", e)
            return data

def sort_by_insertion_datetime(data, order="asc"):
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
            reverse=(order == "desc")
        )
    except Exception as e:
        print("⚠️ Final fallback: Insertion datetime sort failed:", e)
        return data

def sort_by_field(data, field, order="asc", tiebreaker="record_insertion_datetime"):
    def natural_key(s):
        try:
            s = str(s or "")
            return [int(text) if text.isdigit() else text.lower() for text in re.split(r'(\d+)', s)]
        except Exception as e:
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
            key=lambda x: (
                natural_key(x.get(field)),
                parse_datetime_safe(x)
            ),
            reverse=(order == "desc")
        )
    except Exception as e:
        print(f"⚠️ Field sort failed for '{field}':", e)
        return data

def query_db(query, args=(), one=False):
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
    workflow_name = request.args.get("workflow_name", "")
    materials = []
    inspections = []

    if workflow_name == "Material Receiver":
        category = request.args.get("category")
        sort_by = request.args.get("sort_by")
        order = request.args.get("order", "asc")
        username = request.args.get("username", "").lower()

        material_data = get_material_receiver_data()
        material_data = [t for t in material_data if t.get("valid", True) == True]

        if username:
            material_data = [t for t in material_data if t["username"].lower() == username]

        if category:
            material_data = [t for t in material_data if t["material_name"].lower() == category.lower()]

        if sort_by == "date":
            material_data = sort_by_datetime(material_data, order)
        elif sort_by == "insertion":
            material_data = sort_by_insertion_datetime(material_data, order)

        return render_template(
            "viewer_template/material_receiver_viewer.html",
            workflow_name="Material Receiver",
            material_data=material_data,
            sort_enabled=True,
            custom_sort_fields=["material_name"],
            category_selected=category,
            )

    elif workflow_name == "Visual Inspection":
        inspections = []
        materials = set()  # Collect unique material names
        selected_material_id = request.args.get("id", None)

        for table, id_column in MATERIAL_ID_MAPPING.items():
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

        return render_template(
            "viewer_template/visual_inspection_viewer.html",
            workflow_name=workflow_name,
            inspections=inspections,
            materials=sorted(materials),
            selected_material_id=selected_material_id,
        )

    elif workflow_name == "Kapton Gluing":
        sensor_id = request.args.get("sensor_id")
        sort_by = request.args.get("sort_by")
        order = request.args.get("order", "asc")
        kapton_gluing = get_kapton_gluing_data()
        kapton_gluing = [t for t in kapton_gluing if t.get("valid", True) == True]
        if sensor_id:
            kapton_gluing = [t for t in kapton_gluing if t["sensor_name"] == sensor_id]
        if sort_by == "date":
            kapton_gluing = sort_by_datetime(kapton_gluing, order)
        elif sort_by == "insertion":
            kapton_gluing = sort_by_insertion_datetime(kapton_gluing, order)
        if sort_by == "sensor_name":
            kapton_gluing = sort_by_field(kapton_gluing, "sensor_name", order)

        return render_template(
            "viewer_template/kapton_gluing_viewer.html",
            workflow_name=workflow_name,
            kapton_gluing=kapton_gluing,
            sort_enabled=True,
            custom_sort_fields=["sensor_name"]
        )

    elif workflow_name == "Sensor HV Tail Bonding":
        sensor_id = request.args.get("sensor_id")
        sort_by = request.args.get("sort_by")
        order = request.args.get("order", "asc")
        sensor_hv_tail_bonding = get_sensor_hv_tail_bonding()
        sensor_hv_tail_bonding = [
            t for t in sensor_hv_tail_bonding if t.get("valid", True) == True
        ]
        if sensor_id:
            sensor_hv_tail_bonding = [
                t for t in sensor_hv_tail_bonding if t["sensor_id"] == sensor_id
            ]
        if sort_by == "date":
            sensor_hv_tail_bonding = sort_by_datetime(sensor_hv_tail_bonding, order)
        elif sort_by == "insertion":
            sensor_hv_tail_bonding = sort_by_insertion_datetime(sensor_hv_tail_bonding, order)
        if sort_by == "sensor_id":
            sensor_hv_tail_bonding = sort_by_field(sensor_hv_tail_bonding, "sensor_id", order)

        return render_template(
            "viewer_template/sensor_hv_tail_bonding_viewer.html",
            workflow_name=workflow_name,
            sensor_hv_tail_bonding=sensor_hv_tail_bonding,
            sort_enabled=True,
            custom_sort_fields=["sensor_id"]
        )

    elif workflow_name == "Sensor HV Tail Pull Test":
        return redirect("/show_database_table?table_name=SensorHVTailPullTestTable&invert=true") # redirect to /show_database_table
        sensor_hv_tail_pull_test = query_db(
            """
            SELECT k.*,
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime
            FROM KaptonGluingTable k
            LEFT JOIN DateTimeTable d ON k.date_time_id = d.id;
        """
        )
        return render_template(
            "viewer_template/sensor_hv_tail_pull_test_viewer.html",
            workflow_name=workflow_name,
            sensor_hv_tail_pull_test=sensor_hv_tail_pull_test,
        )

    elif workflow_name == "Sensor HV Tail Encapsulation":
        sensor_id = request.args.get("sensor_id")
        sort_by = request.args.get("sort_by")
        order = request.args.get("order", "asc")
        sensor_hv_tail_encapsulation = get_sensor_hv_tail_encapsulation()
        sensor_hv_tail_encapsulation = [
            t for t in sensor_hv_tail_encapsulation if t.get("valid", True) == True
        ]
        if sensor_id:
            sensor_hv_tail_encapsulation = [
                t for t in sensor_hv_tail_encapsulation if t["sensor_name"] == sensor_id
            ]
        if sort_by == "date":
            sensor_hv_tail_encapsulation = sort_by_datetime(sensor_hv_tail_encapsulation, order)
        elif sort_by == "insertion":
            sensor_hv_tail_encapsulation = sort_by_insertion_datetime(sensor_hv_tail_encapsulation, order)
        if sort_by == "sensor_name":
            sensor_hv_tail_encapsulation = sort_by_field(sensor_hv_tail_encapsulation, "sensor_name", order)

        return render_template(
            "viewer_template/sensor_hv_tail_encapsulation_viewer.html",
            workflow_name=workflow_name,
            sensor_hv_tail_encapsulation=sensor_hv_tail_encapsulation,
            sort_enabled=True,
            custom_sort_fields=["sensor_name"]
        )

    elif workflow_name == "Sensor-Kapton HV Isolation Test":
        hv_tests = []
        sensor_id = request.args.get("sensor_id")
        sort_by = request.args.get("sort_by")
        order = request.args.get("order", "asc")
        hv_tests = get_sensor_hv_isolation_tests()
        hv_tests = [t for t in hv_tests if t.get("valid", True) == True]
        if sensor_id:
            hv_tests = [t for t in hv_tests if t["sensor_name"] == sensor_id]
        print(hv_tests)
        if sort_by == "date":
            hv_tests = sort_by_datetime(hv_tests, order)
        elif sort_by == "insertion":
            hv_tests = sort_by_insertion_datetime(hv_tests, order)
        if sort_by == "sensor_name":
            hv_tests = sort_by_field(hv_tests, "sensor_name", order)

        return render_template(
            "viewer_template/sensor_kapton_hv_isolation_test_viewer.html",
            workflow_name=workflow_name,
            hv_tests=hv_tests,
            sort_enabled=True,
            custom_sort_fields=["sensor_name"],
        )

    elif workflow_name == "Sensor IV Test":
        sensor_id = request.args.get("sensor_id")
        sort_by = request.args.get("sort_by")
        order = request.args.get("order", "asc")
        iv_tests = get_sensor_iv_tests()
        iv_tests = [t for t in iv_tests if t.get("valid", True) == True]

        if sensor_id:
            iv_tests = [t for t in iv_tests if t["sensor_name"] == sensor_id]

        if sort_by == "date":
            iv_tests = sort_by_datetime(iv_tests, order)
        elif sort_by == "insertion":
            iv_tests = sort_by_insertion_datetime(iv_tests, order)
        if sort_by == "sensor_name":
            iv_tests = sort_by_field(iv_tests, "sensor_name", order)

        conn = sqlite3.connect("DATABASE/DB/nisers.db")
        cursor = conn.cursor()
        for iv in iv_tests:
            sensor = iv.get("sensor_name")
            cursor.execute(
                """
                SELECT module_id FROM SensorGluingTable
                WHERE top_sensor_id = ? OR bottom_sensor_id = ?
                """,
                (sensor, sensor),
            )
            result = cursor.fetchone()
            iv["module_id"] = result[0] if result else None
            print(
                f"[DEBUG] Sensor: {sensor} → Module: {iv['module_id'] or 'None (not linked)'}"
            )

        cursor.close()
        conn.close()

        return render_template(
            "viewer_template/sensor_iv_test_viewer.html",
            workflow_name=workflow_name,
            iv_tests=iv_tests,
            sort_enabled=True,
            custom_sort_fields=["sensor_name"],
        )

    elif workflow_name == "Sensor Gluing":
        sensor_id = request.args.get("sensor_id")
        sort_by = request.args.get("sort_by")
        order = request.args.get("order", "asc")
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

        return render_template(
            "viewer_template/sensor_gluing_viewer.html",
            workflow_name=workflow_name,
            sensor_gluing=sensor_gluing,
            sort_enabled=True,
            custom_sort_fields=["module_id"],
        )

    elif workflow_name == "Needle Metrology":
        module_id = request.args.get("module_id")
        sort_by = request.args.get("sort_by")
        order = request.args.get("order", "asc")
        needle_metrology = get_needle_metrology()
        needle_metrology = [t for t in needle_metrology if t.get("valid", True) == True]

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

        return render_template(
            "viewer_template/needle_metrology_viewer.html",
            workflow_name=workflow_name,
            needle_metrology=needle_metrology,
            sort_enabled=True,
            custom_sort_fields=["module_id"],
        )

    elif workflow_name == "Skeleton Preparation":
        module_id = request.args.get("module_id")
        sort_by = request.args.get("sort_by")
        order = request.args.get("order", "asc")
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
            if "skeleton_working_datetime" in p:
                p["working_datetime"] = p["skeleton_working_datetime"]

            if "skeleton_record_insertion_datetime" in p:
                p["record_insertion_datetime"] = p["skeleton_record_insertion_datetime"]

            print("DBG field:", p.get("skeleton_id"), "→", type(p.get("skeleton_id")))
            print("DBG skeleton_skeleton_id:", p.get("skeleton_skeleton_id"))

        if module_id:
            skeleton_preparation = [
                p for p in skeleton_preparation if p["module_id"] == module_id
            ]

        if sort_by == "date":
            skeleton_preparation = sort_by_datetime(skeleton_preparation, order)
        elif sort_by == "insertion":
            skeleton_preparation = sort_by_insertion_datetime(skeleton_preparation, order)
        if sort_by == "skeleton_id":
            skeleton_preparation = sort_by_field(skeleton_preparation, "skeleton_skeleton_id", order)

        return render_template(
            "viewer_template/skeleton_preparation_viewer.html",
            workflow_name=workflow_name,
            skeleton_preparation=skeleton_preparation,
            sort_enabled=True,
            custom_sort_fields=["skeleton_id"],
        )

    elif workflow_name == "Skeleton Test":
        module_id = request.args.get("module_id")
        sort_by = request.args.get("sort_by")
        order = request.args.get("order", "asc")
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
            if "test_working_datetime" in entry:
                entry["working_datetime"] = entry["test_working_datetime"]

            if "test_record_insertion_datetime" in entry:
                entry["record_insertion_datetime"] = entry["test_record_insertion_datetime"]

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

        return render_template(
            "viewer_template/skeleton_test_viewer.html",
            workflow_name=workflow_name,
            skeleton_tests=skeleton_test,
            sort_enabled=True,
            custom_sort_fields=["skeleton_id"],
        )

    elif workflow_name == "Hybrid Gluing":
        module_id = request.args.get("module_id")
        sort_by = request.args.get("sort_by")
        order = request.args.get("order", "asc")
        hybrid_gluing = get_hybrid_gluing()
        hybrid_gluing = [t for t in hybrid_gluing if t.get("valid", True) == True]
        for entry in hybrid_gluing:
            noise = query_db(
                "SELECT valid FROM NoiseTestGIPHTTable WHERE hybrid_gluing_id = ? AND valid = 1 LIMIT 1",
                (entry["test_id"],),
                one=True,
            )
            entry["noise_test_invalidated"] = noise is None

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

        return render_template(
            "viewer_template/hybrid_gluing_viewer.html",
            workflow_name=workflow_name,
            hybrid_gluing=hybrid_gluing,
            sort_enabled=True,
            custom_sort_fields=["module_id"],
        )

    elif workflow_name == "Pull Test":
        module_id = request.args.get("module_id")
        sort_by = request.args.get("sort_by")
        order = request.args.get("order", "asc")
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

        if module_id:
            pull_test = [p for p in pull_test if p.get("module_id") == module_id]

        if sort_by == "date":
            pull_test = sort_by_datetime(pull_test, order)
        elif sort_by == "insertion":
            pull_test = sort_by_insertion_datetime(pull_test, order)
        if sort_by == "module_id":
            pull_test = sort_by_field(pull_test, "module_id", order)

        return render_template(
            "viewer_template/pull_test_viewer.html",
            workflow_name=workflow_name,
            pull_test=pull_test,
            sort_enabled=True,
            custom_sort_fields=["module_id"],
        )

    elif workflow_name == "Module Encapsulation":
        module_id = request.args.get("module_id")
        sort_by = request.args.get("sort_by")
        order = request.args.get("order", "asc")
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

        if module_id:
            module_encapsulation = [
                m for m in module_encapsulation if m.get("module_id") == module_id
            ]

        if sort_by == "date":
            module_encapsulation = sort_by_datetime(module_encapsulation, order)
        elif sort_by == "insertion":
            module_encapsulation = sort_by_insertion_datetime(module_encapsulation, order)
        if sort_by == "module_id":
            module_encapsulation = sort_by_field(module_encapsulation, "module_id", order)

        return render_template(
            "viewer_template/module_encapsulation_viewer.html",
            workflow_name=workflow_name,
            module_encapsulation=module_encapsulation,
            sort_enabled=True,
            custom_sort_fields=["module_id"],
        )

    elif workflow_name == "Module Encapsulation Glue Height Test":
        return redirect("/show_database_table?table_name=ModuleEncapsulationGlueHeightTestTable&invert=true")

    elif workflow_name == "Wire Bonding":
        return redirect("/show_database_table?table_name=WireBondingTable&invert=true")
        wire_bonding = query_db(
            """
            SELECT w.*,
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime
            FROM WireBondingTable w
            LEFT JOIN DateTimeTable d ON w.date_time_id = d.id;
        """
        )
        return render_template(
            "viewer_template/wire_bonding_viewer.html",
            workflow_name=workflow_name,
            wire_bonding=wire_bonding,
        )

    elif workflow_name == "Noise Test GIPHT":
        module_id = request.args.get("module_id")
        record_id = request.args.get("record_id")
        sort_by = request.args.get("sort_by")
        order = request.args.get("order", "asc")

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
        return render_template(
            "viewer_template/noise_test_gipht_viewer.html",
            workflow_name=workflow_name,
            noise_test_gipht=noise_test_gipht,
            sort_enabled=True,
            custom_sort_fields=["module_id"],
        )

    elif workflow_name == "Module Final":
        return redirect("/show_database_table?table_name=ModuleFinalTable&invert=true")

    elif workflow_name == "Burnin Test":
        return redirect("/show_database_table?table_name=BurninTestTable&invert=true")
        burnin_test = query_db(
            """
            SELECT b.*,
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime
            FROM BurninTestTable b
            LEFT JOIN DateTimeTable d ON b.date_time_id = d.id;
        """
        )
        return render_template(
            "viewer_template/burnin_test_viewer.html",
            workflow_name=workflow_name,
            burnin_test=burnin_test,
        )

    elif workflow_name == "elog":
        sort_by = request.args.get("sort_by", "date")
        order = request.args.get("order", "asc")
        username = request.args.get("username", "").lower()
        elog_data = get_elog_data()

        from app import elog_table_viewer_map, TABLES
        from database_table_workflow_form import db, MaterialReceivingCommonTable, KaptonGluingTable, SensorTable, ModuleCarrierTable

        for entry in elog_data:
            for field in ["record_insertion_datetime", "working_datetime"]:
                if isinstance(entry.get(field), datetime):
                    entry[field] = entry[field].strftime("%Y-%m-%d %H:%M:%S")

            table_name = entry.get("table_name")
            row_id = entry.get("table_rows")

            workflow_info = elog_table_viewer_map.get(table_name)
            model = TABLES.get(table_name)

            actual_id = None
            if workflow_info and model:
                actual_workflow_name, id_field = workflow_info
                try:
                    row_id = int(row_id)
                    row = db.session.get(model, row_id)

                    if row:
                        if id_field == "sensor_id" and hasattr(row, "sensor_id"):
                            sensor_obj = db.session.get(SensorTable, row.sensor_id)
                            if sensor_obj and sensor_obj.sensor_id:
                                actual_id = sensor_obj.sensor_id  # string sensor name
                        elif id_field == "module_id" and hasattr(row, "module_id"):
                            module_obj = db.session.get(ModuleCarrierTable, row.module_id)
                            if module_obj and module_obj.module_id:
                                 actual_id = module_obj.module_id  # string module ID
                        else:
                            actual_id = getattr(row, id_field, None)

                        # Try fallback through material_receiver_common_id
                        if actual_id is None and hasattr(row, "material_receiver_common_id"):
                            common_row = db.session.get(MaterialReceivingCommonTable, row.material_receiver_common_id)
                            if common_row:
                                actual_id = getattr(common_row, id_field, None)

                    if actual_id:
                        entry["viewer_url"] = url_for(
                            "workflow_viewer_route",
                            workflow_name=actual_workflow_name,
                            **{id_field: actual_id}
                        )
                    else:
                        entry["viewer_url"] = "#"
                except Exception as e:
                    print(f"[ERROR] Failed to fetch {table_name} ID {row_id}: {e}")
                    entry["viewer_url"] = "#"
            else:
                entry["viewer_url"] = "#"

        # Filter by username
        if username:
            elog_data = [t for t in elog_data if t["username"].lower() == username]

        # Sort
        if sort_by == "date":
            elog_data = sort_by_datetime(elog_data, order)
        elif sort_by == "insertion":
            elog_data = sort_by_insertion_datetime(elog_data, order)

        return render_template(
            "viewer_template/elog_viewer.html",
            workflow_name=workflow_name,
            elog_entries=elog_data,
            sort_enabled=True,
            custom_sort_fields=["username", "record_insertion_datetime"],
        )

    return render_template(
        "viewer_template/workflow_viewer.html", workflow_name=workflow_name,
    )

