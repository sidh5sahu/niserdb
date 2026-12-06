"""Utility tests: password checks, dew point, part maps, cron timing."""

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
    """Mismatched confirmation returns None and reports "do not match"."""
    result = password_checks(
        "Alice Smith", "asmith", "longpassword12345", "different123456"
    )
    assert result is None
    assert "do not match" in capsys.readouterr().out.lower()


def test_password_checks_too_short(capsys):
    """Too-short password returns None and reports the 15-char minimum."""
    result = password_checks("Alice Smith", "asmith", "short", "short")
    assert result is None
    assert "at least 15" in capsys.readouterr().out.lower()


def test_password_checks_contains_name(capsys):
    """Password containing the user's name returns None with a warning."""
    result = password_checks(
        "Alice Smith", "asmith", "thisHasalice12345", "thisHasalice12345"
    )
    assert result is None
    assert "name or username" in capsys.readouterr().out.lower()


def test_password_checks_contains_username(capsys):
    """Password containing the username returns None."""
    result = password_checks(
        "Alice Smith", "asmith", "asmithIsGreat1234", "asmithIsGreat1234"
    )
    assert result is None


def test_password_checks_valid():
    """Valid password returns a hash that verifies against the plaintext."""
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
    """Magnus-Tetens dew point at 20C / 50% RH lands in (9.0, 9.5) Celsius."""
    # Magnus-Tetens at 20C, 50% RH -> ~9.27C
    dp = calculate_dew_point(20.0, 50.0)
    a, b = 17.27, 237.7
    alpha = (a * 20.0) / (b + 20.0) + math.log(0.5)
    expected = round((b * alpha) / (a - alpha), 2)
    assert dp == expected
    assert 9.0 < dp < 9.5


def test_dew_point_saturation():
    """At 100% RH the dew point equals the temperature within 0.05."""
    # 100% RH: dew point equals temperature
    dp = calculate_dew_point(15.0, 100.0)
    assert abs(dp - 15.0) < 0.05


def test_dew_point_error_returns_sentinel():
    """Zero RH and a None temperature both return the -999 sentinel."""
    assert calculate_dew_point(20.0, 0) == -999  # log(0)
    assert calculate_dew_point(None, 50) == -999  # TypeError


# ------------------------- primary_part_map -------------------------


def test_primary_part_map_contents():
    """primary_part_map resolves known tables' PK fields, empty otherwise."""
    assert primary_part_map["SensorTable"] == "sensor_id"
    assert primary_part_map["ModuleFinalTable"] == "module_name"
    assert primary_part_map["MaterialReceivingCommonTable"] == ""


# ------------------------- parentage_map -------------------------


def test_parentage_map_lookups():
    """Parent/child/column lookups work and return empty on missing keys."""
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
    """`*` expands to the full 0-59 range as a set."""
    assert parse_field("*", 0, 59) == set(range(0, 60))


def test_parse_field_step():
    """`*/15` expands to {0, 15, 30, 45}."""
    # */15 -> 0, 15, 30, 45
    assert parse_field("*/15", 0, 59) == {0, 15, 30, 45}


def test_parse_field_range_and_step():
    """`10-20/5` expands to {10, 15, 20}."""
    assert parse_field("10-20/5", 0, 59) == {10, 15, 20}


def test_parse_field_single_number_with_step():
    """`30/10` expands to {30, 40, 50}."""
    assert parse_field("30/10", 0, 59) == {30, 40, 50}


def test_parse_field_list():
    """Comma lists and ranges expand to their literal sets."""
    assert parse_field("1,5,9", 0, 59) == {1, 5, 9}
    assert parse_field("1-3", 0, 59) == {1, 2, 3}


def test_parse_field_invalid_token():
    """A non-numeric token raises ValueError."""
    with pytest.raises(ValueError):
        parse_field("abc", 0, 59)


def test_next_run_time_exact():
    """Daily 07:00 cron from 10:30 gives tomorrow 07:00, after `now`."""
    now = datetime(2025, 6, 1, 10, 30, 15)
    # every 07:00 daily -> next day at 07:00 relative to 10:30
    nxt = next_run_time("0 7 * * *", now)
    assert (nxt.hour, nxt.minute) == (7, 0)
    assert nxt > now


def test_next_run_time_next_minute():
    """`31 10 * * *` from 10:30:00 gives same-day 10:31 exactly."""
    now = datetime(2025, 6, 1, 10, 30, 0)
    nxt = next_run_time("31 10 * * *", now)
    assert nxt == datetime(2025, 6, 1, 10, 31)


def test_next_run_time_unmatched_returns_max():
    """Impossible schedule (Feb 31) returns datetime.max."""
    # February 31st never occurs
    nxt = next_run_time("0 0 31 2 *", datetime(2025, 1, 1))
    assert nxt == datetime.max


def test_get_crontime_from_config(monkeypatch):
    """Config parsing yields one non-negative timedelta per cron entry."""
    # CWD is tmp via app_env; symlink services/ -> repo services exists
    with open("services/cron_time.conf", "r"):
        pass  # ensure file exists via symlinked dir
    deltas, crontimes = get_crontime_from_config()
    assert len(deltas) == len(crontimes)
    assert all(d.total_seconds() >= 0 for d in deltas)


def test_nextcrontime_main_block(capsys):
    """Running nextcrontime as __main__ prints "Next cron after" lines."""
    # cwd is repo root (conftest chdir); reads services/cron_time.conf directly.
    import runpy

    runpy.run_module("utilities.nextcrontime", run_name="__main__")
    out = capsys.readouterr().out
    assert "Next cron after" in out


def test_get_crontime_from_config_comment_lines(tmp_path, monkeypatch):
    """Comment and blank lines in cron_time.conf are skipped."""
    services = tmp_path / "services"
    services.mkdir()
    (services / "cron_time.conf").write_text("# comment\n0 2 * * *\n")
    monkeypatch.chdir(tmp_path)
    deltas, crontimes = get_crontime_from_config()
    assert len(crontimes) == 1  # comment and blank lines skipped
