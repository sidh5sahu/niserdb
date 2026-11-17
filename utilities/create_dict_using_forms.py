"""
Request-dict builders for the workflow entry forms.

Each ``get_dict_*`` / ``*_form_data`` function turns one validated WTForms
object (or, for material receiving, the raw ``request.form`` mapping plus
``request.files``) into the plain dict consumed by the matching
``save_*_data_to_db`` function in ``utilities/save_dict_to_db.py``. The
routes in ``app.py`` call one builder per workflow step and then hand the
dict to the saver; builders perform no database writes themselves, but most
save uploaded files to disk under ``DATABASE/UPLOADS`` via
``utilities/save_files.py`` as a side effect.

Two families of builders exist: GUI builders whose select fields already
carry database primary keys, and ``*_cli`` builders whose form classes (the
``*CLI`` variants in ``forms.py``) submit part ids as plain strings. The CLI
builders resolve those strings to primary keys via the ``get_*_id`` helpers
and raise ``ValueError`` when a lookup fails.
"""

import re
import sys
import datetime
import sqlite3
from utilities.save_files import (
    save_single_file,
    save_multi_files,
    save_multi_request_files,
    SAVE_DIR,
)
from database_tables import (
    StationTable,
    JigTable,
    SensorTable,
    SkeletonTable,
    SensorGluingTable,
    SensorHVTailEncapsulationTable,
    HybridGluingTable,
    ModuleFinalTable,
)
from utilities.calculate_dew_point import calculate_dew_point

from flask import flash
from utilities.list_service import (
    fetch_array,
    fetch_tuples,
    filter_tuple_list,
    fetch_available_ids,
)

DB_PATH = "DATABASE/DB/nisers.db"


def get_env_conditions_arduino_yml(yml_file):
    """Extract environment readings from an Arduino YAML log file.

    Reads the first entry of a YAML file produced by the Arduino environment
    logger (saved earlier under ``SAVE_DIR/...`` by a ``*_form_data``
    builder) and formats its readings for the workflow dict.

    Args:
        yml_file: Filesystem path to the uploaded YAML log.

    Returns:
        tuple: ``(working_datetime, temperature, humidity, dewpoint)`` where
        ``working_datetime`` is parsed from the ``Timestamp`` key and
        reformatted as ``"%Y-%m-%dT%H:%M"``, and the three readings are the
        first record's ``temperature``, ``humidity`` and ``dewpoint`` values
        rounded to 2 decimal places.
    """
    import yaml

    with open(yml_file, "r") as file:
        data = yaml.safe_load(file)

    working_datetime = datetime.datetime.strptime(
        data[0]["Timestamp"], "%Y-%m-%d %H:%M:%S"
    ).strftime("%Y-%m-%dT%H:%M")
    humidity = round(float(data[0]["humidity"]), 2)
    temperature = round(float(data[0]["temperature"]), 2)
    dewpoint = round(float(data[0]["dewpoint"]), 2)
    return working_datetime, temperature, humidity, dewpoint


def get_add_station_form_data(form):
    """Build the station-insert dict from a validated ``AddStationForm``.

    Consumed by the ``/station_form`` route (``show_form`` in ``app.py``),
    which passes the result to ``save_station_to_db``.

    Side effect: saves the station image upload to
    ``DATABASE/UPLOADS/station_resources`` via ``save_single_file``; the
    saved filename becomes the ``files`` value (``None`` when the field is
    empty). ``working_datetime`` is ``None`` when ``station_created_at`` is
    unset.
    """
    return {
        "station_name": form.station_name.data,
        "files": save_single_file(
            form.station_img.data, sub_directory="station_resources"
        ),  # Station Image upload
        "comment": form.station_remarks.data,
        "working_datetime": (
            form.station_created_at.data.strftime("%Y-%m-%dT%H:%M")
            if form.station_created_at.data
            else None
        ),
        "station_location": form.station_location.data,
    }


def material_receiver_form_dict(form, request_files, existing_ids_map):
    """
    Build the dictionary expected by ``save_material_receiving_data_to_db``.
    This version also validates that every submitted material ID:
        1. Does not already exist in the database for the selected material.
        2. Is not duplicated within the same submission.
    If a violation is detected a ``ValueError`` is raised.
    """

    # -----------------------------------------------------------------
    # Common data (unchanged)
    # -----------------------------------------------------------------
    materials = {"material_type": None, "common_data": None, "material_data": None}
    materials["common_data"] = {
        "received_from": form.get("received_from", "Unknown"),
        "po_number": form.get("po_number", "Unknown"),
        "date": form.get("date", "Unknown"),
        "temperature": form.get("temperature", "Unknown"),
        "humidity": form.get("humidity", "Unknown"),
        "dew_point": calculate_dew_point(
            form.get("temperature", "Unknown"), form.get("humidity", "Unknown")
        ),
        "station_id": int(form.get("station_name", "Unknown")),
        "material_comment": form.get("material_comment", ""),
        "img_url": None,
        "files": save_multi_request_files(
            request_files, sub_directory="material_receiver_resources"
        ),
    }

    # -----------------------------------------------------------------
    # Material type (must be present)
    # -----------------------------------------------------------------
    material_type_list = form.getlist("material_type[]")
    if not material_type_list:
        raise ValueError("Material type not supplied – the hidden field is missing.")
    material_type = material_type_list[0]

    if material_type == "Other":
        raise ValueError("'Other' material type has been removed from the code base.")
    materials["material_type"] = material_type

    # -----------------------------------------------------------------
    # Normalise the raw ID list (comma/space/tab/newline separated)
    # -----------------------------------------------------------------
    raw_ids = form.get("material_ids_raw", "")
    # split on commas, any whitespace (space, tab, newline); drop empties
    material_ids = [
        part.strip() for part in re.split(r"[,\s]+", raw_ids) if part.strip()
    ]

    # -----------------------------------------------------------------
    # Validate uniqueness:
    #   * No duplicate inside the submitted list.
    #   * No duplicate against IDs already stored in the DB.
    # -----------------------------------------------------------------
    # 1) intra‑submission duplicates
    duplicate_in_submission = {
        mid for mid in material_ids if material_ids.count(mid) > 1
    }
    if duplicate_in_submission:
        raise ValueError(
            f"The following IDs appear more than once in the submitted list: "
            f"{', '.join(sorted(duplicate_in_submission))}"
        )

    # 2) against existing IDs in the DB
    existing_for_type = existing_ids_map.get(material_type, [])
    colliding_ids = {mid for mid in material_ids if mid in existing_for_type}
    if colliding_ids:
        raise ValueError(
            f"The following IDs already exist in the database for material "
            f"'{material_type}': {', '.join(sorted(colliding_ids))}"
        )

    # -----------------------------------------------------------------
    # Build the material‑specific payload
    # -----------------------------------------------------------------
    if material_type == "Glue":
        expiry = form.get("expiry_date")
        materials["material_data"] = {
            "material_ids": material_ids,
            "expiry_dates": [expiry] * len(material_ids),
        }
    elif material_type == "Bond Wire":
        expiry = form.get("expiry_date")
        materials["material_data"] = {
            "material_ids": material_ids,
            "expiry_dates": [expiry] * len(material_ids),
        }
    else:
        # All other material types need only the list of IDs
        materials["material_data"] = {"material_ids": material_ids}

    return materials


