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
    """Return a FileStorage wrapping ``content`` under filename ``name``."""
    return FileStorage(stream=io.BytesIO(content), filename=name)


def A(value):
    """Return a form-field-like object exposing ``.data``."""
    return NS(data=value)


def saved(sub, name):
    """Return True if truthy ``name`` exists under DATABASE/UPLOADS/<sub>."""
    return name and os.path.exists(os.path.join("DATABASE/UPLOADS", sub, name))


def env_datetime():
    """Form-field-like object carrying the standard test working datetime."""
    return A(datetime(2025, 9, 9, 1, 2))


# ------------------ hybrid gluing ------------------


def hg_form():
    """Form namespace for the hybrid-gluing builder tests."""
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
    """Hybrid-gluing dict: module id from choices; files saved to disk."""
    d = cdf.get_hybrid_gluing_form_data(hg_form())
    assert d["module_id"] == "2S_18_5_NIS-11111"
    assert d["sensor_gluing_id"] == "10"
    assert d["station_id"] == 4
    assert saved("hybrid_gluing_resources", d["files"])


class FakeCursor:
    """Minimal sqlite cursor stub returning preset rows."""

    def __init__(self, rows):
        """Store the preset rows returned by ``fetchall``."""
        self.rows = rows

    def execute(self, *a, **k):
        """No-op: the stub performs no SQL."""
        pass

    def fetchall(self):
        """Return the rows supplied at construction."""
        return self.rows

    def close(self):
        """No-op close."""
        pass


class FakeConn:
    """Minimal sqlite connection stub exposing a FakeCursor."""

    def __init__(self, rows):
        """Store rows to hand to the cursor."""
        self.rows = rows

    def cursor(self):
        """Return a FakeCursor over the preset rows."""
        return FakeCursor(self.rows)

    def close(self):
        """No-op close."""
        pass


def test_get_hybrid_gluing_module_id(app_env, monkeypatch):
    """Resolves a single module row; ValueError when none is found."""

    def fake_connect(path):
        """Return a FakeConnProxy keyed on the last executed parameter."""
        return FakeConnProxy()

    class FakeConnProxy:
        """sqlite3 stub: returns [(1,)] when param is MOD1 else nothing."""

        captured = {}

        def cursor(self):
            """Return a FakeCursorProbe sharing the capture dict."""
            return FakeCursorProbe(self.captured)

        def close(self):
            """No-op close."""
            pass

    class FakeCursorProbe(FakeCursor):
        """Cursor probe that captures the last executed parameter."""

        def __init__(self, captured):
            """Store the dict used to capture the executed parameter."""
            self.captured = captured

        def execute(self, sql, params=()):
            """Record the first parameter value for later assertion."""
            self.captured["last_param"] = params[0] if params else None

        def fetchall(self):
            """Return [(1,)] when the last param was MOD1, else no rows."""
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
    """Raises ValueError when the module id lookup returns multiple rows."""

    def fake_connect(path):
        """Return a FakeConn with two rows for the multiple-module check."""
        return FakeConn([(2,), (3,)])

    monkeypatch.setattr(
        "utilities.create_dict_using_forms.sqlite3.connect", fake_connect
    )
    with pytest.raises(ValueError, match="Multiple modules"):
        cdf.get_hybrid_gluing_module_id("DUP")


# ------------------ module encapsulation ------------------


def me_form():
    """Form namespace for the module-encapsulation builder tests."""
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
    """Builds module-encapsulation dict and saves uploaded files to disk."""
    d = cdf.get_module_encapsulation_form_data(me_form())
    assert d["encapsulation_side"] == "top"
    assert saved("module_encapsulation_resources", d["files"])


def test_get_module_encapsulation_glue_height_test_form_data(app_env):
    """Glue-height dict flags test_passed True below 1000µm, False above."""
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
    """Form namespace for the pull-test builder tests."""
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
    """Builds pull-test dict keeping quadrant and saving the excel file."""
    d = cdf.get_pull_test_form_data(pt_form())
    assert d["quadrant"] == "Q1"
    assert saved("pull_test_resources", d["excel_file"])


