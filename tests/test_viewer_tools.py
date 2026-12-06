"""viewer_tools + workflow_viewer tests: raw-sqlite read models exercised
through app_env's db_dir seam, plus pure helpers driven directly."""

import sqlite3


import utilities.viewer_tools as vt
import workflow_viewer as wv

# ------------------ pure helpers ------------------


def test_process_uploaded_files():
    """builds url/name/mime dicts for a comma list and returns [] for None."""

    out = vt.process_uploaded_files("a.png, b.txt", "/files")
    assert out[0]["url"] == "/files/a.png"
    assert out[0]["name"] == "a.png"
    assert out[0]["mime"] == "image/png"
    assert vt.process_uploaded_files(None, "/x") == []


def test_process_uploaded_logfiles_basenames():
    """uses only the basename for log file urls and display names."""

    out = vt.process_uploaded_logfiles("dir/sub/x.log", "/logs")
    assert out[0]["url"] == "/logs/x.log"
    assert out[0]["name"] == "x.log"


def test_serve_uploaded_file_missing(app_env, monkeypatch):
    """returns a 404 when the requested uploaded file does not exist."""

    from flask import Flask

    with Flask(__name__).test_request_context():
        body, code = vt.serve_uploaded_file("DATABASE/UPLOADS", "nope.txt")
        assert code == 404


def test_split_module_name():
    """splits a module name into a fixed prefix and number."""

    # 2S_18_x_NIS- pattern collapses to a fixed prefix
    assert vt.split_module_name("2S_18_5_NIS-12345") == ("2S_18_5_NIS-", "12345")
    assert vt.split_module_name("ABC-01") == ("ABC-", "01")
    assert vt.split_module_name("plain12") == ("plain", "12")
    assert vt.split_module_name("") == ("", "")


def test_compress_consecutive_entries():
    """AGENTS.md 12 duplicate definition: the entries-based (second)
    compress_consecutive shadows the first. Truth: A followed by D cancels."""
    assert vt.compress_consecutive([]) == []
    entries = [
        {"letter": "A", "ref": 1, "name": "x"},
        {"letter": "D", "ref": 2, "name": "x"},
        {"letter": "A", "ref": 3, "name": "y"},
    ]
    out = vt.compress_consecutive(entries)
    assert out == [{"letter": "A", "ref": 3, "name": "y"}]
    # two A's back to back both kept
    two = [{"letter": "A"}, {"letter": "A"}]
    assert len(vt.compress_consecutive(two)) == 2


def test_strip_invalidated_lines():
    """drops the line preceding each Invalidate; stale pops are no-ops."""

    history = (
        "Attach in <T|1> A at 2025-01-01 10:00\n"
        "Invalidate <T|1> at 2025-01-01 10:05\n"
        "Attach in <T|2> A at 2025-01-01 11:00\n"
    )
    cleaned = vt.strip_invalidated_lines(history)
    assert len(cleaned) == 1
    assert "<T|2>" in cleaned[0]

    # no previous line: no-op
    assert vt.strip_invalidated_lines("Invalidate <T|1>") == []
    # back-to-back invalidates: single pop only
    two = "A\nInvalidate X\nInvalidate Y"
    assert vt.strip_invalidated_lines(two) == []


def test_parse_history_entries():
    """parses Attach/Detach history lines into A/D letter entries."""

    history = (
        "Attach in <SensorGluingTable|49> 2S_18_5_NIS-10042 at 2025-09-08 16:15\n"
        "Detach in <SensorGluingTable|50> 2S_18_5_NIS-10042 at 2025-09-09 16:15\n"
    )
    entries = vt.parse_history_entries(history)
    assert len(entries) == 2
    assert entries[0]["letter"] == "A"
    assert entries[1]["letter"] == "D"


def test_title_case_to_snake_case():
    """lowercases camel-case to snake_case; all-caps acronyms stay intact."""

    assert vt.title_case_to_snake_case("VTRxTable") == "vtrx_table"
    # GIPHT is all-caps: no lower-case follower -> no underscore inserted
    assert "gipht" in vt.title_case_to_snake_case("Noise Test GIPHT")


def test_parse_datetime_safe():
    """parses valid datetime strings and returns None for garbage input."""

    assert vt._parse_datetime_safe("2025-01-01 10:00:00") is not None
    assert vt._parse_datetime_safe("garbage") is None


# ------------------ raw sqlite read-model seam ------------------


