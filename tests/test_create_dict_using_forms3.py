"""Third wave of create_dict_using_forms tests: remaining builders."""

import io
import os
from datetime import datetime
from types import SimpleNamespace as NS

import pytest
import yaml
from werkzeug.datastructures import FileStorage

import utilities.create_dict_using_forms as cdf


def f(name, content=b"data"):
    return FileStorage(stream=io.BytesIO(content), filename=name)


def A(value):
    return NS(data=value)


def saved(sub, name):
    return name and os.path.exists(os.path.join("DATABASE/UPLOADS", sub, name))


def env_datetime():
    return A(datetime(2025, 9, 9, 1, 2))


# ------------------ hybrid gluing ------------------


def hg_form():
    return NS(
        temp=A("20"),
        humidity=A("40"),
        working_datetime=env_datetime(),
        module_id=NS(data="10", choices=[(10, "2S_18_5_NIS-11111")]),
        skeleton_id=A(3),
        part_A_batch_no=A("PA"),
        part_B_batch_no=A("PB"),
        glue_prepared_at=A("2025-09-09 01:00"),
        station_id=A("4"),
        jig_id=A(5),
        files=NS(data=[f("hg.txt")]),
        comment=A("c"),
    )


def test_get_hybrid_gluing_form_data(app_env):
    d = cdf.get_hybrid_gluing_form_data(hg_form())
    assert d["module_id"] == "2S_18_5_NIS-11111"
    assert d["sensor_gluing_id"] == "10"
    assert d["station_id"] == 4
    assert saved("hybrid_gluing_resources", d["files"])


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, *a, **k):
        pass

    def fetchall(self):
        return self.rows

    def close(self):
        pass


class FakeConn:
    def __init__(self, rows):
        self.rows = rows

    def cursor(self):
        return FakeCursor(self.rows)

    def close(self):
        pass


def test_get_hybrid_gluing_module_id(app_env, monkeypatch):
    def fake_connect(path):
        return FakeConnProxy()

    class FakeConnProxy:
        """sqlite3 stub: returns [(1,)] when param is MOD1 else nothing."""

        captured = {}

        def cursor(self):
            return FakeCursorProbe(self.captured)

        def close(self):
            pass

    class FakeCursorProbe(FakeCursor):
        def __init__(self, captured):
            self.captured = captured

        def execute(self, sql, params=()):
            self.captured["last_param"] = params[0] if params else None

        def fetchall(self):
            if self.captured.get("last_param") == "MOD1":
                return [(1,)]
            return []

    monkeypatch.setattr(
        "utilities.create_dict_using_forms.sqlite3.connect", fake_connect
    )

    assert cdf.get_hybrid_gluing_module_id("MOD1") == 1
    with pytest.raises(ValueError, match="No module found"):
        cdf.get_hybrid_gluing_module_id("NOPE")


def test_get_hybrid_gluing_module_id_multiple(app_env, monkeypatch):
    def fake_connect(path):
        return FakeConn([(2,), (3,)])

    monkeypatch.setattr(
        "utilities.create_dict_using_forms.sqlite3.connect", fake_connect
    )
    with pytest.raises(ValueError, match="Multiple modules"):
        cdf.get_hybrid_gluing_module_id("DUP")


# ------------------ module encapsulation ------------------


def me_form():
    return NS(
        temp=A("20"),
        humidity=A("40"),
        working_datetime=env_datetime(),
        hybrid_gluing_id=A(8),
        glue_part_A_id=A(1),
        glue_part_B_id=A(2),
        glue_prepared_at=A("2025-09-09 01:00"),
        encapsulation_side=A("top"),
        jig_id=A(3),
        station_id=A(4),
        files=NS(data=[f("me.png")]),
        comment=A("c"),
    )


def test_get_module_encapsulation_form_data(app_env):
    d = cdf.get_module_encapsulation_form_data(me_form())
    assert d["encapsulation_side"] == "top"
    assert saved("module_encapsulation_resources", d["files"])


def test_get_module_encapsulation_glue_height_test_form_data(app_env):
    form = NS(
        temp=A("20"),
        humidity=A("40"),
        working_datetime=env_datetime(),
        module_encapsulation_id=A(6),
        test_side=A("both"),
        height_test=A("Below 1000µm"),
        jig_id=A(3),
        files=NS(data=[f("ht.png")]),
        comment=A(""),
    )
    d = cdf.get_module_encapsulation_glue_height_test_form_data(form)
    assert d["test_passed"] is True

    form.height_test = A("Above 1000µm")
    d = cdf.get_module_encapsulation_glue_height_test_form_data(form)
    assert d["test_passed"] is False