def test_get_sensor_hv_tail_pull_test_form_data(app_env):
    """Builds hv-tail pull-test dict and saves uploaded files to disk."""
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
    """Form namespace for the noise-test GIPHT builder tests."""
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
    """Write a standard arduino env-yml payload at ``path``, making the dir.

    Args:
        path: filesystem path of the yml to write, e.g.
            ``DATABASE/UPLOADS/noise_test_resources/arduino.yml``.

    Returns:
        None; the payload is written to disk via yaml.safe_dump.
    """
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
    """Noise-test dict reads environment values from the arduino yml."""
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
    """Accepts the run choice; None for empty or invalid run type."""
    assert cdf.validate_run_type("mod_final") == "mod_final"
    assert cdf.validate_run_type("") is None
    assert cdf.validate_run_type("bogus") is None


def test_validate_test_type():
    """Accepts the test choice; None for empty or invalid test type."""
    assert cdf.validate_test_type("physics2s") == "physics2s"
    assert cdf.validate_test_type("") is None
    assert cdf.validate_test_type("bogus") is None


def test_get_noise_test_Gipht_form_data_cli(app_env, monkeypatch):
    """CLI noise-test dict resolves ids; datetime from the arduino yml."""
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
    """CLI noise-test dict raises ValueError for unknown hybrid gluing id."""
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
    """Module-final dict maps sensor_gluing_id choice to module_name."""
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
    """Module-additional-comment dict keeps sensor_gluing_id; saves files."""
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
    """Wire-bonding dict keeps ids, computed dewpoint and saved files."""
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
    """Form namespace for the burnin-start builder tests."""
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
    """Burnin-start dict with module ids, run name, dated file path."""
    d = cdf.burnin_test_start_form_dict(burnin_start_form())
    assert d["run_status"] == "Started"
    assert d["run"] == "run_1"
    assert d["station_id"] == 4
    assert d["module1L_id"] == "M1L"
    assert d["module5R_id"] == "M5R"
    # files stored under date-stamped subdirectory
    assert d["files"] and "/" in d["files"]


def test_burnin_test_start_form_dict_keeps_empty_slots(app_env):
    """Repeated empty slots keep their original payload values."""
    form = burnin_start_form()
    form.module2L_id.data = form.module2R_id.data = ""
    form.module3L_id.data = form.module3R_id.data = None
    d = cdf.burnin_test_start_form_dict(form)
    assert d["module2L_id"] == d["module2R_id"] == ""
    assert d["module3L_id"] is d["module3R_id"] is None


def test_burnin_test_start_form_dict_rejects_duplicate_module(app_env):
    """Burnin-start builder rejects duplicate module IDs across slots."""
    form = burnin_start_form()
    form.module5R_id.data = form.module1L_id.data
    with pytest.raises(ValueError, match="slots 1L and 5R"):
        cdf.burnin_test_start_form_dict(form)


def test_burnin_test_stop_form_dict(app_env):
    """Burnin-stop dict marks run Stopped; iteration_list nested under run."""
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


def test_get_hybrid_gluing_module_id_row_is_none(app_env, monkeypatch):
    """fetchall returns None: covered 'row is None' early return (dead in
    practice — sqlite never returns None — but reachable via the stub)."""

    class NoneCursor(FakeCursor):
        """FakeCursor whose fetchall returns None (sqlite never does this)."""

        def fetchall(self):
            """Return None to cover the 'row is None' early-return branch."""
            return None

    class NoneConn(FakeConn):
        """FakeConn that yields a NoneCursor."""

        def cursor(self):
            """Return a NoneCursor with no rows."""
            return NoneCursor([])

    monkeypatch.setattr(
        "utilities.create_dict_using_forms.sqlite3.connect",
        lambda path: NoneConn(None),
    )
    assert cdf.get_hybrid_gluing_module_id("ANY") is None