def get_dict_form_visual(form, filenames_cs, material_type):
    """Build the visual-inspection dict from one of the ``*VisualForm`` classes.

    Consumed by the ``/visual_inspection_data`` route; the resulting dict is
    passed to ``save_visual_data_to_db`` together with the material-specific
    model mapping from ``FORM_MAPPING_VISUAL_INSPECTION``.

    Args:
        form: One of the per-material visual inspection forms (e.g.
            ``SensorVisualForm``, ``FEHVisualForm``, ``SEHVisualForm``,
            ``MainBridgeVisualForm``, ``StumpBridgeVisualForm``) with
            ``material_id`` and ``station`` holding database primary keys.
        filenames_cs: Comma-separated string of filenames already saved by
            the caller under ``visual_inspection_resources``.
        material_type: Material type key selecting the form/model (e.g.
            ``"Sensor"``); stored verbatim as ``material_type``.

    Returns:
        dict: Keys ``material_type``, ``material_id`` (int PK),
        ``station`` (int PK), ``temp``, ``humidity``, ``dew_point``
        (computed from temp/humidity), ``working_datetime`` formatted as
        ``"%Y-%m-%dT%H:%M"``, ``files`` and ``comment``.
    """
    return {
        "material_type": material_type,
        "material_id": int(form.material_id.data),
        "station": int(form.station.data),
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": form.working_datetime.data.strftime("%Y-%m-%dT%H:%M"),
        "files": filenames_cs,
        "comment": form.comment.data,
    }


def get_dict_kapton_gluing_form(form):
    """Build the sensor-kapton-gluing dict from a validated ``KaptonGluing`` form.

    Consumed by the ``/add_data?workflow_name=Kapton Gluing`` branch with
    ``save_kapton_gluing_data`` as the saver. The success body is currently
    unreachable from the GUI (recorded wtforms bug on the raw-int
    ``cooling_point`` choices, root AGENTS.md §12).

    Side effect: saves uploaded images via ``save_multi_files`` to
    ``kapton_gluing_resources``. ``cooling_point`` and ``station`` are cast
    to ``int`` database keys.
    """
    filenames_cs = save_multi_files(
        form.files.data, sub_directory="kapton_gluing_resources"
    )
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": form.working_datetime.data.strftime("%Y-%m-%dT%H:%M"),
        "sensor_id": form.sensor_id.data,
        "sensor_position": form.sensor_position.data,
        "sensor_orientation": form.sensor_orientation.data,
        "cooling_point": int(form.cooling_point.data),
        "part_A_batch_no": form.part_A_batch_no.data,
        "part_B_batch_no": form.part_B_batch_no.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "kapton_long_strips": form.kapton_long_strips.data,
        "kapton_short_strips": form.kapton_short_strips.data,
        "jig_id": form.jig_id.data,
        "station_id": int(form.station.data),
        "files": filenames_cs,
        "comment": form.comment.data,
    }


def get_dict_sensor_hv_tail_bonding_form(form):
    """Build the HV-tail bonding dict from a ``SensorHVTailBondingForm``.

    Consumed by the ``/add_data?workflow_name=Sensor HV Tail Bonding``
    branch, which passes the result to ``save_sensor_hv_tail_bonding_data``.

    Side effect: saves uploaded images via ``save_multi_files`` to
    ``sensor_hv_tail_bonding_resources``. All part ids are the form's
    database keys, used verbatim.
    """
    filenames_cs = save_multi_files(
        form.files.data, sub_directory="sensor_hv_tail_bonding_resources"
    )
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": form.working_datetime.data.strftime("%Y-%m-%dT%H:%M"),
        "sensor_id": form.sensor_id.data,
        "jig_id": form.jig_id.data,
        "bond_wire_id": form.bond_wire_id.data,
        "wire_bonder_wedge_tool_id": form.wire_bonder_wedge_tool_id.data,
        "station_id": form.station_id.data,
        "comment": form.comment.data,
        "files": filenames_cs,
    }


def get_dict_sensor_hv_tail_encapsulation_form(form):
    """Build the HV-tail encapsulation dict from a ``SensorHVTailEncapsulationForm``.

    Consumed by the ``/add_data?workflow_name=Sensor HV Tail Encapsulation``
    branch, which passes the result to
    ``save_sensor_hv_tail_encapsulation_data``.

    Side effect: saves uploaded images via ``save_multi_files`` to
    ``sensor_hv_tail_encapsulation_resources``. Glue part ids and
    ``glue_prepared_at`` are taken from the form verbatim.
    """
    filenames_cs = save_multi_files(
        form.files.data, sub_directory="sensor_hv_tail_encapsulation_resources"
    )
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": form.working_datetime.data.strftime("%Y-%m-%dT%H:%M"),
        "sensor_id": form.sensor_id.data,
        "jig_id": form.jig_id.data,
        "glue_part_A_id": form.glue_part_A_id.data,
        "glue_part_B_id": form.glue_part_B_id.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "station_id": form.station_id.data,
        "comment": form.comment.data,
        "files": filenames_cs,
    }


def get_dict_hv_form(form):
    """Build the HV-isolation-test dict from a ``SensorKaptonHVIsolationTest`` form.

    Consumed by the ``/add_data?workflow_name=Sensor-Kapton HV Isolation
    Test`` branch with ``save_hv_data`` as the saver. All id fields are
    already database primary keys.

    Side effects: saves the HV CSV upload via ``save_single_file`` and any
    attached images via ``save_multi_files`` under ``hv_form_resources``;
    ``hv_csv`` is ``None`` when the CSV field is empty. ``station_id`` is
    cast to ``int``.
    """
    hv_csv_filename = save_single_file(
        form.hv_csv.data, sub_directory="hv_form_resources"
    )
    filenames_cs = save_multi_files(form.files.data, sub_directory="hv_form_resources")

    data_dict = {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": form.working_datetime.data.strftime("%Y-%m-%dT%H:%M"),
        "sensor_id": form.sensor_id.data,
        "station_id": int(form.station_id.data),
        "hv_csv": hv_csv_filename,  # CSV file upload
        "files": filenames_cs,  # Optional image upload
        "comment": form.comment.data,
    }
    return data_dict


def _get_available_sensor_choices():
    """Build the eligible-sensor lookup for CLI HV/IV id resolution.

    A sensor is eligible when it has a valid HV-tail encapsulation row but
    is not the top or bottom sensor of any module that already has a valid
    ModuleFinal row (those modules are considered completed). Reads only;
    performs no DB writes.

    Returns:
        dict: Maps ``sensor_id`` label (e.g. ``"SEHxxxx"``) to the matching
        ``SensorTable`` primary key for sensors that are valid and
        tail-encapsulated but not yet consumed by a finalised module.
    """
    tail_encapsulated_sensor_pks = fetch_array(
        SensorHVTailEncapsulationTable, "sensor_id", filters={"valid": True}
    )
    module_final_pks = fetch_array(
        ModuleFinalTable, "module_name", filters={"valid": True}
    )
    top_sensor_id = fetch_array(
        SensorGluingTable,
        "top_sensor_id",
        filters={"valid": True, "module_id__in": module_final_pks},
    )
    bottom_sensor_id = fetch_array(
        SensorGluingTable,
        "bottom_sensor_id",
        filters={"valid": True, "module_id__in": module_final_pks},
    )

    sensor_pks_selected = list(
        set(tail_encapsulated_sensor_pks) - set(top_sensor_id) - set(bottom_sensor_id)
    )

    choices = fetch_tuples(
        SensorTable,
        "sensor_id",
        filters={"id__in": sensor_pks_selected, "valid": True},
    )

    # pk, label = each tuple; skip the ("", "---") placeholder entry
    return {label: pk for pk, label in choices if pk != ""}


