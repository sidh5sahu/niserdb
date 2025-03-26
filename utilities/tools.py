import os
import sqlite3
import logging
from flask import url_for, send_from_directory, jsonify

# Configure Logger
LOG_FILE = "app.log"
logging.basicConfig(
    level=logging.DEBUG,  # Change to INFO for less verbosity
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),  # Save logs to file
        logging.StreamHandler(),  # Display logs in console
    ],
)
logger = logging.getLogger(__name__)

MATERIAL_UPLOAD_FOLDER = "DATABASE/UPLOADS/material_receiver_resources/"
IV_UPLOAD_FOLDER = "DATABASE/UPLOADS/iv_form_resources/"
HV_UPLOAD_FOLDER = "DATABASE/UPLOADS/hv_form_resources/"
NEEDLE_METROLOGY_UPLOAD_FOLDER = "DATABASE/UPLOADS/needle_metrology_resources/"
SKELETON_TEST_UPLOAD_FOLDER = "DATABASE/UPLOADS/skeleton_test_resources/"
HYBRID_GLUING_UPLOAD_FOLDER = "DATABASE/UPLOADS/hybrid_gluing_resources/"
MODULE_ENCAPSULATION_UPLOAD_FOLDER = "DATABASE/UPLOADS/module_encapsulation_resources/"
SENSOR_GLUING_UPLOAD_FOLDER = "DATABASE/UPLOADS/sensor_gluing_resources/"
KAPTON_GLUING_UPLOAD_FOLDER = "DATABASE/UPLOADS/kapton_gluing_resources/"
SENSOR_HV_TAIL_BONDING_UPLOAD_FOLDER = (
    "DATABASE/UPLOADS/sensor_hv_tail_bonding_resources/"
)
SENSOR_HV_TAIL_ENCAPSULATION_UPLOAD_FOLDER = (
    "DATABASE/UPLOADS/sensor_hv_tail_encapsulation_resources/"
)
NOISE_TEST_UPLOAD_FOLDER = "DATABASE/UPLOADS/noise_test_resources/"
PULL_TEST_UPLOAD_FOLDER = "DATABASE/UPLOADS/pull_test_resources/"

DB_PATH = "DATABASE/DB/nisers.db"


def get_material_images(material_id):
    """
    Get image filenames for a given material_id from the database
    and check if they exist in the folder.
    """
    logger.info(f"Fetching material images for material_id: {material_id}")
    image_list = []
    valid_extensions = ["jpg", "png", "jpeg", "gif"]

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT files FROM MaterialReceivingCommonTable WHERE id = ?",
            (material_id,),
        )
        result = cursor.fetchone()

        if result and result[0]:
            filenames = result[0].split(",")
        else:
            filenames = []
    except sqlite3.Error as e:
        print(f"Database Error: {e}")
        filenames = []
    finally:
        cursor.close()
        conn.close()

    for filename in filenames:
        filepath = os.path.join(MATERIAL_UPLOAD_FOLDER, filename.strip())
        if os.path.exists(filepath) and filename.split(".")[-1] in valid_extensions:
            image_list.append(f"/get_image/{filename.strip()}")  # URL to serve file

    return (
        image_list
        if image_list
        else [
            url_for(
                "static", filename="uploads/material_receiver_resources/placeholder.jpg"
            )
        ]
    )


def get_sensor_iv_tests():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    iv_tests = []

    try:
        cursor.execute(
            """
            SELECT i.id, i.iv_csv, i.files, i.comment, i.datetime_id, i.user_id, i.sensor_id, i.station_id, i.temp_humi_dewid,
                   COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                   COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,
                   COALESCE(s.sensor_id, 'Unknown Sensor') AS sensor_name,
                   COALESCE(u.username, 'Unknown User') AS username,
                   COALESCE(st.station_name, 'Unknown Station') AS station_name,
                   COALESCE(th.temperature, 'N/A') AS temperature,
                   COALESCE(th.humidity, 'N/A') AS humidity,
                   COALESCE(th.dew_point, 'N/A') AS dew_point
            FROM IVTable i
            LEFT JOIN DateTimeTable d ON i.datetime_id = d.id
            LEFT JOIN SensorTable s ON i.sensor_id = s.id
            LEFT JOIN UserTable u ON i.user_id = u.id
            LEFT JOIN StationTable st ON i.station_id = st.id
            LEFT JOIN TempHumiDewTable th ON i.temp_humi_dewid = th.id
            ORDER BY d.working_datetime DESC
            """
        )

        results = cursor.fetchall()

        for row in results:
            (
                test_id,
                iv_csv,
                files,
                comment,
                datetime_id,
                user_id,
                sensor_id,
                station_id,
                temp_humi_dewid,
                working_datetime,
                record_insertion_datetime,
                sensor_name,
                username,
                station_name,
                temperature,
                humidity,
                dew_point,
            ) = row

            iv_csv_path = f"/download_sensor_iv_file/{iv_csv}" if iv_csv else None
            image_path = f"/download_sensor_iv_file/{files}" if files else None

            iv_tests.append(
                {
                    "id": test_id,
                    "iv_csv": iv_csv_path,
                    "files": image_path,
                    "comment": comment,
                    "datetime_id": datetime_id,
                    "working_datetime": working_datetime,
                    "record_insertion_datetime": record_insertion_datetime,
                    "user_id": user_id,
                    "username": username,
                    "sensor_id": sensor_id,
                    "sensor_name": sensor_name,
                    "station_id": station_id,
                    "station_name": station_name,
                    "temperature": temperature,
                    "humidity": humidity,
                    "dew_point": dew_point,
                }
            )
    except sqlite3.Error as e:
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    return iv_tests