# ------------------ pull tests ------------------


def pt_form():
    return NS(
        temp=A("20"),
        humidity=A("40"),
        working_datetime=env_datetime(),
        hybrid_gluing_id=A(8),
        station_id=A(4),
        jig_id=A(3),
        quadrant=A("Q1"),
        excel_file=A(f("pt.xlsx")),
        files=NS(data=[f("pt.png")]),
        comment=A(""),
    )


def test_get_pull_test_form_data(app_env):
    d = cdf.get_pull_test_form_data(pt_form())
    assert d["quadrant"] == "Q1"
    assert saved("pull_test_resources", d["excel_file"])


def test_get_sensor_hv_tail_pull_test_form_data(app_env):
    form = NS(
        temp=A("20"),
        humidity=A("40"),
        working_datetime=env_datetime(),
        sensor_id=A(9),
        station_id=A(4),
        jig_id=A(3),
        excel_file=A(f("hvpt.xlsx")),
        multi_file=NS(data=[f("hvpt.png")]),
        comment=A(""),
    )
    d = cdf.get_sensor_hv_tail_pull_test_form_data(form)
    assert saved("sensor_hv_tail_pull_test_resources", d["excel_file"])
    assert saved("sensor_hv_tail_pull_test_resources", d["files"])


# ------------------ noise test GIPHT ------------------


def noise_form():
    return NS(
        hybrid_gluing_id=A(8),
        station_id=A("4"),
        gipht_version=A("v1"),
        run_type=A("mod_final"),
        test_type=A("physics2s"),
        test_path=A("/tmp/test"),
        arduino_yml_file=A(f("arduino.yml")),
        lv_yml_file=A(f("lv.yml")),
        hv_yml_file=A(f("hv.yml")),
        iv_yml_file=A(f("iv.yml")),
        root_file=A(f("res.root")),
        files=NS(data=[f("n.png")]),
        comment=A(""),
    )