def get_sensor_id(sensor_id, editor):
    """Resolve a CLI-submitted sensor label to its ``SensorTable`` primary key.

    Accepts only the editors ``"sensor-kapton hv isolation test"`` and
    ``"sensor iv test"`` (case-insensitive); for any other editor name
    returns ``None`` after printing a diagnostic. The label must appear in
    the eligible lookup built by ``_get_available_sensor_choices``.

    Returns:
        int or None: Primary key of the sensor, or ``None`` when the editor
        is unknown or the label is not an eligible sensor.
    """
    editor = editor.lower()

    if editor not in ("sensor-kapton hv isolation test", "sensor iv test"):
        print("Something went wrong. Not the correct editor for this type of data, ig.")
        return None

    choice_lookup = _get_available_sensor_choices()

    if sensor_id in choice_lookup:
        return choice_lookup[sensor_id]
    return None


STATION_KEYWORD_BY_EDITOR = {
    "sensor-kapton hv isolation test": "probe_station",
    "sensor iv test": "probe_station",
    "skeleton test": "system_test",
    "noise test gipht": "system_test",
    "needle metrology": "mitutoyo",
}


def _get_available_station_choices(keyword):
    """Build a station-name lookup restricted to stations matching ``keyword``.

    Reads active, valid stations via ``fetch_tuples`` and keeps only those
    whose name contains ``keyword`` (substring match via
    ``filter_tuple_list``). No DB writes.

    Args:
        keyword: Substring a station name must contain, e.g.
            ``"probe_station"`` or ``"system_test"`` / ``"mitutoyo"`` from
            ``STATION_KEYWORD_BY_EDITOR``.

    Returns:
        dict: Maps matching station name to its ``StationTable`` primary
        key.
    """
    station_tuples = fetch_tuples(
        StationTable,
        "station_name",
        filters={"valid": True, "is_active": True},
    )

    filtered = filter_tuple_list(station_tuples, keyword)

    # pk, label = each tuple; skip the ("", "---") placeholder entry
    return {label: pk for pk, label in filtered if pk != ""}


def get_station_id(station_name, editor):
    """Resolve a CLI-submitted station name to its ``StationTable`` primary key.

    The editor name (case-insensitive) selects a station keyword via
    ``STATION_KEYWORD_BY_EDITOR``; an unknown editor prints a diagnostic
    and yields ``None``. The station must appear in the filtered lookup
    built by ``_get_available_station_choices``.

    Returns:
        int or None: Primary key of the matched station, or ``None`` when
        the editor is unknown or no active station of that name matches the
        editor's keyword.
    """
    editor = editor.lower()

    keyword = STATION_KEYWORD_BY_EDITOR.get(editor)
    if keyword is None:
        print("Something went wrong. Not the correct editor for this type of data, ig.")
        return None

    choice_lookup = _get_available_station_choices(keyword)

    if station_name in choice_lookup:
        return choice_lookup[station_name]
    return None


def get_dict_hv_form_cli(form):
    """Build the HV-test dict from a ``SensorKaptonHVIsolationTestCLI`` form.

    CLI variant of ``get_dict_hv_form``: the ``*CLI`` form class submits the
    sensor label and station name as plain strings, which are resolved to
    database primary keys here. Consumed by the ``/CLI_HV_form`` route
    (``CLI_HV_form`` in ``app.py``) with ``save_hv_data`` as the saver.

    Side effects: saves the HV CSV upload and any attached images under
    ``hv_form_resources`` even if the subsequent id resolution fails.

    Raises:
        ValueError: If the sensor label or station name fails lookup; the
            failing field names are joined into the message.
    """
    hv_csv_filename = save_single_file(
        form.hv_csv.data, sub_directory="hv_form_resources"
    )
    filenames_cs = save_multi_files(form.files.data, sub_directory="hv_form_resources")
    try:
        sensor_db_id = get_sensor_id(
            form.sensor_id.data, "sensor-kapton hv isolation test"
        )
        station_db_id = get_station_id(
            form.station_id.data, "sensor-kapton hv isolation test"
        )

        errors = [
            name
            for name, val in (
                ("sensor_id", sensor_db_id),
                ("station_id", station_db_id),
            )
            if val is None
        ]
        if errors:
            raise ValueError(f"Invalid {' and '.join(errors)}")
    except ValueError as e:
        print(e)
        raise

    data_dict = {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": form.working_datetime.data.strftime("%Y-%m-%dT%H:%M"),
        "sensor_id": sensor_db_id,
        "station_id": station_db_id,
        "hv_csv": hv_csv_filename,
        "files": filenames_cs,
        "comment": form.comment.data,
    }
    return data_dict


def get_dict_iv_form(form):
    """Build the IV-test dict from a ``SensorIVTest`` form.

    Consumed by the ``/add_data?workflow_name=Sensor IV Test`` branch with
    ``save_iv_data`` as the saver. Id fields already hold database primary
    keys.

    Side effects: saves the IV CSV upload via ``save_single_file`` and any
    images via ``save_multi_files`` under ``iv_form_resources``;
    ``station`` is cast to ``int``.
    """
    iv_csv_filename = save_single_file(
        form.iv_csv.data, sub_directory="iv_form_resources"
    )
    filenames_cs = save_multi_files(form.files.data, sub_directory="iv_form_resources")
    data_dict = {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": form.working_datetime.data.strftime("%Y-%m-%dT%H:%M"),
        "sensor_id": form.sensor_id.data,
        "station_id": int(form.station_id.data),
        "iv_csv": iv_csv_filename,  # CSV file upload
        "files": filenames_cs,
        "comment": form.comment.data,
    }
    return data_dict


def get_dict_iv_form_cli(form):
    """Build the IV-test dict from a ``SensorIVTestCLI`` form.

    CLI variant of ``get_dict_iv_form``: resolves the string sensor label
    and station name via ``get_sensor_id`` / ``get_station_id`` (editor
    ``"sensor iv test"``). Consumed by the ``/CLI_IV_form`` route with
    ``save_iv_data`` as the saver.

    Side effects: saves the IV CSV upload and any images under
    ``iv_form_resources`` even if id resolution fails.

    Raises:
        ValueError: If the sensor label or station name fails lookup.
    """
    iv_csv_filename = save_single_file(
        form.iv_csv.data, sub_directory="iv_form_resources"
    )
    filenames_cs = save_multi_files(form.files.data, sub_directory="iv_form_resources")
    try:
        sensor_db_id = get_sensor_id(form.sensor_id.data, "sensor iv test")
        station_db_id = get_station_id(form.station_id.data, "sensor iv test")

        errors = [
            name
            for name, val in (
                ("sensor_id", sensor_db_id),
                ("station_id", station_db_id),
            )
            if val is None
        ]
        if errors:
            raise ValueError(f"Invalid {' and '.join(errors)}")

    except ValueError as e:
        print(e)
        raise

    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": form.working_datetime.data.strftime("%Y-%m-%dT%H:%M"),
        "sensor_id": sensor_db_id,
        "station_id": station_db_id,
        "iv_csv": iv_csv_filename,
        "files": filenames_cs,
        "comment": form.comment.data,
    }


