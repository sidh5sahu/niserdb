import re
import sys
import datetime
from utilities.save_files import (
    save_single_file,
    save_multi_files,
    save_multi_request_files,
    SAVE_DIR,
)
from utilities.calculate_dew_point import calculate_dew_point


def get_env_conditions_arduino_yml(yml_file):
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


def material_receiver_form_dict(form, request_files):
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
    material_data = {
        "Sensor": None,
        "FEH": None,
        "SEH": None,
        "Main Bridge": None,
        "Stump Bridge": None,
        "Glue": None,
        "Kapton Strips": None,
        "Optical Fibre": None,
        "Bond Wire": None,
        "Other": [],
    }
    materials["material_type"] = form.getlist("material_type[]")[0]
    if form.getlist("material_type[]")[0] == "Glue":
        materials["material_data"] = {
            "material_ids": form.getlist("material_id[]"),
            "expiry_dates": form.getlist("expiry_date[]"),
        }
    elif form.getlist("material_type[]")[0] == "Bond Wire":
        materials["material_data"] = {
            "material_ids": form.getlist("material_id[]"),
            "expiry_dates": form.getlist("expiry_date[]"),
            "spool_numbers": form.getlist("spool_number[]"),
            "wedge_tool_numbers": form.getlist("wedge_tool_no[]"),
        }
    else:
        materials["material_data"] = {"material_ids": form.getlist("material_id[]")}
    return materials


def get_dict_form_visual(form, filenames_cs, material_type):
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


def get_dict_iv_form(form):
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
        "station_id": int(form.station.data),
        "iv_csv": iv_csv_filename,  # CSV file upload
        "files": filenames_cs,
        "comment": form.comment.data,
    }
    return data_dict


def get_dict_sensor_gluing_form(form):
    module_id = form.module_id.data

    is_valid_module_id = bool(re.match(r"^2S_18_[56]_NIS-1\d{4}$", module_id))
    if not is_valid_module_id:
        form.module_id.errors.append(
            f"Invalid id format. It should be of type 2S_18_C_NIS-1XXXX. While currently id is {module_id}. C is 5 or 6"
        )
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


def get_skeleton_form_data(form):
    skeleton_id = (
        "GB"
        + dict(form.ground_balancer_id.choices)[int(form.ground_balancer_id.data)][-3:]
        + "_FEHR"
        + dict(form.feh_R_id.choices)[int(form.feh_R_id.data)][-3:]
        + "_FEHL"
        + dict(form.feh_L_id.choices)[int(form.feh_L_id.data)][-3:]
    )
    # print(skeleton_id)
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


def get_skeleton_test_form_data(form):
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
        "module_carrier_id": form.module_carrier_id.data,
        "part_A_batch_no": form.part_A_batch_no.data,
        "part_B_batch_no": form.part_B_batch_no.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "station_id": int(form.station_id.data),
        "jig_id": form.jig_id.data,
        "files": filenames_cs,
        "comment": form.comment.data,
    }


def get_module_encapsulation_form_data(form):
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
        "test_passed": bool(form.test_passed.data),
        "jig_id": form.jig_id.data,
        "files": save_multi_files(
            form.files.data,
            sub_directory="module_encapsulation_glue_height_test_resources",
        ),
        "comment": form.comment.data,
    }


def get_pull_test_form_data(form):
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


def get_module_final_form_data(form):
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
    return {
        "sensor_gluing_id": form.sensor_gluing_id.data,
        "files": save_multi_files(
            form.files.data, sub_directory="module_additional_comment_resources"
        ),
        "comment": form.comment.data,
    }


def wire_bonding_form_dict(form):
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


def burnin_form_dict(form):
    data_dict = {
        "temperature": form.get("temperature"),
        "humidity": form.get("humidity"),
        "dewPoint": form.get("dewPoint"),
        "workingDate": form.get("workingDate"),
        "station_name": form.get("station_id"),
        "module_id": form.getlist("module_id_left[]")
        + form.getlist("module_id_right[]"),
        "comment": form.get("comments"),
        "tracker_root_file": None,
        "tracker_monitor_root_file": None,
        "press_supply_root_file": None,
        "burnnin_box_root_file": None,
    }

    if "Tracker ROOT File" in request.files:
        tracker_root = request.files["Tracker ROOT File"]
        if tracker_root:
            data_dict["tracker_root_file"] = save_multi_request_files(
                tracker_root, sub_directory="burnin_test_resources"
            )

    if "Tracker Monitor ROOT File" in request.files:
        tracker_monitor_file = request.files["Tracker Monitor ROOT File"]
        if tracker_monitor_file:
            data_dict["tracker_monitor_root_file"] = save_multi_request_files(
                tracker_monitor_file, sub_directory="burnin_test_resources"
            )
    if "Press Supply ROOT File" in request.files:
        press_supply_file = request.files["Press Supply ROOT File"]
        if press_supply_file:
            data_dict["press_supply_root_file"] = save_multi_request_files(
                press_supply_file, sub_directory="burnin_test_resources"
            )

    if "Press Supply ROOT File" in request.files:
        burnin_box_file = request.files["Press Supply ROOT File"]
        if burnin_box_file:
            data_dict["burnnin_box_root_file"] = save_multi_request_files(
                burnin_box_file, sub_directory="burnin_test_resources"
            )

    return data_dict
