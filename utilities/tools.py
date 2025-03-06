import os
import sqlite3
from flask import url_for,send_from_directory

MATERIAL_UPLOAD_FOLDER = "DATABASE/UPLOADS/material_receiver_resources/"
IV_UPLOAD_FOLDER = "DATABASE/UPLOADS/iv_form_resources/"
HV_UPLOAD_FOLDER = "DATABASE/UPLOADS/hv_form_resources/"

DB_PATH = "DATABASE/DB/nisers.db"  

def get_material_images(material_id):
    """
    Get image filenames for a given material_id from the database
    and check if they exist in the folder.
    """
    image_list = []
    valid_extensions = ["jpg", "png", "jpeg", "gif"]

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT files FROM MaterialReceivingCommonTable WHERE id = ?", (material_id,))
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
        if os.path.exists(filepath) and filename.split('.')[-1] in valid_extensions:
            image_list.append(f"/get_image/{filename.strip()}")  # URL to serve file

    return image_list if image_list else [url_for("static", filename="uploads/material_receiver_resources/placeholder.jpg")]

def get_sensor_iv_tests():
   
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    iv_tests = []
    
    try:
        cursor.execute("""
            SELECT i.id, i.iv_csv, i.files, i.comment, i.datetime_id, i.user_id, i.sensor_id, i.station_id,
                   COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                   COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime
            FROM IVTable i
            LEFT JOIN DateTimeTable d ON i.datetime_id = d.id
        """)
        
        results = cursor.fetchall()

        for row in results:
            test_id, iv_csv, files, comment, datetime_id, user_id, sensor_id, station_id, working_datetime, record_insertion_datetime = row
            iv_csv_path = f"download_sensor_iv_file/{iv_csv}" if iv_csv else None
            image_path = f"download_sensor_iv_file/{files}" if files else None

            iv_tests.append({
                "id": test_id,
                "iv_csv": iv_csv_path,
                "files": image_path,
                "comment": comment,
                "datetime_id": datetime_id,
                "working_datetime": working_datetime,
                "record_insertion_datetime": record_insertion_datetime,
                "user_id": user_id,
                "sensor_id": sensor_id,
                "station_id": station_id,
            })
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
   
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    hv_tests = []
    
    try:
        cursor.execute("""
            SELECT i.id, i.hv_csv, i.files, i.comment, i.datetime_id, i.user_id, i.sensor_id, i.station_id,
                   COALESCE(d.working_datetime, 'N/A') AS working_datetime,  
                   COALESCE(d.record_insertion_datetime, 'N/A') AS record_insertion_datetime
            FROM HVTable i
            LEFT JOIN DateTimeTable d ON i.datetime_id = d.id
        """)
        
        results = cursor.fetchall()

        for row in results:
            test_id, hv_csv, files, comment, datetime_id, user_id, sensor_id, station_id, working_datetime, record_insertion_datetime = row
            hv_csv_path = f"/download_sensor_hv_isolation_file/{hv_csv}" if hv_csv else None
            image_path = f"/download_sensor_hv_isolation_file/{files}" if files else None

            hv_tests.append({
                "id": test_id,
                "hv_csv": hv_csv_path,
                "files": image_path,
                "comment": comment,
                "datetime_id": datetime_id,
                "working_datetime": working_datetime,
                "record_insertion_datetime": record_insertion_datetime,
                "user_id": user_id,
                "sensor_id": sensor_id,
                "station_id": station_id,
            })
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