def get_dict_sensor_gluing_form(form, exsiting_modules=[]):
    """Validate and build the sensor-gluing dict from a ``SensorGluing`` form.

    Consumed by the ``/add_data?workflow_name=Sensor Gluing`` branch with
    ``save_sensor_gluing`` as the saver.

    Validation (each failure appends to the offending field's ``errors``
    list and returns ``None``): the module id must match
    ``2S_18_<5|6>_NIS-1XXXX``; left/right main bridge ids must differ; the
    cooling point must equal the digit embedded in the module name; the
    stump bridge GB id must be empty for cooling point 5 and non-empty (and
    not ``'0'``) for cooling point 6; and the module must not appear in
    ``exsiting_modules``.

    Args:
        form: Validated ``SensorGluing`` form instance.
        exsiting_modules: Module ids already present in the DB; a matching
            submission is rejected.

    Returns:
        dict or None: The workflow dict for ``save_sensor_gluing``, with
        uploaded files saved under ``sensor_gluing_resources`` as a side
        effect, or ``None`` on any validation failure.
    """
    module_id = form.module_id.data

    is_valid_module_id = bool(re.match(r"^2S_18_[56]_NIS-1\d{4}$", module_id))
    cooling_point_in_module_name = module_id.split("_")[2]

    if not is_valid_module_id:
        form.module_id.errors.append(
            f"Invalid id format. It should be of type 2S_18_C_NIS-1XXXX. While currently id is {module_id}. C is 5 or 6"
        )
        return None

    if form.main_bridge_L_id.data == form.main_bridge_R_id.data:
        form.main_bridge_L_id.errors.append(
            "Main bridge left and right ids should be different."
        )
        return None

    if form.cooling_point.data != cooling_point_in_module_name:
        form.module_id.errors.append(
            f"Cooling point in module name should be same as cooling point entry below."
        )
        form.cooling_point.errors.append(
            "Cooling point should be same as cooling point in module name."
        )
        return None

    if form.cooling_point.data == "5":
        if form.stump_bridge_gb_id.data:
            form.stump_bridge_gb_id.errors.append(
                "Stump bridge gb id should be empty when cooling point is 5."
            )
            return None

    if form.cooling_point.data == "6":
        if not form.stump_bridge_gb_id.data:
            form.stump_bridge_gb_id.errors.append(
                "Stump bridge gb id should not be empty when cooling point is 6."
            )
            return None
        elif form.stump_bridge_gb_id.data == "0":
            form.stump_bridge_gb_id.errors.append(
                "Stump bridge gb id should not be empty when cooling point is 6."
            )
            return None

    if module_id in exsiting_modules:
        form.module_id.errors.append("This module id already exists.")
        return None

    filenames_cs = save_multi_files(
        form.multi_file.data, sub_directory="sensor_gluing_resources"
    )
    data_dict = {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "module_id": module_id,
        "top_sensor_id": form.top_sensor_id.data,
        "bottom_sensor_id": form.bottom_sensor_id.data,
        "main_bridge_L_id": form.main_bridge_L_id.data,
        "main_bridge_R_id": form.main_bridge_R_id.data,
        "stump_bridge_seh_id": form.stump_bridge_seh_id.data,
        "stump_bridge_gb_id": form.stump_bridge_gb_id.data,
        "module_spacing": form.module_spacing.data,
        "cooling_point": int(form.cooling_point.data),
        "jig_id": form.jig_id.data,
        "module_carrier_id": form.module_carrier_id.data,
        "station_id": int(form.station_id.data),
        "part_A_batch_no": form.part_A_batch_no.data,
        "part_B_batch_no": form.part_B_batch_no.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "files": filenames_cs,
        "comment": form.comment.data,
    }
    return data_dict


def get_dict_needle_metrology(form):
    """Build the needle-metrology dict from a ``NeedleMetrologyForm``.

    Consumed by the ``/add_data?workflow_name=Needle Metrology`` branch
    with ``save_needle_data`` as the saver. All ids are database primary
    keys; ``working_datetime`` is ``None`` when the form field is unset.

    Side effects: saves the top/bottom CSV uploads via ``save_single_file``
    and any image attachments via ``save_multi_files`` under
    ``needle_metrology_resources``.
    """
    data_dict = {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "module_id": form.module_id.data,
        "station_id": int(form.station_id.data),
        "jig_id": form.jig_id.data,
        "delta_x": form.delta_x.data,
        "delta_y": form.delta_y.data,
        "rotation": form.rotation.data,
        "top_csv_file": save_single_file(
            form.top_csv_file.data, sub_directory="needle_metrology_resources"
        ),
        "bottom_csv_file": save_single_file(
            form.bottom_csv_file.data, sub_directory="needle_metrology_resources"
        ),
        "files": save_multi_files(
            form.files.data, sub_directory="needle_metrology_resources"
        ),
        "comment": form.comment.data,
    }
    return data_dict


MODULE_ID_MODEL_BY_EDITOR = {
    "noise test gipht": HybridGluingTable,
    "needle metrology": SensorGluingTable,
}


def get_module_id(module_id, editor):
    """Resolve a CLI-submitted module id to the matching workflow-table key.

    The editor name (case-insensitive) picks the source model via
    ``MODULE_ID_MODEL_BY_EDITOR``: ``"needle metrology"`` looks up
    ``SensorGluingTable`` rows, ``"noise test gipht"`` looks up
    ``HybridGluingTable`` rows. Only valid, unused (not consumed) rows are
    candidates, matched by ``module_id`` label. On a miss the message is
    also surfaced to the UI with ``flash``.

    Returns:
        int or None: Primary key of the matching row, or ``None`` when the
        editor is unknown or the module id is not a valid unused row.
    """
    editor = editor.lower()

    model = MODULE_ID_MODEL_BY_EDITOR.get(editor)
    if model is None:
        print("Something went wrong. Not the correct editor for this type of data, ig.")
        return None

    choices = fetch_tuples(
        model,
        "module_id",
        filters={"valid": True, "used": False},
    )

    choice_lookup = {label: pk for pk, label in choices if pk != ""}

    if module_id in choice_lookup:
        return choice_lookup[module_id]

    print("The module_id is invalid for this table.")
    flash("The module_id is invalid for this table")
    return None


JIG_KEYWORD_BY_EDITOR = {
    "needle metrology": "nmf",
}


def get_jig_id(jig_id, editor):
    """Resolve a CLI-submitted jig name to its ``JigTable`` primary key.

    The editor name (case-insensitive) selects a name keyword via
    ``JIG_KEYWORD_BY_EDITOR`` (currently only ``"needle metrology"`` ->
    ``"nmf"``); unknown editors yield ``None`` after printing a diagnostic.
    Candidates are valid, unused jigs whose name contains the keyword
    (``filter_tuple_list``). On a miss the message is also surfaced to the
    UI with ``flash``.

    Returns:
        int or None: Primary key of the matching jig, or ``None`` when the
        editor is unknown or the jig name is not a valid unused match.
    """

    editor = editor.lower()

    keyword = JIG_KEYWORD_BY_EDITOR.get(editor)
    if keyword is None:
        print("Something went wrong. Not the correct editor for this type of data, ig.")
        return None

    choices = fetch_tuples(JigTable, "name", filters={"valid": True, "used": False})
    filtered = filter_tuple_list(choices, keyword)

    choice_lookup = {label: pk for pk, label in filtered if pk != ""}

    if jig_id in choice_lookup:
        return choice_lookup[jig_id]

    print("The jig_id is invalid for this table.")
    flash("The jig_id is invalid for this table")
    return None


