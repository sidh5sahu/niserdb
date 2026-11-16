import math
from datetime import datetime

import pytest

from utilities.password_utils import password_checks
from utilities.calculate_dew_point import calculate_dew_point
from utilities.nextcrontime import parse_field, next_run_time, get_crontime_from_config
from utilities import parentage_map as pm_mod
from utilities.primary_part_map import primary_part_map

# ------------------------- password_utils -------------------------


def test_password_checks_mismatch_returns_none(capsys):
    result = password_checks(
        "Alice Smith", "asmith", "longpassword12345", "different123456"
    )
    assert result is None
    assert "do not match" in capsys.readouterr().out.lower()


def test_password_checks_too_short(capsys):
    result = password_checks("Alice Smith", "asmith", "short", "short")
    assert result is None
    assert "at least 15" in capsys.readouterr().out.lower()


def test_password_checks_contains_name(capsys):
    result = password_checks(
        "Alice Smith", "asmith", "thisHasalice12345", "thisHasalice12345"
    )
    assert result is None
    assert "name or username" in capsys.readouterr().out.lower()


def test_password_checks_contains_username(capsys):
    result = password_checks(
        "Alice Smith", "asmith", "asmithIsGreat1234", "asmithIsGreat1234"
    )
    assert result is None


def test_password_checks_valid():
    name, username, hashed = password_checks(
        "Alice Smith", "asmith", "Averysecurepassword99!", "Averysecurepassword99!"
    )
    assert name == "Alice Smith"
    assert username == "asmith"
    assert hashed is not None
    from werkzeug.security import check_password_hash

    assert check_password_hash(hashed, "Averysecurepassword99!")


# ------------------------- calculate_dew_point -------------------------


def test_dew_point_known_value():
    # Magnus-Tetens at 20C, 50% RH -> ~9.27C
    dp = calculate_dew_point(20.0, 50.0)
    a, b = 17.27, 237.7
    alpha = (a * 20.0) / (b + 20.0) + math.log(0.5)
    expected = round((b * alpha) / (a - alpha), 2)
    assert dp == expected
    assert 9.0 < dp < 9.5


def test_dew_point_saturation():
    # 100% RH: dew point equals temperature
    dp = calculate_dew_point(15.0, 100.0)
    assert abs(dp - 15.0) < 0.05


def test_dew_point_error_returns_sentinel():
    assert calculate_dew_point(20.0, 0) == -999  # log(0)
    assert calculate_dew_point(None, 50) == -999  # TypeError


# ------------------------- primary_part_map -------------------------


def test_primary_part_map_contents():
    assert primary_part_map["SensorTable"] == "sensor_id"
    assert primary_part_map["ModuleFinalTable"] == "module_name"
    assert primary_part_map["MaterialReceivingCommonTable"] == ""


# ------------------------- parentage_map -------------------------


def test_parentage_map_lookups():
    pmap = pm_mod.parentage_map
    children = pmap.get_children("SensorGluingTable")
    assert "SensorTable" in children
    assert "MainBridgeTable" in children

    parents = pmap.get_parents("FEHTable")
    assert "SkeletonTable" in parents

    cols = pmap.get_columns("SensorGluingTable", "SensorTable")
    assert set(cols) >= {"top_sensor_id", "bottom_sensor_id"}

    # Missing keys return empty
    assert pmap.get_children("NoSuchTable") == []
    assert pmap.get_parents("NoSuchTable") == []
    assert pmap.get_columns("NoSuchTable", "X") == []


# ------------------------- nextcrontime -------------------------


def test_parse_field_star():
    assert parse_field("*", 0, 59) == set(range(0, 60))


def test_parse_field_step():
    # */15 -> 0, 15, 30, 45
    assert parse_field("*/15", 0, 59) == {0, 15, 30, 45}


def test_parse_field_range_and_step():
    assert parse_field("10-20/5", 0, 59) == {10, 15, 20}


def test_parse_field_single_number_with_step():
    assert parse_field("30/10", 0, 59) == {30, 40, 50}


def test_parse_field_list():
    assert parse_field("1,5,9", 0, 59) == {1, 5, 9}
    assert parse_field("1-3", 0, 59) == {1, 2, 3}


def test_parse_field_invalid_token():
    with pytest.raises(ValueError):
        parse_field("abc", 0, 59)


def test_next_run_time_exact():
    now = datetime(2025, 6, 1, 10, 30, 15)
    # every 07:00 daily -> next day at 07:00 relative to 10:30
    nxt = next_run_time("0 7 * * *", now)
    assert (nxt.hour, nxt.minute) == (7, 0)
    assert nxt > now


def test_next_run_time_next_minute():
    now = datetime(2025, 6, 1, 10, 30, 0)
    nxt = next_run_time("31 10 * * *", now)
    assert nxt == datetime(2025, 6, 1, 10, 31)


def test_next_run_time_unmatched_returns_max():
    # February 31st never occurs
    nxt = next_run_time("0 0 31 2 *", datetime(2025, 1, 1))
    assert nxt == datetime.max


def test_get_crontime_from_config(monkeypatch):
    # CWD is tmp via app_env; symlink services/ -> repo services exists
    with open("services/cron_time.conf", "r"):
        pass  # ensure file exists via symlinked dir
    deltas, crontimes = get_crontime_from_config()
    assert len(deltas) == len(crontimes)
    assert all(d.total_seconds() >= 0 for d in deltas)


def test_nextcrontime_main_block(capsys):
    # cwd is repo root (conftest chdir); reads services/cron_time.conf directly.
    import runpy

    runpy.run_module("utilities.nextcrontime", run_name="__main__")
    out = capsys.readouterr().out
    assert "Next cron after" in out


def test_get_crontime_from_config_comment_lines(tmp_path, monkeypatch):
    services = tmp_path / "services"
    services.mkdir()
    (services / "cron_time.conf").write_text("# comment\n0 2 * * *\n")
    monkeypatch.chdir(tmp_path)
    deltas, crontimes = get_crontime_from_config()
    assert len(crontimes) == 1  # comment and blank lines skipped