def write_arduino(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    payload = [
        {
            "Timestamp": "2025-06-01 12:34:56",
            "humidity": "50.0",
            "temperature": "21.0",
            "dewpoint": "10.0",
        }
    ]
    with open(path, "w") as fh:
        yaml.safe_dump(payload, fh)


def test_get_noise_test_Gipht_form_data(app_env):
    # save_single_file stamps the filename; pre-save with a stamp via the
    # module path by patching to pass-through and writing the yml ourselves.
    write_arduino("DATABASE/UPLOADS/noise_test_resources/arduino.yml")

    import utilities.create_dict_using_forms as m

    orig = m.save_single_file
    m.save_single_file = lambda file, sub_directory, date_time_directory="": (
        file.filename if file and file.filename else None
    )
    try:
        d = m.get_noise_test_Gipht_form_data(noise_form())
    finally:
        m.save_single_file = orig

    assert d["temp"] == 21.0
    assert d["humidity"] == 50.0
    assert d["dew_point"] == 10.0
    assert d["working_datetime"] == "2025-06-01T12:34"
    assert d["station_id"] == 4
    assert d["lv_yml_file"] == "lv.yml"


def test_validate_run_type():
    assert cdf.validate_run_type("mod_final") == "mod_final"
    assert cdf.validate_run_type("") is None
    assert cdf.validate_run_type("bogus") is None


def test_validate_test_type():
    assert cdf.validate_test_type("physics2s") == "physics2s"
    assert cdf.validate_test_type("") is None
    assert cdf.validate_test_type("bogus") is None


def test_get_noise_test_Gipht_form_data_cli(app_env, monkeypatch):
    write_arduino("DATABASE/UPLOADS/noise_test_resources/arduino.yml")
    monkeypatch.setattr(
        cdf,
        "save_single_file",
        lambda file, sub_directory, date_time_directory="": (
            file.filename if file and file.filename else None
        ),
    )
    monkeypatch.setattr(cdf, "get_hybrid_gluing_module_id", lambda mid: 8)
    monkeypatch.setattr(
        cdf, "get_station_id", lambda sn, editor: 4 if sn == "st" else None
    )
    form = noise_form()
    form.station_id = A("st")

    from flask import Flask

    with Flask(__name__).test_request_context():
        d = cdf.get_noise_test_Gipht_form_data_cli(form)
        assert d["hybrid_gluing_id"] == 8
        assert d["station_id"] == 4
        assert d["working_datetime"] == "2025-06-01T12:34"


def test_get_noise_test_Gipht_form_data_cli_invalid(app_env, monkeypatch):
    write_arduino("DATABASE/UPLOADS/noise_test_resources/arduino.yml")
    monkeypatch.setattr(
        cdf,
        "save_single_file",
        lambda file, sub_directory, date_time_directory="": (
            file.filename if file and file.filename else None
        ),
    )
    monkeypatch.setattr(cdf, "get_hybrid_gluing_module_id", lambda mid: None)
    monkeypatch.setattr(cdf, "get_station_id", lambda sn, editor: None)

    from flask import Flask

    with Flask(__name__).test_request_context():
        with pytest.raises(ValueError, match="hybrid_gluing_id"):
            cdf.get_noise_test_Gipht_form_data_cli(noise_form())


# ------------------ module final / additional comment ------------------


def test_get_module_final_form_data(app_env):
    form = NS(
        working_datetime=env_datetime(),
        sensor_gluing_id=NS(data="10", choices=[(10, "2S_18_5_NIS-11111")]),
        status=A("Assembled"),
        files=NS(data=[f("mf.png")]),
        comment=A("c"),
    )
    d = cdf.get_module_final_form_data(form)
    assert d["module_name"] == "2S_18_5_NIS-11111"
    assert d["sensor_gluing_id"] == "10"
    assert saved("module_final_resources", d["files"])


def test_get_module_additional_comment_form_data(app_env):
    form = NS(
        sensor_gluing_id=A(10),
        files=NS(data=[f("mac.png")]),
        comment=A("note"),
    )
    d = cdf.get_module_additional_comment_form_data(form)
    assert d["sensor_gluing_id"] == 10
    assert saved("module_additional_comment_resources", d["files"])


# ------------------ wire bonding ------------------


def test_wire_bonding_form_dict(app_env):
    form = NS(
        hybrid_gluing_id=A(8),
        station_id=A(4),
        temperature=A("20"),
        humidity=A("40"),
        working_datetime=env_datetime(),
        files=NS(data=[f("wb.png")]),
        top_jig_id=A(1),
        bottom_jig_id=A(2),
        wire_bonder_wedge_tool_id=A(3),
        bond_wire_id=A(4),
        comment=A(""),
    )
    d = cdf.wire_bonding_form_dict(form)
    assert d["hybrid_gluing_id"] == 8
    assert d["dewpoint"] == cdf.calculate_dew_point("20", "40")
    assert saved("wire_bonding_resources", d["files"])


# ------------------ burnin start/stop ------------------


def burnin_start_form():
    return NS(
        run_start_date_time=env_datetime(),
        station_id=A("4"),
        run=A("run_1"),
        iteration_plan=A("plan"),
        module1L_id=A("M1L"),
        module2L_id=A("M2L"),
        module3L_id=A("M3L"),
        module4L_id=A("M4L"),
        module5L_id=A("M5L"),
        module1R_id=A("M1R"),
        module2R_id=A("M2R"),
        module3R_id=A("M3R"),
        module4R_id=A("M4R"),
        module5R_id=A("M5R"),
        files=NS(data=[f("bi.png")]),
        comment=A(""),
    )


def test_burnin_test_start_form_dict(app_env):
    d = cdf.burnin_test_start_form_dict(burnin_start_form())
    assert d["run_status"] == "Started"
    assert d["run"] == "run_1"
    assert d["station_id"] == 4
    # files stored under date-stamped subdirectory
    assert d["files"] and "/" in d["files"]


def test_burnin_test_stop_form_dict(app_env):
    form = NS(
        run_stop_date_time=env_datetime(),
        run=A("run_2"),
        cycle_count=A(100),
        iteration_list=A(f("it.txt")),
        module_placement=A(f("mp.txt")),
        burnin_box_root_file=A(f("bb.root")),
        power_supply_root_file=A(f("ps.root")),
        tracker_root_file=A(f("tr.root")),
        tracker_monitor_root_file=A(f("tm.root")),
        files=NS(data=[f("bi2.png")]),
        comment=A(""),
    )
    d = cdf.burnin_test_stop_form_dict(form)
    assert d["run_status"] == "Stopped"
    assert d["cycle_count"] == 100
    assert d["iteration_list"].startswith("run_run_2/")