def get_dict_needle_metrology_cli(form):
    """Build the needle-metrology dict from a ``NeedleMetrologyFormCLI`` form.

    CLI variant of ``get_dict_needle_metrology``: resolves the string
    module id, station name and jig name to primary keys via
    ``get_module_id``, ``get_station_id`` and ``get_jig_id`` (editor
    ``"needle metrology"``). Consumed by the ``/CLI_Needle_Metrology``
    route (``CLI_needle_metrology_form`` in ``app.py``) with
    ``save_needle_data`` as the saver.

    Side effects: saves the top/bottom CSV and image uploads under
    ``needle_metrology_resources``. Note that each upload is saved twice
    (once into locals before the id lookups, once again when building the
    returned dict), so the files are written twice and the dict holds the
    filenames from the second save, not the locals.

    Raises:
        ValueError: If any of module id, station name or jig name fails
            lookup; the failing field names are joined into the message.
    """

    top_csv_file = (
        save_single_file(
            form.top_csv_file.data, sub_directory="needle_metrology_resources"
        ),
    )
    bottom_csv_file = (
        save_single_file(
            form.bottom_csv_file.data, sub_directory="needle_metrology_resources"
        ),
    )
    files = save_multi_files(
        form.files.data, sub_directory="needle_metrology_resources"
    )
    try:
        module_db_id = get_module_id(form.module_id.data, "needle metrology")
        station_db_id = get_station_id(form.station_id.data, "needle metrology")
        jig_db_id = get_jig_id(form.jig_id.data, "needle metrology")

        errors = [
            name
            for name, val in (
                ("module_id", module_db_id),
                ("station_id", station_db_id),
                ("jig_id", jig_db_id),
            )
            if val is None
        ]
        if errors:
            raise ValueError(f"Invalid {' and '.join(errors)}")

    except ValueError as e:
        print(e)
        raise
    data_dict = {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "module_id": module_db_id,
        "station_id": station_db_id,
        "jig_id": jig_db_id,
        "delta_x": form.delta_x.data,
        "delta_y": form.delta_y.data,
        "rotation": form.rotation.data,
        "top_csv_file": save_single_file(
            form.top_csv_file.data, sub_directory="needle_metrology_resources"
        ),
        "bottom_csv_file": save_single_file(
            form.bottom_csv_file.data, sub_directory="needle_metrology_resources"
        ),
        "files": save_multi_files(
            form.files.data, sub_directory="needle_metrology_resources"
        ),
        "comment": form.comment.data,
    }
    return data_dict


def get_skeleton_form_data(form):
    """Build the skeleton-preparation dict from a ``SkeletonForm``.

    Consumed by the ``/add_data?workflow_name=Skeleton Preparation``
    branch with ``save_skeleton_data`` as the saver.

    The composite ``skeleton_id`` is derived from the selected parts:
    ground-balancer label + ``_FEHR`` + last 3 chars of the right FEH
    label + ``_FEHL`` + last 3 chars of the left FEH label.

    Side effects: saves attached images via ``save_multi_files`` under
    ``skeleton_test_resources``. All part ids are database primary keys;
    ``working_datetime`` is ``None`` when the form field is unset.
    """
    skeleton_id = (
        dict(form.ground_balancer_id.choices)[int(form.ground_balancer_id.data)]
        + "_FEHR"
        + dict(form.feh_R_id.choices)[int(form.feh_R_id.data)][-3:]
        + "_FEHL"
        + dict(form.feh_L_id.choices)[int(form.feh_L_id.data)][-3:]
    )
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "skeleton_id": skeleton_id,
        "feh_L_id": form.feh_L_id.data,
        "feh_R_id": form.feh_R_id.data,
        "seh_id": form.seh_id.data,
        "vtrx_id": form.vtrx_id.data,
        "ground_balancer_id": form.ground_balancer_id.data,
        "carrier_id": form.carrier_id.data,
        "bending_tool_seh_id": form.bending_tool_seh_id.data,
        "bending_tool_gb_id": form.bending_tool_gb_id.data,
        "files": save_multi_files(
            form.files.data, sub_directory="skeleton_test_resources"
        ),
        "comment": form.comment.data,
    }


def get_skeleton_id(skeleton_id):
    """Resolve a CLI-submitted skeleton id to its ``SkeletonTable`` key.

    Candidates are valid skeletons that are not yet referenced by any valid
    HybridGluing row (via ``fetch_available_ids``) and whose status is not
    ``"Disassemble"``. Unlike the other ``get_*_id`` helpers there is no
    editor filter and no flash/print on a miss.

    Returns:
        int or None: Primary key of the matching skeleton row, or ``None``
        when the id is not an available (unused, non-disassembled, valid)
        skeleton.
    """
    skeleton_ids = fetch_available_ids(
        SkeletonTable,
        "id",
        HybridGluingTable,
        "skeleton_id",
        source_filters={"valid": True},
        used_filters={"valid": True},
    )

    choices = fetch_tuples(
        SkeletonTable,
        "skeleton_id",
        filters={
            "id__in": skeleton_ids,
            "valid": True,
            "status__not_in": ["Disassemble"],
        },
    )

    choice_lookup = {label: pk for pk, label in choices if pk != ""}

    if skeleton_id in choice_lookup:
        return choice_lookup[skeleton_id]

    return None


def get_skeleton_test_form_data_cli(form):
    """Build the skeleton-test dict from a ``SkeletonTestFormCLI`` form.

    CLI variant of ``get_skeleton_test_form_data``: resolves the string
    skeleton id and station name via ``get_skeleton_id`` and
    ``get_station_id`` (editor ``"skeleton test"``). Consumed by the
    ``/CLI_skeleton_test_form`` route (``CLI_Skeleton_test_form`` in
    ``app.py``) with ``save_skeleton_test_data`` as the saver.

    Environment ``(temp, humidity, dew_point, working_datetime)`` values
    are read from the uploaded Arduino YAML log via
    ``get_env_conditions_arduino_yml`` instead of form fields.

    Side effects: saves the Arduino YAML, LV YAML, ROOT file and image
    uploads under ``skeleton_test_resources``.

    Raises:
        ValueError: If the skeleton id or station name fails lookup; the
            failing field names are joined into the message.
    """
    arduino_yml_file_path = save_single_file(
        form.arduino_yml_file.data, sub_directory="skeleton_test_resources"
    )
    working_datetime, temperature, humidity, dew_point = get_env_conditions_arduino_yml(
        f"{SAVE_DIR}/skeleton_test_resources/{arduino_yml_file_path}"
    )
    try:
        skeleton_id = get_skeleton_id(form.skeleton_id.data)
        station_id = get_station_id(form.station_id.data, "skeleton test")
        errors = [
            name
            for name, val in (
                ("skeleton_id", skeleton_id),
                ("station_id", station_id),
            )
            if val is None
        ]
        if errors:
            raise ValueError(f"Invalid {' and '.join(errors)}")
    except ValueError as e:
        print(e)
        raise

    return {
        "temp": temperature,
        "humidity": humidity,
        "dew_point": dew_point,
        "working_datetime": working_datetime,
        "skeleton_id": skeleton_id,
        "station_id": station_id,
        "gipht_version": form.gipht_version.data,
        "arduino_yml_file": arduino_yml_file_path,
        "lv_yml_file": save_single_file(
            form.lv_yml_file.data, sub_directory="skeleton_test_resources"
        ),
        "root_file": save_single_file(
            form.root_file.data, sub_directory="skeleton_test_resources"
        ),
        "files": save_multi_files(
            form.files.data, sub_directory="skeleton_test_resources"
        ),
        "comment": form.comment.data,
    }