def test_get_skeleton_test_form_data_non_cli(app_env):
    """Non-CLI skeleton dict reads env values from the uploaded arduino yml."""
    # Non-CLI variant: env values come from the arduino yml file.
    import yaml

    payload = [
        {
            "Timestamp": "2025-06-01 12:34:56",
            "humidity": "50.0",
            "temperature": "21.0",
            "dewpoint": "10.0",
        }
    ]
    yml_bytes = yaml.safe_dump(payload).encode()
    form = NS(
        arduino_yml_file=A(f("arduino.yml", yml_bytes)),
        lv_yml_file=A(f("lv.yml")),
        root_file=A(f("res.root")),
        files=NS(data=[f("s.png")]),
        skeleton_id=A(3),
        station_id=A("4"),
        gipht_version=A("v1"),
        comment=A("c"),
    )
    d = cdf.get_skeleton_test_form_data(form)
    assert d["temp"] == 21.0
    assert d["skeleton_id"] == 3
    assert d["station_id"] == 4


def test_get_skeleton_test_form_data_cli_errors(app_env, monkeypatch):
    """CLI skeleton dict re-raises ValueError for an unknown skeleton id."""
    # Valid yml but unknown skeleton id -> ValueError raised and re-raised
    import yaml

    payload = [
        {
            "Timestamp": "2025-06-01 12:34:56",
            "humidity": "50.0",
            "temperature": "21.0",
            "dewpoint": "10.0",
        }
    ]
    yml_bytes = yaml.safe_dump(payload).encode()
    monkeypatch.setattr(cdf, "get_skeleton_id", lambda sid: None)
    monkeypatch.setattr(cdf, "get_station_id", lambda sn, editor: 7)
    form = NS(
        arduino_yml_file=A(f("arduino.yml", yml_bytes)),
        lv_yml_file=A(f("lv.yml")),
        root_file=A(f("res.root")),
        files=NS(data=[f("s.png")]),
        skeleton_id=A("SKX"),
        station_id=A("3"),
        gipht_version=A("v1"),
        comment=A("c"),
    )
    from flask import Flask

    with Flask(__name__).test_request_context():
        with pytest.raises(ValueError, match="skeleton_id"):
            cdf.get_skeleton_test_form_data_cli(form)


def test_get_available_sensor_and_station_choices(app_env):
    """Run the real lookup helpers against a seeded DB (normally mocked)."""
    import datetime as dt

    from database_tables import GlueTable, SensorHVTailEncapsulationTable
    from tests import factories as fac

    with app_env.app.app_context():
        p = fac.seed_parents(app_env)
        sensor = fac.seed_sensor(app_env, p["mrc"].id, "S-CHOICE")
        jig = fac.seed_jig(app_env, p["mrc"].id, p["user"].id)
        glue = GlueTable(
            glue_batch_id="GB1",
            expiry_date=dt.date(2026, 1, 1),
            material_receiver_common_id=p["mrc"].id,
        )
        app_env.db.session.add(glue)
        app_env.db.session.flush()
        app_env.db.session.add(
            SensorHVTailEncapsulationTable(
                glue_prepared_at=dt.datetime(2025, 1, 1, 10, 0),
                date_time_id=p["dt"].id,
                user_id=p["user"].id,
                temp_humi_dew_id=p["thd"].id,
                sensor_id=sensor.id,
                jig_id=jig.id,
                glue_part_A_id=glue.id,
                glue_part_B_id=glue.id,
                station_id=p["station"].id,
            )
        )
        app_env.db.session.commit()
        choices = cdf._get_available_sensor_choices()
        assert "S-CHOICE" in choices
        station = cdf._get_available_station_choices("probe_station")
        assert "probe_station_1" in station
