import sqlite3
from flask import render_template, request
from utilities.tools import get_material_images

MATERIAL_ID_MAPPING = {
        "VSensorTable": "sensor_id",
        "VFEHTable": "feh_id",
        "VSEHTable": "seh_id",
        "VMainBridgeTable": "main_bridge_id",
        "VStumpBridgeTable": "stump_bridge_id"
    }


def query_db(query, args=(), one=False):
    conn = sqlite3.connect('DATABASE/DB/nisers.db')  
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    try:
        cur.execute(query, args)
        rv = cur.fetchall()
        return (rv[0] if rv else None) if one else rv
    except sqlite3.Error as e:
        print(f"SQL Error: {e}")  #in case of some error check this message
        return []
    finally:
        cur.close()
        conn.close()

def workflow_viewer():
    workflow_name = request.args.get("workflow_name", "")
    
    materials = []
    inspections = []
    kapton_gluing = []

    if workflow_name == "Material Receiver":
        materials = query_db("""
            SELECT m.*, 
                   COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                   COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime,  
                   m.temp_humi_dew_id, m.station_id
            FROM MaterialReceivingCommonTable m
            LEFT JOIN DateTimeTable d ON m.datetime_id = d.id;
        """)

        categorized_materials = {
            "Sensor": [],
            "FEH": [],
            "SEH": [],
            "Main Bridge": [],
            "Stump Bridge": [],
            "Glue": [],
            "Kapton Tapes": [],
            "Optical Fibre": [],
            "Wire Bonder": [],
            "Add Jig Id": [],
            "Others": [],
            "VTRx": [],
            "Ground Balancer": []
        }

        # Process and categorize materials with images
       
        for material in materials:
            material_id = material["id"]
            material_name = material["material_name"]

            images = get_material_images(material_id)
            material_dict = dict(material)
            material_dict["images"] = images

            # Categorization
            material_name_lower = material_name.lower()
            if "sensor" in material_name_lower:
                categorized_materials["Sensor"].append(material_dict)
            elif "feh" in material_name_lower:
                categorized_materials["FEH"].append(material_dict)
            elif "seh" in material_name_lower:
                categorized_materials["SEH"].append(material_dict)
            elif "bridge" in material_name_lower:
                categorized_materials["Main Bridge"].append(material_dict)
            elif "glue" in material_name_lower:
                categorized_materials["Glue"].append(material_dict)
            elif "kapton" in material_name_lower:
                categorized_materials["Kapton Tapes"].append(material_dict)
            elif "optical" in material_name_lower:
                categorized_materials["Optical Fibre"].append(material_dict)
            elif "wire bonder" in material_name_lower:
                categorized_materials["Wire Bonder"].append(material_dict)
            elif "jig" in material_name_lower:
                categorized_materials["Add Jig Id"].append(material_dict)
            elif "vtrx" in material_name_lower:
                categorized_materials["VTRx"].append(material_dict)
            elif "ground balancer" in material_name_lower:
                categorized_materials["Ground Balancer"].append(material_dict)
            else:
                categorized_materials["Others"].append(material_dict)

        return render_template('viewer_template/material_receiver_viewer.html', 
                               workflow_name=workflow_name, 
                               categorized_materials=categorized_materials)
    # Define mapping of table names to their respective ID column names
    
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
                        v.station_id, v.temp_humi_dewid, 
                        COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                        COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime,
                        '{table}' AS material_type
                    FROM {table} v
                    LEFT JOIN DateTimeTable d ON v.datetime_id = d.id
                    WHERE v.{id_column} = ?;  -- Filter by selected material ID
                """
                print(f"Executing query: {query} with parameter: {selected_material_id}")
                inspections.extend(query_db(query, (selected_material_id,)))  
            else:
                query = f"""
                    SELECT v.id, v.files, v.comment, v.user_id, v.{id_column} AS material_id, 
                        v.station_id, v.temp_humi_dewid, 
                        COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                        COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime,
                        '{table}' AS material_type
                    FROM {table} v
                    LEFT JOIN DateTimeTable d ON v.datetime_id = d.id;
                """
                print(f"Executing query: {query}")
                inspections.extend(query_db(query))

        print(f"Inspections: {inspections}")
        print(f"Materials: {sorted(materials)}")
        print(f"Selected Material ID: {selected_material_id}")

        return render_template('viewer_template/visual_inspection_viewer.html', 
                            workflow_name=workflow_name, 
                            inspections=inspections,
                            materials=sorted(materials),
                            selected_material_id=selected_material_id)

    elif workflow_name == "Kapton Gluing":
        kapton_gluing = query_db("""
            SELECT k.*, 
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime  
            FROM KaptonGluingTable k
            LEFT JOIN DateTimeTable d ON k.datetime_id = d.id;
        """)
        return render_template('viewer_template/kapton_gluing_viewer.html', workflow_name=workflow_name, kapton_gluing=kapton_gluing)
    
    elif workflow_name == "Sensor HV Tail Bonding":
        sensor_hv_tail_bonding = query_db("""
            SELECT k.*, 
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime  
            FROM KaptonGluingTable k
            LEFT JOIN DateTimeTable d ON k.datetime_id = d.id;
        """)
        return render_template('viewer_template/sensor_hv_tail_bonding_viewer.html', workflow_name=workflow_name, sensor_hv_tail_bonding=sensor_hv_tail_bonding)
    
    elif workflow_name == "Sensor HV Tail Pull Test":
        sensor_hv_tail_pull_test = query_db("""
            SELECT k.*, 
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime  
            FROM KaptonGluingTable k
            LEFT JOIN DateTimeTable d ON k.datetime_id = d.id;
        """)
        return render_template('viewer_template/sensor_hv_tail_pull_test_viewer.html', workflow_name=workflow_name, sensor_hv_tail_pull_test=sensor_hv_tail_pull_test)
    
    elif workflow_name == "Sensor HV Tail Encapsulation":
        sensor_hv_tail_encapsulation = query_db("""
            SELECT k.*, 
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime  
            FROM KaptonGluingTable k
            LEFT JOIN DateTimeTable d ON k.datetime_id = d.id;
        """)
        return render_template('viewer_template/sensor_hv_tail_encapsulation_viewer.html', workflow_name=workflow_name, sensor_hv_tail_encapsulation=sensor_hv_tail_encapsulation)
    
    elif workflow_name == "Sensor-Kapton HV Isolation Test":
        hv_form = query_db("""
            SELECT h.*, 
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime  
            FROM HvFormTable h
            LEFT JOIN DateTimeTable d ON h.datetime_id = d.id;
        """)
        return render_template('viewer_template/sensor_kapton_hv_isolation_test_viewer.html', workflow_name=workflow_name, hv_form=hv_form)
    
    elif workflow_name == "Sensor IV Test":
        iv_form = query_db("""
            SELECT i.*, 
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime  
            FROM IvFormTable i
            LEFT JOIN DateTimeTable d ON i.datetime_id = d.id;
        """)
        return render_template('viewer_template/sensor_iv_test_viewer.html', workflow_name=workflow_name, iv_form=iv_form)
    
    elif workflow_name == "Sensor Gluing":
        sensor_gluing = query_db("""
            SELECT s.*, 
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime  
            FROM SensorGluingTable s
            LEFT JOIN DateTimeTable d ON s.datetime_id = d.id;
        """)
        return render_template('viewer_template/sensor_gluing_viewer.html', workflow_name=workflow_name, sensor_gluing=sensor_gluing)
    
    elif workflow_name == "Needle Metrology":
        needle_metrology = query_db("""
            SELECT n.*, 
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime  
            FROM NeedleMetrologyTable n
            LEFT JOIN DateTimeTable d ON n.datetime_id = d.id;
        """)
        return render_template('viewer_template/needle_metrology_viewer.html', workflow_name=workflow_name, needle_metrology=needle_metrology)
    
    elif workflow_name == "Skeleton Test":
        skeleton_test = query_db("""
            SELECT s.*, 
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime  
            FROM SkeletonTestTable s
            LEFT JOIN DateTimeTable d ON s.datetime_id = d.id;
        """)
        return render_template('viewer_template/skeleton_test_viewer.html', workflow_name=workflow_name, skeleton_test=skeleton_test)
    
    elif workflow_name == "Hybrid Gluing":
        hybrid_gluing = query_db("""
            SELECT h.*, 
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime  
            FROM HybridGluingTable h
            LEFT JOIN DateTimeTable d ON h.datetime_id = d.id;
        """)
        return render_template('viewer_template/hybrid_gluing_viewer.html', workflow_name=workflow_name, hybrid_gluing=hybrid_gluing)
    
    elif workflow_name == "Pull Test":
        pull_test = query_db("""
            SELECT k.*, 
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime  
            FROM KaptonGluingTable k
            LEFT JOIN DateTimeTable d ON k.datetime_id = d.id;
        """)
        return render_template('viewer_template/pull_test_viewer.html', workflow_name=workflow_name, pull_test=pull_test)
    
    elif workflow_name == "Module Encapsulation":
        module_encapsulation = query_db("""
            SELECT m.*, 
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime  
            FROM ModuleEncapsulationTable m
            LEFT JOIN DateTimeTable d ON m.datetime_id = d.id;
        """)
        return render_template('viewer_template/module_encapsulation_viewer.html', workflow_name=workflow_name, module_encapsulation=module_encapsulation)

    
    elif workflow_name == "Wire Bonding":
        wire_bonding = query_db("""
            SELECT w.*, 
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime  
            FROM WireBondingTable w
            LEFT JOIN DateTimeTable d ON w.datetime_id = d.id;
        """)
        return render_template('viewer_template/wire_bonding_viewer.html', workflow_name=workflow_name, wire_bonding=wire_bonding)
    
    elif workflow_name == "Noise Test GIPHT":
        noise_test_gipht = query_db("""
            SELECT n.*, 
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime  
            FROM NoiseTestGIPHTTable n
            LEFT JOIN DateTimeTable d ON n.datetime_id = d.id;
        """)
        return render_template('viewer_template/noise_test_gipht_viewer.html', workflow_name=workflow_name, noise_test_gipht=noise_test_gipht)
    
    elif workflow_name == "Burnin Test":
        burnin_test = query_db("""
            SELECT b.*, 
                COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime  
            FROM BurninTestTable b
            LEFT JOIN DateTimeTable d ON b.datetime_id = d.id;
        """)
        return render_template('viewer_template/burnin_test_viewer.html', workflow_name=workflow_name, burnin_test=burnin_test)
    return render_template('viewer_template/workflow_viewer.html', workflow_name=workflow_name)