def get_skeleton_test_form_data(form):
    """Build the skeleton-test dict from a ``SkeletonTestForm``.

    Consumed by the ``/add_data?workflow_name=Skeleton Test`` branch with
    ``save_skeleton_test_data`` as the saver. Id fields are database
    primary keys. Environment ``(temp, humidity, dew_point,
    working_datetime)`` values are read from the uploaded Arduino YAML
    log via ``get_env_conditions_arduino_yml`` instead of form fields.

    Side effects: saves the Arduino YAML, LV YAML, ROOT file and image
    uploads under ``skeleton_test_resources``.
    """
    arduino_yml_file_path = save_single_file(
        form.arduino_yml_file.data, sub_directory="skeleton_test_resources"
    )
    working_datetime, temperature, humidity, dew_point = get_env_conditions_arduino_yml(
        f"{SAVE_DIR}/skeleton_test_resources/{arduino_yml_file_path}"
    )
    return {
        "temp": temperature,
        "humidity": humidity,
        "dew_point": dew_point,
        "working_datetime": working_datetime,
        "skeleton_id": form.skeleton_id.data,
        "station_id": int(form.station_id.data),
        "gipht_version": form.gipht_version.data,
        "arduino_yml_file": arduino_yml_file_path,
        "lv_yml_file": save_single_file(
            form.lv_yml_file.data, sub_directory="skeleton_test_resources"
        ),
        "root_file": save_single_file(
            form.root_file.data, sub_directory="skeleton_test_resources"
        ),
        "files": save_multi_files(
            form.files.data, sub_directory="skeleton_test_resources"
        ),
        "comment": form.comment.data,
    }


def get_hybrid_gluing_form_data(form):
    """Build the hybrid-gluing dict from a ``HybridGluingForm``.

    Consumed by the ``/add_data?workflow_name=Hybrid Gluing`` branch with
    ``save_hybrid_gluing_data`` as the saver. ``module_id`` holds the
    sensor-gluing row label resolved from the form's ``module_id`` choice,
    while ``sensor_gluing_id`` stores the selected primary key itself.

    Side effects: saves attached images via ``save_multi_files`` under
    ``hybrid_gluing_resources``. ``working_datetime`` is ``None`` when the
    form field is unset.
    """
    filenames_cs = save_multi_files(
        form.files.data, sub_directory="hybrid_gluing_resources"
    )
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "module_id": dict(form.module_id.choices)[int(form.module_id.data)],
        "sensor_gluing_id": form.module_id.data,
        "skeleton_id": form.skeleton_id.data,
        "part_A_batch_no": form.part_A_batch_no.data,
        "part_B_batch_no": form.part_B_batch_no.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "station_id": int(form.station_id.data),
        "jig_id": form.jig_id.data,
        "files": filenames_cs,
        "comment": form.comment.data,
    }


def get_module_encapsulation_form_data(form):
    """Build the module-encapsulation dict from a ``ModuleEncapsulationForm``.

    Consumed by the ``/add_data?workflow_name=Module Encapsulation``
    branch with ``save_module_encapsulation_data`` as the saver. The
    ``hybrid_gluing_id`` is the primary key of the hybrid-gluing row being
    encapsulated. ``working_datetime`` is ``None`` when the form field is
    unset.

    Side effects: saves attached images via ``save_multi_files`` under
    ``module_encapsulation_resources``.
    """
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "hybrid_gluing_id": form.hybrid_gluing_id.data,
        "glue_part_A_id": form.glue_part_A_id.data,
        "glue_part_B_id": form.glue_part_B_id.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "encapsulation_side": form.encapsulation_side.data,
        "jig_id": form.jig_id.data,
        "station_id": form.station_id.data,
        "files": save_multi_files(
            form.files.data, sub_directory="module_encapsulation_resources"
        ),
        "comment": form.comment.data,
    }


def get_module_encapsulation_glue_height_test_form_data(form):
    """Build the encapsulation glue-height-test dict from a ``ModuleEncapsulationGlueHeightTestForm``.

    Consumed by the ``/add_data?workflow_name=Module Encapsulation Glue
    Height Test`` branch with
    ``save_module_encapsulation_glue_height_test_data`` as the saver.
    ``test_passed`` is derived here as ``height_test == "Below 1000µm"``.
    ``working_datetime`` is ``None`` when the form field is unset.

    Side effects: saves attached images via ``save_multi_files`` under
    ``module_encapsulation_glue_height_test_resources``.
    """
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "module_encapsulation_id": form.module_encapsulation_id.data,
        "test_side": form.test_side.data,
        "height_test": form.height_test.data,
        "test_passed": (form.height_test.data == "Below 1000µm"),
        "jig_id": form.jig_id.data,
        "files": save_multi_files(
            form.files.data,
            sub_directory="module_encapsulation_glue_height_test_resources",
        ),
        "comment": form.comment.data,
    }


def get_pull_test_form_data(form):
    """Build the pull-test dict from a ``PullTestForm``.

    Consumed by the ``/add_data?workflow_name=Pull Test`` branch with
    ``save_pull_test_data`` as the saver. The ``hybrid_gluing_id`` is the
    primary key of the hybrid-gluing row whose bonds were tested;
    ``quadrant`` identifies which module quadrant the excel file covers.
    ``working_datetime`` is ``None`` when the form field is unset.

    Side effects: saves the excel upload via ``save_single_file`` and any
    images via ``save_multi_files`` under ``pull_test_resources``.
    """
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "hybrid_gluing_id": form.hybrid_gluing_id.data,
        "station_id": form.station_id.data,
        "jig_id": form.jig_id.data,
        "quadrant": form.quadrant.data,
        "excel_file": save_single_file(
            form.excel_file.data, sub_directory="pull_test_resources"
        ),
        "files": save_multi_files(form.files.data, sub_directory="pull_test_resources"),
        "comment": form.comment.data,
    }


def get_sensor_hv_tail_pull_test_form_data(form):
    """Build the HV-tail pull-test dict from a ``SensorHVTailPullTestForm``.

    Consumed by the ``/add_data?workflow_name=Sensor HV Tail Pull Test``
    branch with ``save_sensor_hv_tail_pull_test_data`` as the saver.
    ``working_datetime`` is ``None`` when the form field is unset.

    Side effects: saves the multi-file image uploads and the excel upload
    under ``sensor_hv_tail_pull_test_resources``.
    """
    filenames_cs = save_multi_files(
        form.multi_file.data, sub_directory="sensor_hv_tail_pull_test_resources"
    )
    excel_file = save_single_file(
        form.excel_file.data, sub_directory="sensor_hv_tail_pull_test_resources"
    )

    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "sensor_id": form.sensor_id.data,
        "station_id": form.station_id.data,
        "jig_id": form.jig_id.data,
        "excel_file": excel_file,
        "files": filenames_cs,
        "comment": form.comment.data,
    }