def download_sensor_iv_file(filename):
    """
    Route to download files from the IV test upload folder.
    """
    file_path = os.path.join(IV_UPLOAD_FOLDER, filename)
    if os.path.exists(file_path):
        return send_from_directory(IV_UPLOAD_FOLDER, filename, as_attachment=True)
    else:
        return "File Not Found", 404


def get_sensor_hv_isolation_tests():
    import sqlite3

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    hv_tests = []

    try:
        cursor.execute(
            """
            SELECT i.id, i.hv_csv, i.files, i.comment, i.datetime_id, i.user_id, i.sensor_id, i.station_id, i.temp_humi_dewid,
                   COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                   COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,
                   COALESCE(s.sensor_id, 'Unknown Sensor') AS sensor_name,
                   COALESCE(u.username, 'Unknown User') AS username,
                   COALESCE(st.station_name, 'Unknown Station') AS station_name,
                   COALESCE(th.temperature, 'N/A') AS temperature,
                   COALESCE(th.humidity, 'N/A') AS humidity,
                   COALESCE(th.dew_point, 'N/A') AS dew_point
            FROM HVTable i
            LEFT JOIN DateTimeTable d ON i.datetime_id = d.id
            LEFT JOIN SensorTable s ON i.sensor_id = s.id
            LEFT JOIN UserTable u ON i.user_id = u.id
            LEFT JOIN StationTable st ON i.station_id = st.id
            LEFT JOIN TempHumiDewTable th ON i.temp_humi_dewid = th.id
            ORDER BY d.working_datetime DESC
        """
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        print("Columns Retrieved:", columns)
        print("Total Records Retrieved:", len(results))

        for row in results:
            data = dict(zip(columns, row))

            # Generate file paths for CSV and image files
            hv_csv_path = (
                f"/download_sensor_hv_isolation_file/{data['hv_csv']}"
                if data["hv_csv"]
                else None
            )
            image_path = (
                f"/download_sensor_hv_isolation_file/{data['files']}"
                if data["files"]
                else None
            )

            data["hv_csv"] = hv_csv_path
            data["files"] = image_path

            hv_tests.append(data)

    except sqlite3.Error as e:
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    return hv_tests


def download_sensor_hv_isolation_file(filename):
    """
    Route to download files from the IV test upload folder.
    """
    file_path = os.path.join(HV_UPLOAD_FOLDER, filename)
    if os.path.exists(file_path):
        return send_from_directory(HV_UPLOAD_FOLDER, filename, as_attachment=True)
    else:
        return "File Not Found", 404


def get_needle_metrology():

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    needle_metrology_tests = []

    try:
        cursor.execute(
            """
            SELECT n.id, n.user_id, n.delta_x, n.delta_y, n.rotation, n.top_csv_file, n.bottom_csv_file, n.files, n.comment,
                   n.datetime_id, n.temp_humi_dew_id, n.sensor_gluing_id, n.jig_id, n.station_id,
                   th.temperature, th.dew_point, th.humidity, sg.bare_module_id,
                   COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                   COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,
                   COALESCE(j.name, 'Unknown Jig') AS jig_name,
                   COALESCE(st.station_name, 'Unknown Station') AS station_name,
                   COALESCE(u.username, 'Unknown User') AS username
            FROM NeedleMetrologyTable n
            LEFT JOIN DateTimeTable d ON n.datetime_id = d.id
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
        print("Columns Retrieved:", columns)
        print("Total Records Retrieved:", len(results))
        for row in results:
            data = dict(zip(columns, row))
            print("\nRetrieved Data Keys:", list(data.keys()))

            for file_key in ["top_csv_file", "bottom_csv_file"]:
                if data[file_key]:
                    data[file_key] = f"/download_needle_metrology_file/{data[file_key]}"
                print(f"Processed {file_key}:", data[file_key])

            # Handle multiple test files (images)
            if data["files"]:
                file_entries = [
                    f.strip() for f in data["files"].split(",") if f.strip()
                ]

                data["images"] = [
                    f"/download_needle_metrology_file/{f}"
                    for f in file_entries
                    if f.endswith((".png", ".jpg", ".jpeg"))
                ]
                data["text_files"] = [
                    f"/download_needle_metrology_file/{f}"
                    for f in file_entries
                    if f.endswith(".txt")
                ]
            else:
                data["images"] = []
                data["text_files"] = []

            needle_metrology_tests.append(data)

    except sqlite3.Error as e:
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    return needle_metrology_tests


def download_needle_metrology_file(filename):
    """
    Route to download files from the Needle Metrology upload folder.
    """
    file_path = os.path.join(NEEDLE_METROLOGY_UPLOAD_FOLDER, filename)
    if os.path.exists(file_path):
        return send_from_directory(
            NEEDLE_METROLOGY_UPLOAD_FOLDER, filename, as_attachment=True
        )
    else:
        return "File Not Found", 404


def get_skeleton_tests(fetch_only_skeleton=False):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    skeleton_tests = []

    try:
        if fetch_only_skeleton:
            # Fetch ONLY Skeleton Preparation records (No Test Data)
            query = """
                SELECT
                    s.id AS skeleton_id, s.skeleton_id AS skeleton_skeleton_id,
                    s.comment AS skeleton_comment, s.user_id AS skeleton_user_id,
                    s.datetime_id AS skeleton_datetime_id, s.temp_humi_id AS skeleton_temp_humi_id,
                    s.vtrx_id, s.carrier_id, s.bending_tool_seh_id, s.bending_tool_gb_id,
                    s.ground_balancer_id, s.feh_R_id, s.feh_L_id, s.seh_id,
                    th.temperature, th.dew_point, th.humidity,

                    COALESCE(fehL.feh_id, 'Unknown FEH Left') AS feh_left_name,
                    COALESCE(fehR.feh_id, 'Unknown FEH Right') AS feh_right_name,
                    COALESCE(seh.seh_id, 'Unknown SEH') AS seh_name,
                    COALESCE(vtrx.vtrx_id, 'Unknown VTRX') AS vtrx_name,
                    COALESCE(gb.ground_balancer_id, 'Unknown Ground Balancer') AS gb_name,
                    COALESCE(strftime('%Y-%m-%d %H:%M', d2.working_datetime), 'N/A') AS skeleton_working_datetime,
                    COALESCE(strftime('%Y-%m-%d %H:%M',d2.record_insertion_datetime), 'N/A') AS skeleton_record_insertion_datetime,
                    COALESCE(u.username, 'Unknown User') AS username


                FROM SkeletonTable s
                LEFT JOIN DateTimeTable d2 ON s.datetime_id = d2.id
                LEFT JOIN UserTable u ON s.user_id = u.id
                LEFT JOIN FEHTable fehL ON s.feh_L_id = fehL.id
                LEFT JOIN FEHTable fehR ON s.feh_R_id = fehR.id
                LEFT JOIN SEHTable seh ON s.seh_id = seh.id
                LEFT JOIN VTRXTable vtrx ON s.vtrx_id = vtrx.id
                LEFT JOIN GroundBalancerTable gb ON s.ground_balancer_id = gb.id
                LEFT JOIN TempHumiDewTable th ON s.temp_humi_id = th.id
                ORDER BY d2.working_datetime DESC
            """
        else:
            # Fetch Skeleton Test + Preparation Records (Original Query)
            query = """
                SELECT
                    st.id AS test_id, st.gipht_version,
                    st.lv_yml_file, st.arduino_yml_file, st.root_file,
                    st.files AS test_files, st.comment AS test_comment,
                    st.user_id AS test_user_id, st.datetime_id AS test_datetime_id,
                    st.temp_humi_id AS test_temp_humi_id, st.skeleton_id AS test_skeleton_id,
                    st.station_id AS test_station_id,

                    s.id AS skeleton_id, s.skeleton_id AS skeleton_skeleton_id,
                    s.comment AS skeleton_comment, s.user_id AS skeleton_user_id,
                    s.datetime_id AS skeleton_datetime_id, s.temp_humi_id AS skeleton_temp_humi_id,
                    s.vtrx_id, s.carrier_id, s.bending_tool_seh_id, s.bending_tool_gb_id,
                    s.ground_balancer_id, s.feh_R_id, s.feh_L_id, s.seh_id,
                    th.temperature, th.dew_point, th.humidity,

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
                LEFT JOIN DateTimeTable d1 ON st.datetime_id = d1.id
                LEFT JOIN DateTimeTable d2 ON s.datetime_id = d2.id
                LEFT JOIN UserTable u ON st.user_id = u.id
                LEFT JOIN StationTable station ON st.station_id = station.id
                LEFT JOIN FEHTable fehL ON s.feh_L_id = fehL.id
                LEFT JOIN FEHTable fehR ON s.feh_R_id = fehR.id
                LEFT JOIN SEHTable seh ON s.seh_id = seh.id
                LEFT JOIN VTRXTable vtrx ON s.vtrx_id = vtrx.id
                LEFT JOIN GroundBalancerTable gb ON s.ground_balancer_id = gb.id
                LEFT JOIN TempHumiDewTable th ON st.temp_humi_id = th.id

                ORDER BY d2.working_datetime DESC
            """

        cursor.execute(query)
        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]

        for row in results:
            data = dict(zip(columns, row))
            for file_key in [
                "arduino_yml_file",
                "lv_yml_file",
                "root_file",
            ]:
                if data[file_key]:
                    data[file_key] = f"/download_skeleton_test_file/{data[file_key]}"
                print(f"Processed {file_key}:", data[file_key])

            skeleton_tests.append(data)

    except sqlite3.Error as e:
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    return skeleton_tests


def download_skeleton_test_file(filename):

    file_path = os.path.join(SKELETON_TEST_UPLOAD_FOLDER, filename)
    if os.path.exists(file_path):
        return send_from_directory(
            SKELETON_TEST_UPLOAD_FOLDER, filename, as_attachment=True
        )
    else:
        return "File Not Found", 404


def get_kapton_gluing_data():

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    kapton_gluing_tests = []

    try:
        cursor.execute(
            """
            SELECT kg.id, kg.glue_prepared_at, kg.cooling_point, kg.files, kg.comment,
                   kg.date_time_id AS test_datetime_id, kg.user_id, kg.temp_humi_dew_id,
                   kg.sensor_id, kg.glue_part_A_id, kg.glue_part_B_id,
                   kg.kapton_long_strips_id, kg.kapton_short_strips_id,
                   kg.jig_id, kg.station_id,

                   COALESCE(u.username, 'Unknown User') AS username,
                   COALESCE(s.sensor_id, 'Unknown Sensor') AS sensor_name,
                   COALESCE(j.name, 'Unknown Jig') AS jig_name,
                   COALESCE(gA.glue_batch_id, 'Unknown Glue Batch A') AS glue_part_A_batch,
                   COALESCE(gB.glue_batch_id, 'Unknown Glue Batch B') AS glue_part_B_batch,
                   COALESCE(st.station_name, 'Unknown Station') AS station_name,
                   COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                   COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime


            FROM KaptonGluingTable kg
            LEFT JOIN UserTable u ON kg.user_id = u.id
            LEFT JOIN SensorTable s ON kg.sensor_id = s.id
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
        print("Columns Retrieved:", columns)
        print("Total Records Retrieved:", len(results))

        for row in results:
            (
                test_id,
                glue_prepared_at,
                cooling_point,
                files,
                comment,
                date_time_id,
                user_id,
                temp_humi_dew_id,
                sensor_id,
                glue_part_A_id,
                glue_part_B_id,
                kapton_long_strips_id,
                kapton_short_strips_id,
                jig_id,
                station_id,
                username,
                sensor_name,
                jig_name,
                glue_part_A_batch,
                glue_part_B_batch,
                station_name,
                working_datetime,
                record_insertion_datetime,
            ) = row

            # Process file paths
            file_paths = []
            if files:
                file_names = files.split(",")
                file_paths = [
                    f"/download_kapton_gluing_file/{file}" for file in file_names
                ]

            kapton_gluing_tests.append(
                {
                    "test_id": test_id,
                    "glue_prepared_at": glue_prepared_at,
                    "cooling_point": cooling_point,
                    "files": file_paths,
                    "comment": comment,
                    "date_time_id": date_time_id,
                    "user_id": user_id,
                    "username": username,
                    "temp_humi_dew_id": temp_humi_dew_id,
                    "sensor_id": sensor_id,
                    "sensor_name": sensor_name,
                    "glue_part_A_id": glue_part_A_id,
                    "glue_part_A_batch": glue_part_A_batch,
                    "glue_part_B_id": glue_part_B_id,
                    "glue_part_B_batch": glue_part_B_batch,
                    "kapton_long_strips_id": kapton_long_strips_id,
                    "kapton_short_strips_id": kapton_short_strips_id,
                    "jig_id": jig_id,
                    "jig_name": jig_name,
                    "station_id": station_id,
                    "station_name": station_name,
                    "working_datetime": working_datetime,
                    "record_insertion_datetime": record_insertion_datetime,
                }
            )

    except sqlite3.Error as e:
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    return kapton_gluing_tests


def download_kapton_gluing_file(filename):
    """
    Route to download files from the Kapton Gluing upload folder.
    """
    file_path = os.path.join(KAPTON_GLUING_UPLOAD_FOLDER, filename)
    if os.path.exists(file_path):
        return send_from_directory(
            KAPTON_GLUING_UPLOAD_FOLDER, filename, as_attachment=True
        )
    else:
        return "File Not Found", 404


def get_sensor_hv_tail_bonding():
    """
    Fetch Sensor HV Tail Bonding data from SensorHVTailBondingTable and return it as a list of dictionaries.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    sensor_hv_tail_bonding = []

    try:
        cursor.execute(
            """
            SELECT
                sb.id AS test_id, sb.comment AS test_comment, sb.files AS test_files,
                sb.user_id AS test_user_id, sb.date_time_id AS test_datetime_id,
                sb.temp_humi_dew_id AS test_temp_humi_dew_id, sb.sensor_id AS test_sensor_id,
                sb.jig_id AS test_jig_id, sb.bond_wire_id AS test_bond_wire_id,
                sb.wire_bonder_wedge_tool_id AS test_wire_bonder_wedge_tool_id, sb.station_id AS test_station_id,

                s.sensor_id,
                j.name AS jig_name, bw.spool_id AS bond_wire_spool,
                wbt.wedge_tool_id AS wire_bonder_wedge_tool,
                st.station_name, u.username,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime

            FROM SensorHVTailBondingTable sb
            LEFT JOIN DateTimeTable d ON sb.date_time_id = d.id
            LEFT JOIN SensorTable s ON sb.sensor_id = s.id
            LEFT JOIN JigTable j ON sb.jig_id = j.id
            LEFT JOIN BondWireTable bw ON sb.bond_wire_id = bw.id
            LEFT JOIN WireBonderWedgeToolTable wbt ON sb.wire_bonder_wedge_tool_id = wbt.id
            LEFT JOIN StationTable st ON sb.station_id = st.id
            LEFT JOIN UserTable u ON sb.user_id = u.id
            ORDER BY d.working_datetime DESC
        """
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]

        for row in results:
            data = dict(zip(columns, row))
            print("\nRetrieved Data Keys:", list(data.keys()))  # Debugging statement

            # Process files (Split into images and downloadable files)
            if data["test_files"]:
                file_names = data["test_files"].split(",")
                data["test_images"] = [
                    f"/download_sensor_hv_tail_bonding_file/{img.strip()}"
                    for img in file_names
                    if img.strip().lower().endswith((".png", ".jpg", ".jpeg"))
                ]
                data["downloadable_files"] = [
                    f"/download_sensor_hv_tail_bonding_file/{file.strip()}"
                    for file in file_names
                    if file.strip().lower().endswith((".csv", ".yml", ".yaml"))
                ]
            else:
                data["test_images"] = []
                data["downloadable_files"] = []

            print("Image Files Processed:", data["test_images"])  # Debugging statement
            print(
                "Downloadable Files Processed:", data["downloadable_files"]
            )  # Debugging statement

            sensor_hv_tail_bonding.append(data)

    except sqlite3.Error as e:
        print(f"Database Error: {e}")  # Print error message
    finally:
        cursor.close()
        conn.close()

    print(
        f"Total Sensor HV Tail Bonding Records Retrieved: {len(sensor_hv_tail_bonding)}"
    )  # Debugging statement
    return sensor_hv_tail_bonding


def download_sensor_hv_tail_bonding_file(filename):
    """
    Route to download files from the Sensor HV Tail Bonding upload folder.
    """
    file_path = os.path.join(SENSOR_HV_TAIL_BONDING_UPLOAD_FOLDER, filename)
    if os.path.exists(file_path):
        return send_from_directory(
            SENSOR_HV_TAIL_BONDING_UPLOAD_FOLDER, filename, as_attachment=True
        )
    else:
        return "File Not Found", 404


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
                se."primary" AS test_id, se.glue_prepared_at,
                COALESCE(se.comment, 'No Comment') AS test_comment,
                COALESCE(se.files, '') AS test_files,
                se.date_time_id AS test_datetime_id, se.user_id AS test_user_id,
                se.temp_humi_dew_id AS test_temp_humi_dew_id,
                se.sensor_id AS test_sensor_id, se.jig_id AS test_jig_id,
                se.glue_part_A_id AS test_glue_part_A_id,
                se.glue_part_B_id AS test_glue_part_B_id, se.station_id AS test_station_id,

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
                COALESCE(th.dew_point, 'N/A') AS dew_point


            FROM SensorHVTailEncapsulationTable se
            LEFT JOIN DateTimeTable d ON se.date_time_id = d.id
            LEFT JOIN SensorTable s ON se.sensor_id = s.id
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
            # print("\nRetrieved Data:", data)

            # Process files
            if data["test_files"]:
                file_names = data["test_files"].split(",")
                data["test_images"] = [
                    f"/download_sensor_hv_tail_encapsulation_file/{img.strip()}"
                    for img in file_names
                    if img.strip().lower().endswith((".png", ".jpg", ".jpeg"))
                ]
                data["downloadable_files"] = [
                    f"/download_sensor_hv_tail_encapsulation_file/{file.strip()}"
                    for file in file_names
                    if file.strip().lower().endswith((".csv", ".yml", ".yaml"))
                ]
            else:
                data["test_images"] = []
                data["downloadable_files"] = []

            sensor_hv_tail_encapsulations.append(data)

    except sqlite3.Error as e:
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
    file_path = os.path.join(SENSOR_HV_TAIL_ENCAPSULATION_UPLOAD_FOLDER, filename)
    if os.path.exists(file_path):
        return send_from_directory(
            SENSOR_HV_TAIL_ENCAPSULATION_UPLOAD_FOLDER, filename, as_attachment=True
        )

    else:
        return "File Not Found", 404


def get_noise_test():
    """
    Fetch Noise Test GIPHT data from NoiseTestGIPHTTable and return it as a list of dictionaries.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    noise_test_gipht = []

    try:
        cursor.execute(
            """
            SELECT
                nt.id AS test_id, nt.arduino_yml_file, nt.hv_yml_file, nt.lv_yml_file, nt.iv_yml_file, nt.root_file, nt.gipht_version, nt.run_type,
                nt.comment AS test_comment, nt.files AS test_files,
                nt.user_id AS test_user_id, nt.date_time_id AS test_datetime_id,
                nt.temp_humi_dew_id AS test_temp_humi_dew_id, nt.hybrid_gluing_id AS test_hybrid_gluing_id,
                nt.station_id AS test_station_id,

                st.station_name, u.username,th.temperature, th.dew_point, th.humidity, hg.module_id,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
                COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime

            FROM NoiseTestGIPHTTable nt
            LEFT JOIN DateTimeTable d ON nt.date_time_id = d.id
            LEFT JOIN StationTable st ON nt.station_id = st.id
            LEFT JOIN UserTable u ON nt.user_id = u.id
            LEFT JOIN TempHumiDewTable th ON nt.temp_humi_dew_id = th.id
            LEFT JOIN HybridGluingTable hg ON nt.hybrid_gluing_id = hg.id
            ORDER BY d.working_datetime DESC
        """
        )

        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        print("Columns Retrieved:", columns)
        print("Total Records Retrieved:", len(results))

        for row in results:
            data = dict(zip(columns, row))
            print("\nRetrieved Data Keys:", list(data.keys()))

            for file_key in [
                "arduino_yml_file",
                "hv_yml_file",
                "lv_yml_file",
                "iv_yml_file",
                "root_file",
            ]:
                if data[file_key]:
                    data[file_key] = f"/download_noise_test_file/{data[file_key]}"
                print(f"Processed {file_key}:", data[file_key])

            # Handle multiple test files (images)
            if data["test_files"]:
                image_files = data["test_files"].split(",")
                data["test_images"] = [
                    f"/download_noise_test_file/{img.strip()}" for img in image_files
                ]
            else:
                data["test_images"] = []

            print("Processed Test Images:", data["test_images"])

            noise_test_gipht.append(data)

    except sqlite3.Error as e:
        print(f"Database Error: {e}")
    finally:
        cursor.close()
        conn.close()

    return noise_test_gipht


def download_noise_test_file(filename):
    """
    Route to download files from the Noise Test GIPHT upload folder.
    """
    file_path = os.path.join(NOISE_TEST_UPLOAD_FOLDER, filename)
    if os.path.exists(file_path):
        return send_from_directory(
            NOISE_TEST_UPLOAD_FOLDER, filename, as_attachment=True
        )
    else:
        return "File Not Found", 404


def get_hybrid_gluing():

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    hybrid_gluing = []

    cursor.execute(
        """
        SELECT
            hg.id AS test_id, hg.module_id, hg.glue_prepared_at, hg.files AS test_files,
            hg.comment AS test_comment, hg.user_id, hg.datetime_id,
            hg.temp_humi_dew_id AS test_temp_humi_dew_id, hg.glue_part_A_id, hg.glue_part_B_id,
            hg.sensor_gluing_id, hg.skeleton_id, hg.jig_id, hg.station_id,

            st.station_name, u.username, th.temperature, th.dew_point, th.humidity,
            sk.skeleton_id, j.name, sg.bare_module_id,

            COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
            COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,
            COALESCE(gA.glue_batch_id, 'Unknown Glue Batch A') AS glue_part_A_batch,
            COALESCE(gB.glue_batch_id, 'Unknown Glue Batch B') AS glue_part_B_batch

        FROM HybridGluingTable hg
        LEFT JOIN DateTimeTable d ON hg.datetime_id = d.id
        LEFT JOIN StationTable st ON hg.station_id = st.id
        LEFT JOIN UserTable u ON hg.user_id = u.id
        LEFT JOIN SensorGluingTable sg ON hg.sensor_gluing_id = sg.id
        LEFT JOIN SkeletonTable sk ON hg.skeleton_id = sk.id
        LEFT JOIN JigTable j ON hg.jig_id = j.id
        LEFT JOIN GlueTable gA ON hg.glue_part_A_id = gA.id
        LEFT JOIN GlueTable gB ON hg.glue_part_B_id = gB.id
        LEFT JOIN TempHumiDewTable th ON hg.temp_humi_dew_id = th.id
        ORDER BY d.working_datetime DESC
    """
    )

    results = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]
    print("Columns Retrieved:", columns)
    print("Total Records Retrieved:", len(results))

    for row in results:
        data = dict(zip(columns, row))
        print("\nRetrieved Data Keys:", list(data.keys()))

        # Process individual file paths
        if data["test_files"]:
            file_names = data["test_files"].split(",")
            data["test_images"] = [
                f"/download_hybrid_gluing_file/{img.strip()}" for img in file_names
            ]
            data["downloadable_files"] = [
                f"/download_hybrid_gluing_file/{file.strip()}" for file in file_names
            ]
        else:
            data["test_images"] = []
            data["downloadable_files"] = []

        print("Image Files Processed:", data["test_images"])
        print("Downloadable Files Processed:", data["downloadable_files"])

        hybrid_gluing.append(data)

    cursor.close()
    conn.close()

    print(
        f"Total Hybrid Gluing Records Retrieved: {len(hybrid_gluing)}"
    )  # Debugging statement
    return hybrid_gluing


def download_hybrid_gluing_file(filename):
    """
    Route to download files from the Hybrid Gluing upload folder.
    """
    file_path = os.path.join(HYBRID_GLUING_UPLOAD_FOLDER, filename)
    if os.path.exists(file_path):
        return send_from_directory(
            HYBRID_GLUING_UPLOAD_FOLDER, filename, as_attachment=True
        )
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
            sg.id AS test_id, sg.bare_module_id, sg.module_spacing, sg.cooling_point, sg.glue_prepared_at, sg.files AS test_files,
            sg.comment AS test_comment, sg.user_id, sg.datetimeid AS test_datetime_id,
            sg.temp_humi_dewid AS test_temp_humi_dew_id, sg.top_sensor_id, sg.bottom_sensor_id,
            sg.main_bridge_R_id, sg.main_bridge_L_id, sg.stump_bridge_seh_id, sg.stump_bridge_gb_id,
            sg.jig_id, sg.glue_part_A_id, sg.glue_part_B_id, sg.station_id,

            st.station_name, u.username, s.sensor_id AS top_sensor_name, s2.sensor_id AS bottom_sensor_name,j.name AS jig_name, th.temperature, th.dew_point, th.humidity,
            COALESCE(strftime('%Y-%m-%d %H:%M', d.working_datetime), 'N/A') AS working_datetime,
            COALESCE(strftime('%Y-%m-%d %H:%M', d.record_insertion_datetime), 'N/A') AS record_insertion_datetime,
            COALESCE(gA.glue_batch_id, 'Unknown Glue Batch A') AS glue_part_A_batch,
            COALESCE(gB.glue_batch_id, 'Unknown Glue Batch B') AS glue_part_B_batch

        FROM SensorGluingTable sg
        LEFT JOIN DateTimeTable d ON sg.datetimeid = d.id
        LEFT JOIN StationTable st ON sg.station_id = st.id
        LEFT JOIN UserTable u ON sg.user_id = u.id
        LEFT JOIN GlueTable gA ON sg.glue_part_A_id = gA.id
        LEFT JOIN GlueTable gB ON sg.glue_part_B_id = gB.id
        LEFT JOIN SensorTable s ON sg.top_sensor_id = s.id
        LEFT JOIN SensorTable s2 ON sg.bottom_sensor_id = s2.id
        LEFT JOIN JigTable j ON sg.jig_id = j.id
        LEFT JOIN TempHumiDewTable th ON sg.temp_humi_dewid = th.id
        ORDER BY d.working_datetime DESC
    """
    )

    results = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]

    for row in results:
        data = dict(zip(columns, row))

        # Process file paths
        file_paths = []
        if data["test_files"]:
            file_names = data["test_files"].split(",")
            file_paths = [
                f"/download_sensor_gluing_file/{file.strip()}" for file in file_names
            ]

        data["test_files"] = file_paths

        sensor_gluing_tests.append(data)

    cursor.close()
    conn.close()

    return sensor_gluing_tests


def download_sensor_gluing_file(filename):
    """
    Route to download files from the Sensor Gluing upload folder.
    """
    file_path = os.path.join(SENSOR_GLUING_UPLOAD_FOLDER, filename)
    if os.path.exists(file_path):
        return send_from_directory(
            SENSOR_GLUING_UPLOAD_FOLDER, filename, as_attachment=True
        )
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
            pt.comment AS test_comment, pt.user_id, pt.date_time_id AS test_datetime_id, pt.quadrant AS quadrant, pt.excel_file AS excel_file,
            pt.temp_humi_dew_id AS test_temp_humi_dew_id, pt.files, j.name AS jig_name, hg.id AS hybrid_gluing,
            pt.station_id, th.temperature, th.dew_point, th.humidity,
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

        # Process file paths
        file_paths = []
        if data["files"]:
            file_names = data["files"].split(",")
            file_paths = [
                f"/download_pull_test_file/{file.strip()}" for file in file_names
            ]

        data["files"] = file_paths

        pull_test.append(data)

    cursor.close()
    conn.close()

    return pull_test


def download_pull_test_file(filename):
    """
    Route to download files from the Pull Test upload folder.
    """
    file_path = os.path.join(PULL_TEST_UPLOAD_FOLDER, filename)
    if os.path.exists(file_path):
        return send_from_directory(
            PULL_TEST_UPLOAD_FOLDER, filename, as_attachment=True
        )
    else:
        return "File Not Found", 404


def get_module_final_data():
    """
    Fetch Module Final Assembly data and join it with all relevant tables.
    Returns a list of dictionaries with structured data.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    module_final_data = []

    cursor.execute(
        """
        SELECT
            mf.id AS module_final_id, mf.module_name, mf.production_date,
            mf.files AS module_final_files, mf.comment AS module_final_comment,
            mf.user_id AS module_final_user_id,
            COALESCE(u.username, 'Unknown User') AS module_final_username,  -- Include username
            COALESCE(strftime('%Y-%m-%d %H:%M', dt.working_datetime), 'N/A') AS module_final_working_datetime,
            COALESCE(strftime('%Y-%m-%d %H:%M', dt.record_insertion_datetime), 'N/A') AS module_final_record_insertion_datetime,

            -- Hybrid Gluing Details
            hg.id AS hybrid_gluing_id, hg.glue_prepared_at, hg.files AS hybrid_gluing_files, hg.comment AS hybrid_gluing_comment,
            hg.user_id AS hybrid_gluing_user_id, hg.temp_humi_dew_id, hg.glue_part_A_id, hg.glue_part_B_id,
            hg.sensor_gluing_id, hg.skeleton_id, hg.jig_id, hg.station_id,

            -- Sensor Gluing Details
            sg.bare_module_id, sg.module_spacing, sg.cooling_point, sg.glue_prepared_at AS sensor_glue_prepared_at,
            sg.files AS sensor_gluing_files, sg.comment AS sensor_gluing_comment,
            sg.user_id AS sensor_gluing_user_id, sg.temp_humi_dewid AS sensor_temp_humi_dew_id,
            sg.top_sensor_id, sg.bottom_sensor_id, sg.main_bridge_R_id, sg.main_bridge_L_id,
            sg.stump_bridge_seh_id, sg.stump_bridge_gb_id, sg.jig_id AS sensor_jig_id,
            sg.glue_part_A_id AS sensor_glue_part_A_id, sg.glue_part_B_id AS sensor_glue_part_B_id, sg.station_id AS sensor_station_id,
            COALESCE(s_top.sensor_id, 'Unknown Top Sensor') AS top_sensor_name,  -- Top Sensor Name
            COALESCE(s_bottom.sensor_id, 'Unknown Bottom Sensor') AS bottom_sensor_name,  -- Bottom Sensor Name

            -- Skeleton Table
            sk.skeleton_id, sk.files AS skeleton_files, sk.comment AS skeleton_comment, sk.user_id AS skeleton_user_id,
            sk.datetime_id AS skeleton_datetime_id, sk.temp_humi_id AS skeleton_temp_humi_id, sk.vtrx_id, sk.carrier_id,
            sk.bending_tool_seh_id, sk.bending_tool_gb_id, sk.ground_balancer_id, sk.feh_R_id, sk.feh_L_id, sk.seh_id,

            -- FEH Table
            feh.feh_id, feh.material_receiver_common_id AS feh_material_receiver_common_id,

            -- SEH Table
            seh.seh_id, seh.material_receiver_common_id AS seh_material_receiver_common_id,

            -- VTRx Table
            vtrx.vtrx_id, vtrx.material_receiver_common_id AS vtrx_material_receiver_common_id

        FROM ModuleFinalTable mf
        LEFT JOIN DateTimeTable dt ON mf.date_time_id = dt.id
        LEFT JOIN HybridGluingTable hg ON mf.hybrid_gluing_id = hg.id
        LEFT JOIN SensorGluingTable sg ON hg.sensor_gluing_id = sg.id
        LEFT JOIN SensorTable s_top ON sg.top_sensor_id = s_top.id
        LEFT JOIN SensorTable s_bottom ON sg.bottom_sensor_id = s_bottom.id
        LEFT JOIN SkeletonTable sk ON hg.skeleton_id = sk.skeleton_id
        LEFT JOIN FEHTable feh ON sk.feh_R_id = feh.id OR sk.feh_L_id = feh.id
        LEFT JOIN SEHTable seh ON sk.seh_id = seh.id
        LEFT JOIN VTRxTable vtrx ON sk.vtrx_id = vtrx.id
        LEFT JOIN UserTable u ON mf.user_id = u.id

    """
    )

    results = cursor.fetchall()
    print("DEBUG: Raw SQL Query Results -->", results)
    columns = [desc[0] for desc in cursor.description]

    # Define folder mappings
    folder_mapping = {
        "module_final_files": "MODULE_ENCAPSULATION_UPLOAD_FOLDER",
        "hybrid_gluing_files": "HYBRID_GLUING_UPLOAD_FOLDER",
        "sensor_gluing_files": "SENSOR_GLUING_UPLOAD_FOLDER",
        "skeleton_files": "SKELETON_TEST_UPLOAD_FOLDER",
    }

    for row in results:
        data = dict(zip(columns, row))

        # Process file paths and associate them with their correct folder
        for key, folder in folder_mapping.items():
            if data[key]:
                file_names = data[key].split(",")
                data[key] = [
                    f"/download_workflow_file/{folder}/{file.strip()}"
                    for file in file_names
                ]
            else:
                data[key] = []

        module_final_data.append(data)
    print("DEBUG: Processed Module Final Data -->", module_final_data)

    cursor.close()
    conn.close()

    return module_final_data


def get_module_preparation_status():
    """
    Fetch module preparation status including different steps.
    Returns a list of dictionaries with module names and step completion status.
    """
    connection = sqlite3.connect("nisers.db")
    cursor = connection.cursor()

    # Fetch all modules
    cursor.execute("SELECT module_name, hybrid_gluing_id FROM ModuleFinalTable")
    modules = cursor.fetchall()

    preparation_steps = [
        "Hybrid Gluing",
        "Sensor Gluing",
        "Skeleton Assembly",
        "FEH Integration",
        "SEH Integration",
        "VTRX Integration",
    ]

    module_status_list = []

    for module_name, hybrid_gluing_id in modules:
        module_status = {"module_name": module_name, "steps": {}}

        # Queries to check step completion
        step_queries = {
            "Hybrid Gluing": "SELECT id FROM HybridGluingTable WHERE id = ?",
            "Sensor Gluing": "SELECT id FROM SensorGluingTable WHERE id IN (SELECT sensor_gluing_id FROM HybridGluingTable WHERE id = ?)",
            "Skeleton Assembly": "SELECT id FROM SkeletonTable WHERE skeleton_id IN (SELECT skeleton_id FROM HybridGluingTable WHERE id = ?)",
            "FEH Integration": "SELECT id FROM FEHTable WHERE feh_id IN (SELECT feh_R_id FROM SensorGluingTable WHERE id IN (SELECT sensor_gluing_id FROM HybridGluingTable WHERE id = ?))",
            "SEH Integration": "SELECT id FROM SEHTable WHERE seh_id IN (SELECT seh_id FROM SensorGluingTable WHERE id IN (SELECT sensor_gluing_id FROM HybridGluingTable WHERE id = ?))",
            "VTRX Integration": "SELECT id FROM VTRxTable WHERE vtrx_id IN (SELECT vtrx_id FROM SkeletonTable WHERE skeleton_id IN (SELECT skeleton_id FROM HybridGluingTable WHERE id = ?))",
        }

        for step, query in step_queries.items():
            cursor.execute(query, (hybrid_gluing_id,))
            result = cursor.fetchone()
            module_status["steps"][step] = bool(result)  # True if completed

        module_status_list.append(module_status)

    connection.close()
    return module_status_list


def get_sensor_process_summary(sensor_name):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    summary = []

    try:
        # Step 1: Get sensor_id from sensor_name
        cursor.execute("SELECT id FROM SensorTable WHERE sensor_id = ?", (sensor_name,))
        result = cursor.fetchone()
        if not result:
            print(f"No sensor found with name: {sensor_name}")
            return []
        sensor_id = result[0]

        # Step 2: Get bare_module_id from SensorGluingTable
        cursor.execute(
            """
            SELECT bare_module_id FROM SensorGluingTable
            WHERE top_sensor_id = ? OR bottom_sensor_id = ?
        """,
            (sensor_id, sensor_id),
        )
        module_result = cursor.fetchone()
        bare_module_id = module_result[0] if module_result else None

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
                SELECT e."primary", d.working_datetime
                FROM SensorHVTailEncapsulationTable e
                LEFT JOIN DateTimeTable d ON e.date_time_id = d.id
                WHERE e.sensor_id = ?
            """,
                sensor_id,
            ),
            "Sensor-Kapton HV Isolation Test": (
                """
                SELECT h.id, d.working_datetime
                FROM HVTable h
                LEFT JOIN DateTimeTable d ON h.datetime_id = d.id
                WHERE h.sensor_id = ?
            """,
                sensor_id,
            ),
            "Sensor IV Test": (
                """
                SELECT i.id, d.working_datetime
                FROM IVTable i
                LEFT JOIN DateTimeTable d ON i.datetime_id = d.id
                WHERE i.sensor_id = ?
            """,
                sensor_id,
            ),
            "Sensor Gluing": (
                """
                SELECT sg.id, d.working_datetime
                FROM SensorGluingTable sg
                LEFT JOIN DateTimeTable d ON sg.datetimeid = d.id
                WHERE sg.bare_module_id = ?
            """,
                bare_module_id,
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


def get_module_process_summary(module_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    summary = []

    try:
        queries = {
            "Sensor Gluing": """
                SELECT sg.id, d.working_datetime
                FROM SensorGluingTable sg
                LEFT JOIN DateTimeTable d ON sg.datetimeid = d.id
                WHERE sg.bare_module_id = ?
            """,
            "Needle Metrology": """
                SELECT nm.id, d.working_datetime
                FROM NeedleMetrologyTable nm
                LEFT JOIN DateTimeTable d ON nm.datetime_id = d.id
                WHERE nm.sensor_gluing_id = (
                    SELECT id FROM SensorGluingTable WHERE bare_module_id = ?
                )
            """,
            "Hybrid Gluing": """
                SELECT hg.id, d.working_datetime
                FROM HybridGluingTable hg
                LEFT JOIN DateTimeTable d ON hg.datetime_id = d.id
                WHERE hg.module_id = ?
            """,
            "Noise Test GIPHT": """
                SELECT nt.id, d.working_datetime
                FROM NoiseTestGIPHTTable nt
                LEFT JOIN DateTimeTable d ON nt.date_time_id = d.id
                WHERE nt.hybrid_gluing_id = (
                    SELECT id FROM HybridGluingTable WHERE module_id = ?
                )
            """,
        }

        for process, query in queries.items():
            cursor.execute(query, (module_id,))
            rows = cursor.fetchall()
            for row in rows:
                summary.append(
                    {
                        "process": process,
                        "record_id": row[0],
                        "datetime": row[1],
                        "url": f"/workflow_viewer?workflow_name={process.replace(' ', '+')}&module_id={module_id}",
                    }
                )

    finally:
        cursor.close()
        conn.close()

    return summary
