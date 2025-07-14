import datetime
import os
from werkzeug.utils import secure_filename

SAVE_DIR = "DATABASE/UPLOADS"
def save_single_file(file, sub_directory):
    if file.filename == "":
        return None
    print(f"File name: {file}")
    time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
    file.filename = secure_filename(file.filename)
    filename_parts = file.filename.rsplit(".", 1)

    if len(filename_parts) == 2:
        original_filename, filename_extension = filename_parts
        filename = f"{original_filename}_{time_stamp}.{filename_extension}"
    else:
        filename = f"{file.filename}_{time_stamp}"

    try:
        os.makedirs(os.path.join(SAVE_DIR, sub_directory), exist_ok=True)
        file_path = os.path.join(SAVE_DIR, sub_directory, filename)
        file.save(file_path)
        return filename
    except Exception as e:
        print(f"Failed to save the file: {e}")
        return None


def save_multi_files(files, sub_directory):
    filenames = []
    time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
    try:
        os.makedirs(os.path.join(SAVE_DIR, sub_directory), exist_ok=True)
        for file in files:
            if file.filename:
                file.filename = secure_filename(file.filename)
                filename_parts = file.filename.rsplit(".", 1)
                if len(filename_parts) == 2:
                    original_filename, filename_extension = filename_parts
                    filename = f"{original_filename}_{time_stamp}_{len(filenames)+1}.{filename_extension}"
                else:
                    filename = f"{file.filename}_{time_stamp}_{len(filenames)+1}"
                file_path = os.path.join(SAVE_DIR, sub_directory, filename)
                file.save(file_path)
                filenames.append(filename)

        filename_cs = ",".join(filenames) if filenames else None
        # print(f"comma separated filenames: {filename_cs}")
        return filename_cs

    except Exception as e:
        print(f"Failed to save files: {e}")
        return None

    except Exception as e:
        print(f"Failed to save files: {e}")
        return None


def save_multi_request_files(request_files, sub_directory):
    filenames = []
    time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
    try:
        os.makedirs(os.path.join(SAVE_DIR, sub_directory), exist_ok=True)
        # request_file is werkzeug.datastructures.structures.ImmutableMultiDict
        for key in request_files:
            files = request_files.getlist(key)
            print(f"key: {key}, files: {files}")

            for file in files:
                if file.filename:
                    file.filename = secure_filename(file.filename)
                    filename_parts = file.filename.rsplit(".", 1)
                    if len(filename_parts) == 2:
                        original_filename, filename_extension = filename_parts
                        filename = f"{original_filename}_{time_stamp}_{len(filenames)+1}.{filename_extension}"
                    else:
                        filename = f"{file.filename}_{time_stamp}_{len(filenames)+1}"
                    file_path = os.path.join(
                        SAVE_DIR, sub_directory, filename
                    )
                    file.save(file_path)
                    filenames.append(filename)

        return ",".join(filenames) if filenames else None

    except Exception as e:
        print(f"Failed to save files: {e}")
        return None