def get_noise_test_Gipht_form_data(form):
    """Build the noise-test dict from a ``NoiseTestGiphtForm``.

    Consumed by the ``/add_data?workflow_name=Noise Test Gipht`` branch
    with ``save_noise_Gipht_data`` as the saver. The ``hybrid_gluing_id``
    is the primary key of the hybrid-gluing row under test. Environment
    ``(temp, humidity, dew_point, working_datetime)`` values are read from
    the uploaded Arduino YAML log via ``get_env_conditions_arduino_yml``
    instead of form fields.

    Side effects: saves the Arduino/LV/HV/IV YAML, ROOT and image uploads
    under ``noise_test_resources``.
    """
    arduino_yml_file_path = save_single_file(
        form.arduino_yml_file.data, sub_directory="noise_test_resources"
    )
    working_datetime, temperature, humidity, dew_point = get_env_conditions_arduino_yml(
        f"{SAVE_DIR}/noise_test_resources/{arduino_yml_file_path}"
    )
    return {
        "temp": temperature,
        "humidity": humidity,
        "dew_point": dew_point,
        "working_datetime": working_datetime,
        "hybrid_gluing_id": form.hybrid_gluing_id.data,
        "station_id": int(form.station_id.data),
        "gipht_version": form.gipht_version.data,
        "run_type": form.run_type.data,
        "test_type": form.test_type.data,
        "test_path": form.test_path.data,
        "arduino_yml_file": arduino_yml_file_path,
        "lv_yml_file": save_single_file(
            form.lv_yml_file.data, sub_directory="noise_test_resources"
        ),
        "hv_yml_file": save_single_file(
            form.hv_yml_file.data, sub_directory="noise_test_resources"
        ),
        "iv_yml_file": save_single_file(
            form.iv_yml_file.data, sub_directory="noise_test_resources"
        ),
        "root_file": save_single_file(
            form.root_file.data, sub_directory="noise_test_resources"
        ),
        "files": save_multi_files(
            form.files.data, sub_directory="noise_test_resources"
        ),
        "comment": form.comment.data,
    }


def get_hybrid_gluing_module_id(module_id):
    """Look up the unique valid HybridGluing row for a module id via raw SQL.

    Unlike the other lookup helpers this reads ``DATABASE/DB/nisers.db``
    directly through ``sqlite3`` (not the ORM). Used by
    ``get_noise_test_Gipht_form_data_cli`` to resolve the CLI-submitted
    module id.

    Args:
        module_id: Module id label (e.g. ``"2S_18_5_NIS-10123"``) to match
            against ``HybridGluingTable.module_id`` where ``valid`` is true.

    Returns:
        int: Primary key (``id``) of the single matching row.

    Raises:
        ValueError: If no row matches (``"No module found for ..."``) or
            more than one valid row matches (``"Multiple modules found
            for ..."``). The connection and cursor are always closed on
            exit.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            SELECT id from HybridGluingTable
            where module_id= ?
            and valid= True;
            """,
            (module_id,),
        )

        row = cursor.fetchall()

        if row is None:
            return None

        if len(row) == 0:
            print(f"No module found for {module_id}")
            raise ValueError(f"No module found for {module_id}")

        elif len(row) > 1:
            print(f"Multiple modules found for {module_id}")
            raise ValueError(f"Multiple modules found for {module_id}")

        return row[0][0]
    finally:
        cursor.close()
        conn.close()


NOISE_TEST_GIPHT_RUN_TYPES = [
    "",
    "inc_mod_bonded",
    "inc_mod_final",
    "inc_mod_finalCold",
    "mod_bonded",
    "mod_final",
    "mod_finalCold",
]

NOISE_TEST_GIPHT_TEST_TYPES = [
    "",
    "2SquickTest",
    "2SfullTest",
    "IVonly",
    "2SquickTest-noIV",
    "2SfullTest-noIV",
    "physics2s",
    "2Secv",
    "ChipToCICecv",
    "commonNoise2S",
    "cbcpulseshape",
    "noiseOT",
    "vtrxoff",
    "vtrxLightYield",
    "OTCICtoLpGBTecv",
    "OTRegisterTester",
    "OTalignLpGBTinputs",
    "OTalignBoardDataWord",
    "OTverifyBoardDataWord",
    "OTalignStubPackage",
    "alignment",
    "patternChecker",
    "testCICbypass",
    "injectionDelayOptimization",
    "measureOccupancy",
    "injectionOccupancyScan",
    "calibration",
    "calibrationandkira",
    "calibrationandpdenoiseandkira",
    "pedenoise",
    "calibrationandpdenoise",
    "adccalibrationandpdenoise",
    "calibrationexample",
    "otlatency",
    "exttriggerotlatency",
    "alignLpGBTinputsForBypass",
    "bert",
    "eyeOpening",
]


def validate_run_type(run_type):
    """Return the noise-test run type when it is a known non-empty value.

    The allowed literals are listed in ``NOISE_TEST_GIPHT_RUN_TYPES``
    (module build stages such as ``"mod_bonded"`` or ``"mod_finalCold"``).

    Returns:
        str or None: ``run_type`` unchanged when it is in the list and not
        ``""``; otherwise ``None`` (the empty string means "no run type"
        and also yields ``None``).
    """
    if run_type in NOISE_TEST_GIPHT_RUN_TYPES and run_type != "":
        return run_type
    return None


def validate_test_type(test_type):
    """Return the noise-test test type when it is a known non-empty value.

    The allowed literals are listed in ``NOISE_TEST_GIPHT_TEST_TYPES``
    (GIPHT test names such as ``"2SquickTest"`` or ``"physics2s"``).

    Returns:
        str or None: ``test_type`` unchanged when it is in the list and
        not ``""``; otherwise ``None`` (the empty string means "no test
        type" and also yields ``None``).
    """
    if test_type in NOISE_TEST_GIPHT_TEST_TYPES and test_type != "":
        return test_type
    return None


def get_noise_test_Gipht_form_data_cli(form):
    """Build the noise-test dict from a ``NoiseTestGiphtFormCLI`` form.

    CLI variant of ``get_noise_test_Gipht_form_data``: resolves the string
    module id to the unique valid HybridGluing row via
    ``get_hybrid_gluing_module_id``, the station name via
    ``get_station_id`` (editor ``"noise test gipht"``), and validates the
    run/test types via ``validate_run_type`` / ``validate_test_type``.
    Consumed by the ``/CLI_Noise_test_form`` route (``CLI_Noise_test_form``
    in ``app.py``) with ``save_noise_Gipht_data`` as the saver. The
    returned dict keeps the raw ``run_type``/``test_type`` strings, not the
    validated values.

    Side effects: saves the Arduino/LV/HV/IV YAML, ROOT and image uploads
    under ``noise_test_resources`` before the id lookups.

    Raises:
        ValueError: If the module id, station, run type or test type fails
            lookup/validation; the failing field names are joined into
            the message.
    """
    arduino_yml_file_path = save_single_file(
        form.arduino_yml_file.data, sub_directory="noise_test_resources"
    )
    working_datetime, temperature, humidity, dew_point = get_env_conditions_arduino_yml(
        f"{SAVE_DIR}/noise_test_resources/{arduino_yml_file_path}"
    )
    try:
        hybrid_gluing_db_id = get_hybrid_gluing_module_id(form.hybrid_gluing_id.data)
        station_db_id = get_station_id(form.station_id.data, "noise test gipht")
        run_type = validate_run_type(form.run_type.data)
        test_type = validate_test_type(form.test_type.data)
        errors = [
            name
            for name, val in (
                ("hybrid_gluing_id", hybrid_gluing_db_id),
                ("station_id", station_db_id),
                ("run_type", run_type),
                ("test_type", test_type),
            )
            if val is None
        ]
        if errors:
            raise ValueError(f"Invalid {' and '.join(errors)}")
    except ValueError as e:
        print(e)
        raise
    return {
        "temp": temperature,
        "humidity": humidity,
        "dew_point": dew_point,
        "working_datetime": working_datetime,
        "hybrid_gluing_id": hybrid_gluing_db_id,
        "station_id": station_db_id,
        "gipht_version": form.gipht_version.data,
        "run_type": form.run_type.data,
        "test_type": form.test_type.data,
        "test_path": form.test_path.data,
        "arduino_yml_file": arduino_yml_file_path,
        "lv_yml_file": save_single_file(
            form.lv_yml_file.data, sub_directory="noise_test_resources"
        ),
        "hv_yml_file": save_single_file(
            form.hv_yml_file.data, sub_directory="noise_test_resources"
        ),
        "iv_yml_file": save_single_file(
            form.iv_yml_file.data, sub_directory="noise_test_resources"
        ),
        "root_file": save_single_file(
            form.root_file.data, sub_directory="noise_test_resources"
        ),
        "files": save_multi_files(
            form.files.data, sub_directory="noise_test_resources"
        ),
        "comment": form.comment.data,
    }


