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
    """Save one Werkzeug file object under ``DATABASE/UPLOADS``.

    The filename is sanitized with ``secure_filename``; when
    ``date_time_directory`` is empty a timestamp
    ``_YYYYmmdd_HHMMSS.ffffff`` is inserted before the extension to
    avoid collisions between uploads of the same name.

    Preconditions: ``file`` is a ``werkzeug.FileStorage`` whose filename
    attribute may be mutated (sanitized) as a side effect.

    Args:
        file: The uploaded file object; ``None`` or an empty filename
            means nothing is written.
        sub_directory: Subdirectory of ``DATABASE/UPLOADS`` naming the
            workflow step (created on demand).
        date_time_directory: Optional date-like subdirectory passed by the
            caller; when set, the saved filename is returned prefixed
            with it and no timestamp is added.

    Returns:
        Filename relative to ``DATABASE/UPLOADS``, or ``None`` when there
        was nothing to save or the write failed (the failure is printed
        to stdout and swallowed).
    """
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
    """Save a list of Werkzeug file objects under ``DATABASE/UPLOADS``.

    Each filename is sanitized with ``secure_filename``; when
    ``date_time_directory`` is empty a shared timestamp plus a running
    index (``_YYYYmmdd_HHMMSS.ffffff_1``, ``..._2``, ...) is appended
    before the extension so all files saved by one call group together
    and never collide with earlier uploads.

    Preconditions: ``files`` is an iterable of ``werkzeug.FileStorage``
    objects; their ``filename`` attributes are mutated (sanitized) as a
    side effect.

    Args:
        files: The uploaded files; a falsy value (``None`` or empty list)
            saves nothing and returns ``None``. Files without a filename
            are silently skipped.
        sub_directory: Subdirectory of ``DATABASE/UPLOADS`` naming the
            workflow step (created on demand).
        date_time_directory: Optional date-like subdirectory; when set,
            saved names are returned prefixed with it and no
            timestamp/index is appended.

    Returns:
        Comma-separated string of saved filenames relative to
        ``DATABASE/UPLOADS`` (the format stored in the database), or
        ``None`` when no file was saved or a write failed (the failure is
        printed to stdout and swallowed). The comma-separated list is
        also printed to stdout before returning.
    """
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
    """Save every file in a ``request.files`` multi-dict under
    ``DATABASE/UPLOADS``.

    Iterates all form field keys of the Werkzeug ``ImmutableMultiDict``
    and saves every file stored under each key; naming matches
    :func:`save_multi_files` (sanitized names, a shared timestamp plus a
    running index inserted before the extension when
    ``date_time_directory`` is empty).

    Preconditions: ``request_files`` is an ``ImmutableMultiDict`` (e.g.
    ``request.files``); the ``filename`` attributes of its stored files
    are mutated (sanitized) as a side effect.

    Args:
        request_files: The uploaded-files mapping from the request.
        sub_directory: Subdirectory of ``DATABASE/UPLOADS`` naming the
            workflow step (created on demand).
        date_time_directory: Optional date-like subdirectory; when set,
            saved names are returned prefixed with it and no
            timestamp/index is appended.

    Returns:
        Comma-separated string of saved filenames relative to
        ``DATABASE/UPLOADS``, or ``None`` when nothing was saved or a
        write failed (the failure is printed to stdout and swallowed).
        Each form key and its files are printed to stdout while saving.
    """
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
