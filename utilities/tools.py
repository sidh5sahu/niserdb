import os
import sqlite3
from flask import url_for

MATERIAL_UPLOAD_FOLDER = "DATABASE/UPLOADS/material_receiver_resources/"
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
        print(f"⚠️ Database Error: {e}")
        filenames = []
    finally:
        cursor.close()
        conn.close()

    for filename in filenames:
        filepath = os.path.join(MATERIAL_UPLOAD_FOLDER, filename.strip())  
        if os.path.exists(filepath) and filename.split('.')[-1] in valid_extensions:
            image_list.append(f"/get_image/{filename.strip()}")  # URL to serve file

    return image_list if image_list else [url_for("static", filename="uploads/material_receiver_resources/placeholder.jpg")]