def get_module_final_form_data(form):
    """Build the module-final dict from a ``ModuleFinalForm``.

    Consumed by the ``/add_data?workflow_name=Module Final`` branch with
    ``save_module_final_data`` as the saver. ``module_name`` is the
    sensor-gluing row label resolved from the form choice; ``status`` is
    the final assembly status. ``working_datetime`` is ``None`` when the
    form field is unset.

    Side effects: saves attached images via ``save_multi_files`` under
    ``module_final_resources``.
    """
    module_name = dict(form.sensor_gluing_id.choices)[int(form.sensor_gluing_id.data)]
    return {
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "module_name": module_name,
        "sensor_gluing_id": form.sensor_gluing_id.data,
        "status": form.status.data,
        "files": save_multi_files(
            form.files.data, sub_directory="module_final_resources"
        ),
        "comment": form.comment.data,
    }


def get_module_additional_comment_form_data(form):
    """Build the module-additional-comment dict from a ``ModuleAdditionalCommentForm``.

    Consumed by the ``/add_data?workflow_name=Module Additional Comment``
    branch with ``save_module_additional_comment_data`` as the saver; only
    the sensor-gluing row reference, files and the comment text are
    captured.

    Side effects: saves attached images via ``save_multi_files`` under
    ``module_additional_comment_resources``.
    """
    return {
        "sensor_gluing_id": form.sensor_gluing_id.data,
        "files": save_multi_files(
            form.files.data, sub_directory="module_additional_comment_resources"
        ),
        "comment": form.comment.data,
    }


def wire_bonding_form_dict(form):
    """Build the wire-bonding dict from a ``WireBondingForm``.

    Consumed by the ``/add_data?workflow_name=Wire Bonding`` branch with
    ``save_wire_bonding_data`` as the saver. Note the key spellings differ
    from the other builders: ``temperature``/``dewpoint`` (no underscores)
    instead of ``temp``/``dew_point``. ``working_datetime`` is ``None``
    when the form field is unset.

    Side effects: saves attached images via ``save_multi_files`` under
    ``wire_bonding_resources``.
    """
    return {
        "hybrid_gluing_id": form.hybrid_gluing_id.data,
        "station_id": form.station_id.data,
        "temperature": form.temperature.data,
        "dewpoint": calculate_dew_point(form.temperature.data, form.humidity.data),
        "humidity": form.humidity.data,
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "files": save_multi_files(
            form.files.data, sub_directory="wire_bonding_resources"
        ),
        "top_jig_id": form.top_jig_id.data,
        "bottom_jig_id": form.bottom_jig_id.data,
        "wire_bonder_wedge_tool_id": form.wire_bonder_wedge_tool_id.data,
        "bond_wire_id": form.bond_wire_id.data,
        "comment": form.comment.data,
    }


def burnin_test_start_form_dict(form):
    """Build the burn-in-test start dict from a ``BurninTestStartForm``.

    Consumed by the ``/add_data?workflow_name=Burnin Test`` branch with
    ``save_burnin_test_start_data`` as the saver. Marks the run as
    ``run_status="Started"`` and records the up-to-ten module slots
    (``module1L_id`` .. ``module5R_id``) loaded into the burn-in box.

    Side effects: saves attached images via ``save_multi_files`` into a
    timestamped subdirectory (``"%Y%m%d_%H%M%S.%f"`` at call time) under
    ``burnin_test_resources``. ``run_start_date_time`` is ``None`` when
    the form field is unset.
    """
    time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
    return {
        "run_start_date_time": (
            form.run_start_date_time.data.strftime("%Y-%m-%dT%H:%M")
            if form.run_start_date_time.data
            else None
        ),
        "station_id": int(form.station_id.data),
        "run": form.run.data,
        "run_status": "Started",
        "iteration_plan": form.iteration_plan.data,
        "module1L_id": form.module1L_id.data,
        "module2L_id": form.module2L_id.data,
        "module3L_id": form.module3L_id.data,
        "module4L_id": form.module4L_id.data,
        "module5L_id": form.module5L_id.data,
        "module1R_id": form.module1R_id.data,
        "module2R_id": form.module2R_id.data,
        "module3R_id": form.module3R_id.data,
        "module4R_id": form.module4R_id.data,
        "module5R_id": form.module5R_id.data,
        "files": save_multi_files(
            form.files.data,
            sub_directory="burnin_test_resources",
            date_time_directory=time_stamp,
        ),
        "comment": form.comment.data,
    }


def burnin_test_stop_form_dict(form):
    """Build the burn-in-test stop dict from a ``BurninTestStopForm``.

    Consumed by the ``/burnin_test_stop/<primary_id>/<run_number>``
    route with ``save_burnin_test_stop_data`` as the saver; marks the run
    ``run_status="Stopped"``. The success body is currently unreachable
    from the GUI (recorded wtforms bug on the bare-int ``run`` choices,
    root AGENTS.md §12).

    Side effects: saves the iteration list, module placement, and the
    burn-in box / power supply / tracker / tracker-monitor ROOT files,
    plus any attached images, all under ``burnin_test_resources`` inside
    the per-run subdirectory ``run_<run>/<timestamp>`` created at call
    time. ``run_stop_date_time`` is ``None`` when the form field is unset.
    """
    time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
    run_directory = f"run_{form.run.data}/{time_stamp}"
    return {
        "run_stop_date_time": (
            form.run_stop_date_time.data.strftime("%Y-%m-%dT%H:%M")
            if form.run_stop_date_time.data
            else None
        ),
        "cycle_count": form.cycle_count.data,
        "iteration_list": save_single_file(
            form.iteration_list.data,
            sub_directory="burnin_test_resources",
            date_time_directory=run_directory,
        ),
        "module_placement": save_single_file(
            form.module_placement.data,
            sub_directory="burnin_test_resources",
            date_time_directory=run_directory,
        ),
        "burnin_box_root_file": save_single_file(
            form.burnin_box_root_file.data,
            sub_directory="burnin_test_resources",
            date_time_directory=run_directory,
        ),
        "power_supply_root_file": save_single_file(
            form.power_supply_root_file.data,
            sub_directory="burnin_test_resources",
            date_time_directory=run_directory,
        ),
        "tracker_root_file": save_single_file(
            form.tracker_root_file.data,
            sub_directory="burnin_test_resources",
            date_time_directory=run_directory,
        ),
        "tracker_monitor_root_file": save_single_file(
            form.tracker_monitor_root_file.data,
            sub_directory="burnin_test_resources",
            date_time_directory=run_directory,
        ),
        "run_status": "Stopped",
        "files": save_multi_files(
            form.files.data,
            sub_directory="burnin_test_resources",
            date_time_directory=run_directory,
        ),
        "comment": form.comment.data,
    }
