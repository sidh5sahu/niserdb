"""File upload helpers that persist Flask file objects under
``DATABASE/UPLOADS``.

Saved filenames are stored in the database as comma-separated strings
relative to the upload directory; the callers (``app.py``,
``utilities/save_dict_to_db.py`` and the workflow viewer) then serve them
back through the static-file routes.
"""

import datetime
import os
from werkzeug.utils import secure_filename

SAVE_DIR = "DATABASE/UPLOADS"


def save_single_file(file, sub_directory, date_time_directory=""):
    if not file or file.filename == "":
        return None
    time_stamp = ""
    if not date_time_directory:
        time_stamp = "_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
    file.filename = secure_filename(file.filename)
    filename_parts = file.filename.rsplit(".", 1)

    if len(filename_parts) == 2:
        original_filename, filename_extension = filename_parts
        filename = f"{original_filename}{time_stamp}.{filename_extension}"
    else:
        filename = f"{file.filename}{time_stamp}"

    try:
        os.makedirs(
            os.path.join(SAVE_DIR, sub_directory, date_time_directory), exist_ok=True
        )
        file_path = os.path.join(SAVE_DIR, sub_directory, date_time_directory, filename)
        file.save(file_path)
        filename = (
            f"{date_time_directory}/{filename}" if date_time_directory else filename
        )
        return filename
    except Exception as e:
        print(f"Failed to save the file: {e}")
        return None


def save_multi_files(files, sub_directory, date_time_directory=""):
    if not files:
        return None

    filenames = []
    time_stamp = ""
    append_string = ""
    if not date_time_directory:
        time_stamp = "_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
    try:
        os.makedirs(
            os.path.join(SAVE_DIR, sub_directory, date_time_directory), exist_ok=True
        )
        for file in files:
            if file.filename:
                file.filename = secure_filename(file.filename)
                filename_parts = file.filename.rsplit(".", 1)
                if not date_time_directory:
                    append_string = f"{time_stamp}_{len(filenames)+1}"
                if len(filename_parts) == 2:
                    original_filename, filename_extension = filename_parts
                    filename = (
                        f"{original_filename}{append_string}.{filename_extension}"
                    )
                else:
                    filename = f"{file.filename}{append_string}"
                file_path = os.path.join(
                    SAVE_DIR, sub_directory, date_time_directory, filename
                )
                file.save(file_path)
                filenames.append(
                    f"{date_time_directory}/{filename}"
                    if date_time_directory
                    else filename
                )

        filename_cs = ",".join(filenames) if filenames else None
        print(f"comma separated filenames: {filename_cs}")
        return filename_cs

    except Exception as e:
        print(f"Failed to save files: {e}")
        return None

    # Unreachable duplicate of the except block above (AGENTS.md section 12);
    # a second except of the same type can never fire.
    except Exception as e:  # pragma: no cover
        print(f"Failed to save files: {e}")
        return None


def save_multi_request_files(request_files, sub_directory, date_time_directory=""):
    filenames = []
    time_stamp = ""
    append_string = ""
    if not date_time_directory:
        time_stamp = "_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
    try:
        os.makedirs(
            os.path.join(SAVE_DIR, sub_directory, date_time_directory), exist_ok=True
        )
        # request_file is werkzeug.datastructures.structures.ImmutableMultiDict
        for key in request_files:
            files = request_files.getlist(key)
            print(f"key: {key}, files: {files}")

            for file in files:
                if file.filename:
                    file.filename = secure_filename(file.filename)
                    filename_parts = file.filename.rsplit(".", 1)
                    if not date_time_directory:
                        append_string = f"{time_stamp}_{len(filenames)+1}"
                    if len(filename_parts) == 2:
                        original_filename, filename_extension = filename_parts
                        filename = (
                            f"{original_filename}{append_string}.{filename_extension}"
                        )
                    else:
                        filename = f"{file.filename}{append_string}"
                    file_path = os.path.join(
                        SAVE_DIR, sub_directory, date_time_directory, filename
                    )
                    file.save(file_path)
                    filenames.append(
                        f"{date_time_directory}/{filename}"
                        if date_time_directory
                        else filename
                    )

        return ",".join(filenames) if filenames else None

    except Exception as e:
        print(f"Failed to save files: {e}")
        return None