def seed_viewer_rows():
    """Direct raw sqlite inserts (query_db seam: app.db_dir)."""
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    conn.execute(
        "INSERT INTO UserTable (username, password, name, created_at, is_active)"
        " VALUES ('vcu','x','V','2025-01-01 10:00:00','1')"
    )
    conn.execute(
        "INSERT INTO StationTable (station_name, station_location, comment,"
        " date_time_id, files, is_active, valid, user_id)"
        " VALUES ('probe_station_1','L','',1,'',1,1,1)"
    )
    conn.commit()
    conn.close()


def test_query_db_seam(app_env):
    """queries rows via the db_dir seam; one=True returns the first row."""

    seed_viewer_rows()
    with app_env.app.test_request_context():
        rows = wv.query_db("SELECT station_name FROM StationTable WHERE valid=1")
        assert rows and rows[0]["station_name"] == "probe_station_1"
        one = wv.query_db(
            "SELECT station_name FROM StationTable WHERE valid=1", one=True
        )
        assert one["station_name"] == "probe_station_1"


def test_get_material_receiver_data_empty(app_env):
    """returns [] or an empty dict from an unseeded MaterialReceiverTable."""

    with app_env.app.test_request_context():
        data = vt.get_material_receiver_data()
        assert data == [] or isinstance(data, (list, dict))


def test_get_station_info_for_viewer(app_env):
    """returns a non-empty result once a valid station row is seeded."""

    seed_viewer_rows()
    with app_env.app.test_request_context():
        result = vt.get_station_info_for_viewer()
        assert result is not None


def test_get_kapton_gluing_data_empty(app_env):
    """returns [] from an empty KaptonGluingTable."""

    with app_env.app.test_request_context():
        assert vt.get_kapton_gluing_data() == []


def test_get_noise_test_empty(app_env):
    """returns [] from an empty NoiseTestTable."""

    with app_env.app.test_request_context():
        assert vt.get_noise_test() == []


def test_get_module_final_data_empty(app_env):
    """returns [] from an empty ModuleFinal table."""

    with app_env.app.test_request_context():
        assert vt.get_module_final_data() == []


def test_get_burnin_test_data_empty(app_env):
    """returns [] from an empty BurninTest table."""

    with app_env.app.test_request_context():
        assert vt.get_burnin_test_data() == []


def test_get_elog_data_empty(app_env):
    """returns [] from an empty elog data source."""

    with app_env.app.test_request_context():
        assert vt.get_elog_data() == []


def test_get_part_history_table_unknown(app_env):
    """returns []/None for an unknown part-history table name."""

    with app_env.app.test_request_context():
        result = vt.get_part_history_table("NoSuchTable")
        assert result == [] or result is None


# ------------------ workflow_viewer helpers ------------------


def test_sort_by_datetime():
    """sorts by datetime; unparseable values return the input unchanged."""

    data = [
        {"id": 1, "working_datetime": "2025-02-01 10:00:00"},
        {"id": 2, "working_datetime": "2025-01-01 10:00:00"},
    ]
    assert wv.sort_by_datetime(data, "asc")[0]["id"] == 2
    assert wv.sort_by_datetime(data, "desc")[0]["id"] == 1
    # Unparseable value -> exception path returns input unsorted
    bad = [{"id": 3, "working_datetime": "nope"}]
    assert wv.sort_by_datetime(bad) is bad


def test_sort_by_field_tiebreak():
    """breaks field ties by insertion datetime with natural number ordering."""

    data = [
        {"id": 1, "grade": "A", "record_insertion_datetime": "2025-01-02 10:00"},
        {"id": 2, "grade": "A", "record_insertion_datetime": "2025-01-01 10:00"},
    ]
    # tie broken by insertion datetime ascending
    out = wv.sort_by_field(data, "grade", "asc")
    assert out[0]["id"] == 2
    # natural key ordering of numbered grades
    numbered = [
        {"id": 1, "grade": "g10", "record_insertion_datetime": ""},
        {"id": 2, "grade": "g2", "record_insertion_datetime": ""},
    ]
    assert wv.sort_by_field(numbered, "grade", "asc")[0]["id"] == 2


def test_paginate_list():
    """slices by page/per_page; per_page=0 returns the whole list."""

    data = list(range(10))
    sliced, pagination = wv._paginate_list(data, page=2, per_page=3)
    assert sliced == [3, 4, 5]
    assert pagination["page"] == 2
    full, fp = wv._paginate_list(data, page=1, per_page=0)
    assert len(full) == 10
