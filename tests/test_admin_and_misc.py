"""Admin/misc route and utility tests: potato import/reset, station_form,
nologin, secret, user-management scripts."""

import datetime
import json

import xml.etree.ElementTree as ET

import utilities.save_dict_to_db as sdb
from database_tables import NoiseTestGiphtTable, PotatoTable, UserTable
from tests import factories

# ------------------ potato helpers ------------------


def make_potato_xml(path, module="2S_18_5_NIS-12345", run_type="mod_final", grade="A"):
    """Write a potato-result XML file at ``path`` for import-parsing tests.

    Creates parent directories as needed. For grade != "A", adds TYPE
    elements so that the file carries a problem_type when parsed.

    Args:
        path: Target file path; parent directories are created.
        module: Module name; accepted for symmetry with
            ``potato_filename`` but not written into the XML.
        run_type: Text of the RUN_TYPE element.
        grade: Text of the GRADE element.

    Returns:
        None. The XML file is written to disk.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    root = ET.Element("ROOT")
    rt = ET.SubElement(root, "RUN_TYPE")
    rt.text = f" {run_type} "
    if grade != "A":
        t1 = ET.SubElement(root, "TYPE")
        t1.text = "first"
        t2 = ET.SubElement(root, "TYPE")
        t2.text = " some_problem "
    ET.SubElement(root, "GRADE").text = grade
    ET.indent(root)
    ET.ElementTree(root).write(str(path), encoding="unicode", xml_declaration=True)


def potato_filename(
    module="2S_18_5_NIS-12345",
    dt=None,
    temp=20,
    test_type="physics",
    ph2="v1",
    analysis="AN1",
    grade="A",
    grader="g1",
):
    """Build a canonical potato test-result XML file name.

    Args:
        module: Module name segment.
        dt: Working datetime; defaults to 2025-01-01 12:00:00.
        temp: Temperature segment in degrees Celsius.
        test_type: Test type segment (e.g. "physics").
        ph2: PH2 version segment.
        analysis: Analysis version segment.
        grade: Grade segment.
        grader: Grader version segment.

    Returns:
        The formatted file-name string with a ``.xml`` extension.
    """
    dt = dt or datetime.datetime(2025, 1, 1, 12, 0, 0)
    return (
        f"{module}_{dt.strftime('%Y-%m-%d_%Hh%Mm%Ss')}"
        f"_{temp}C_{test_type}_{ph2}_PH2ACF_{analysis}_{grade}_{grader}.xml"
    )


def test_extract_data_from_file_name():
    """extract_data_from_file_name parses module, dt, temp, type, grade."""
    fn = potato_filename()
    d = sdb.extract_data_from_file_name(fn)
    assert d["module_name"] == "2S_18_5_NIS-12345"
    assert d["working_datetime"] == datetime.datetime(2025, 1, 1, 12, 0, 0)
    assert d["temperature"] == 20
    assert d["test_type"] == "physics"
    assert d["grade"] == "A"


def test_noise_test_diff_array():
    """noise_test_diff_array matches parsed runs inside the one-hour window."""
    import datetime as _dt

    parsed = [
        {"working_datetime": _dt.datetime(2025, 1, 1, 12, 2), "module_name": "M1"},
    ]
    U = [
        {"working_datetime": "2025-01-01 12:00", "module_id": "M1"},
        {"working_datetime": "2025-01-01 13:00", "module_id": "M1"},
    ]
    arr = sdb.noise_test_diff_array(parsed, U)
    assert arr == [(0, 0)]


def test_burnin_test_diff_array():
    """burnin_test_diff_array matches runs, incl. an open-ended stop time."""
    import datetime as _dt

    parsed = [
        {"working_datetime": _dt.datetime(2025, 1, 1, 12, 0), "module_name": "M1"},
        {"working_datetime": _dt.datetime(2025, 1, 1, 20, 0), "module_name": "M2"},
    ]
    V = [
        {
            "run_start_date_time": "2025-01-01 10:00:00",
            "run_stop_date_time": "2025-01-01 15:00:00",
            "module1L_id": "M1",
        },
        {
            "run_start_date_time": "2025-01-01 10:00:00",
            "run_stop_date_time": None,
            "module1L_id": "M2",
        },
    ]
    arr = sdb.burnin_test_diff_array(parsed, V)
    assert arr == [(0, 0)]


def test_potato_key_and_existing_keys(app_env):
    """_existing_potato_keys returns the stored row's _potato_key."""
    payload = {
        "module_name": "X",
        "working_datetime": datetime.datetime(2025, 1, 1),
        "temperature": 20,
        "test_type": "physics",
        "ph2acf_version": "v1",
        "run_type": "mod_final",
        "analysis_version": "AN1",
        "grader_version": "g1",
        "grade": "A",
        "status": "",
        "valid": True,
        "problem_type": None,
        "comment": "c",
        "dca_upload_flag": False,
        "workflow_table": None,
        "workflow_row": None,
    }
    with app_env.app.app_context():
        assert sdb._existing_potato_keys() == set()
        app_env.db.session.add(PotatoTable(**payload))
        app_env.db.session.commit()
        assert sdb._existing_potato_keys() == {sdb._potato_key(payload)}
        assert (
            app_env.db.session.query(PotatoTable).filter_by(module_name="X").count()
            == 1
        )


def test_get_potato_data(app_env):
    """get_potato_data returns an empty list on an empty PotatoTable."""
    with app_env.app.app_context():
        assert sdb.get_potato_data() == []


def test_file_from_which_test_no_match(app_env, tmp_path):
    """Non-matching dir yields no workflow table and dca_upload_flag False."""
    fn = potato_filename(dt=datetime.datetime(2025, 2, 2, 3, 4, 5))
    make_potato_xml(tmp_path / "NotUploading" / "Grader" / fn)
    with app_env.app.app_context():
        parsed = sdb.file_from_which_test(tmp_path / "NotUploading" / "Grader" / fn)
        assert parsed["workflow_table"] is None
        assert parsed["run_type"] == "mod_final"
        assert parsed["dca_upload_flag"] is False


def test_extract_data_from_file_problem_type(app_env, tmp_path):
    """Problem TYPE elements in a grade-C XML parse into the problem_type."""
    fn = potato_filename(dt=datetime.datetime(2025, 2, 2, 3, 4, 5), grade="C")
    p = tmp_path / "NotUploading" / "Grader" / fn
    make_potato_xml(p, grade="C")
    with app_env.app.app_context():
        parsed = sdb.extract_data_from_file(p)
        assert parsed["problem_type"] == "some_problem"
        assert parsed["grade"] == "C"


# ------------------ import_potato_data via route ------------------


def test_run_potato_import_route(app_env, auth_client, monkeypatch, tmp_path):
    """Import a grader XML and persist its exact Noise Test Gipht workflow reference."""
    potato_dir = tmp_path / "potatosrc" / "Grader"
    with app_env.app.app_context():
        ids = factories.seed_full_chain(app_env)
        noise = NoiseTestGiphtTable(
            hybrid_gluing_id=ids["hybrid_gluing"],
            station_id=ids["station"]["center_assembly_1"],
            user_id=ids["user"],
            date_time_id=ids["dt"],
            temp_humi_dew_id=ids["thd"],
            gipht_version="v1",
            run_type="mod_final",
            test_type="physics",
        )
        app_env.db.session.add(noise)
        app_env.db.session.commit()
        noise_id = noise.id
        working_datetime = noise.date_time.working_datetime
        module_name = noise.hybrid_gluing.module_id
    fn = potato_filename(module=module_name, dt=working_datetime)
    make_potato_xml(potato_dir / fn)

    monkeypatch.setattr(sdb, "DATA_DIRS", [str(potato_dir)])
    monkeypatch.setattr(sdb, "LOCK_FILE_PATH", str(tmp_path / "lock.json"))
    resp = auth_client.get("/run_potato_import", follow_redirects=False)
    assert resp.status_code == 302
    with app_env.app.app_context():
        potato = app_env.db.session.query(PotatoTable).one()
        assert potato.workflow_table == "NoiseTestGiphtTable"
        assert potato.workflow_row == noise_id


def test_run_potato_import_empty_dirs(app_env, auth_client, monkeypatch, tmp_path):
    """/run_potato_import with empty data dirs completes with a 302."""
    empty = tmp_path / "emptydir"
    empty.mkdir()
    monkeypatch.setattr(sdb, "DATA_DIRS", [str(empty)])
    monkeypatch.setattr(sdb, "LOCK_FILE_PATH", str(tmp_path / "lock.json"))
    resp = auth_client.get("/run_potato_import", follow_redirects=False)
    assert resp.status_code == 302


def test_full_reset_potato_table(app_env, auth_client, monkeypatch, tmp_path):
    """/full_reset_potato_table with an empty data dir completes with a 302."""
    empty = tmp_path / "emptydir2"
    empty.mkdir()
    monkeypatch.setattr(sdb, "DATA_DIRS", [str(empty)])
    monkeypatch.setattr(sdb, "LOCK_FILE_PATH", str(tmp_path / "lock.json"))
    import app as app_module

    monkeypatch.setattr(
        app_module, "RESET_LOCK_FILE_PATH", str(tmp_path / "reset.json")
    )
    resp = auth_client.get("/full_reset_potato_table", follow_redirects=False)
    assert resp.status_code == 302


def test_full_reset_potato_table_force_reparses(
    app_env, auth_client, monkeypatch, tmp_path
):
    """`?force=1` ignores the parse cache: a stale cached run_type is not reused."""
    pdir = tmp_path / "potatosrc3" / "Grader"
    fn = potato_filename(dt=datetime.datetime(2025, 8, 8, 9, 0, 0))
    make_potato_xml(pdir / fn, run_type="mod_final")
    monkeypatch.setattr(sdb, "DATA_DIRS", [str(pdir)])
    monkeypatch.setattr(sdb, "LOCK_FILE_PATH", str(tmp_path / "lock.json"))
    import app as app_module

    monkeypatch.setattr(
        app_module, "RESET_LOCK_FILE_PATH", str(tmp_path / "reset.json")
    )
    (tmp_path / "potato-parse-cache.json").write_text(
        json.dumps(
            {
                "version": sdb.POTATO_PARSE_CACHE_VERSION,
                "files": {str(pdir / fn): {"problem_type": None, "run_type": "stale"}},
            }
        )
    )
    resp = auth_client.get("/full_reset_potato_table?force=1", follow_redirects=False)
    assert resp.status_code == 302
    with app_env.app.app_context():
        assert app_env.db.session.query(PotatoTable).one().run_type == "mod_final"


def test_potato_viewer_seeded(app_env, auth_client):
    """/potato_viewer renders 200 when one potato row is seeded."""
    with app_env.app.app_context():
        app_env.db.session.add(
            PotatoTable(
                module_name="M1",
                working_datetime=datetime.datetime(2025, 1, 1),
                temperature=20,
                test_type="physics",
                ph2acf_version="v1",
                run_type="mod_final",
                analysis_version="AN1",
                grader_version="g1",
                grade="A",
                status="",
                valid=True,
                problem_type=None,
                comment=None,
                dca_upload_flag=False,
                workflow_table="BurninTestTable",
                workflow_row=1,
            )
        )
        app_env.db.session.commit()
    resp = auth_client.get("/potato_viewer")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert "Showing latest grades only" in html
    assert 'href="/potato_viewer?show_all=1"' in html


def test_potato_viewer_toggle(app_env, auth_client):
    """/potato_viewer defaults to latest grader version; show_all=1 shows all grades."""
    with app_env.app.app_context():
        app_env.db.session.add(
            PotatoTable(
                module_name="M1",
                working_datetime=datetime.datetime(2025, 1, 2),
                temperature=20,
                test_type="physics",
                ph2acf_version="v1",
                run_type="mod_final",
                analysis_version="AN1",
                grader_version="g1",
                grade="A",
                status="",
                valid=True,
                problem_type=None,
                comment=None,
                dca_upload_flag=False,
                workflow_table="BurninTestTable",
                workflow_row=1,
            )
        )
        app_env.db.session.add(
            PotatoTable(
                module_name="M1",
                working_datetime=datetime.datetime(2025, 1, 1),
                temperature=20,
                test_type="physics",
                ph2acf_version="v1",
                run_type="mod_final",
                analysis_version="AN1",
                grader_version="g2",
                grade="B",
                status="",
                valid=True,
                problem_type=None,
                comment=None,
                dca_upload_flag=False,
                workflow_table="BurninTestTable",
                workflow_row=1,
            )
        )
        app_env.db.session.commit()

    resp = auth_client.get("/potato_viewer")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert "Showing latest grades only" in html
    assert "g2" in html
    assert "g1" not in html

    resp = auth_client.get("/potato_viewer?show_all=1")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert "Showing all grades" in html
    assert 'href="/potato_viewer"' in html
    assert "g1" in html
    assert "g2" in html


# ------------------ misc routes ------------------


def test_nologin(client):
    """Anonymous /nologin redirects to /login (302)."""
    resp = client.get("/nologin", follow_redirects=False)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_secret(auth_client):
    """/secret renders 200 for an authenticated client."""
    resp = auth_client.get("/secret")
    assert resp.status_code == 200


def test_station_form_get(auth_client):
    """GET /station_form renders 200 for an authenticated client."""
    resp = auth_client.get("/station_form")
    assert resp.status_code == 200


def test_station_form_post_invalid(auth_client):
    """Empty POST re-renders /station_form with validation errors (200)."""
    resp = auth_client.post("/station_form", data={})
    assert resp.status_code == 200  # re-render with validation errors


# ------------------ user-management scripts ------------------


def test_add_user_function(app_env):
    """add_user creates an active user row with the given name."""
    import utilities.add_user as au

    with app_env.app.app_context():
        au.add_user("New User", "newuser", "Verylongpassword1!", "Verylongpassword1!")
        row = app_env.db.session.query(UserTable).filter_by(username="newuser").one()
        assert row.name == "New User"
        assert row.is_active is True


def test_reset_password_function(app_env):
    """reset_password stores a hash that verifies against the new password."""
    import utilities.reset_password as rp
    from werkzeug.security import check_password_hash

    with app_env.app.app_context():
        from tests import factories as fac

        fac.seed_user(app_env, username="pwchange")
        app_env.db.session.commit()  # reset_password opens a nested context/session
        app_env.db.session.expire_all()
        rp.reset_password("pwchange", "Anotherlongpw1!", "Anotherlongpw1!")
        row = app_env.db.session.query(UserTable).filter_by(username="pwchange").one()
        assert check_password_hash(row.password, "Anotherlongpw1!")


def test_reset_password_unknown_user(app_env, capsys):
    """reset_password for an unknown user prints a "not found" message."""
    import utilities.reset_password as rp

    with app_env.app.app_context():
        rp.reset_password("ghost", "Anotherlongpw1!", "Anotherlongpw1!")
        assert "not found" in capsys.readouterr().out


# ------------------ console __main__ blocks ------------------


def test_add_user_main_block(app_env, monkeypatch, capsys):
    """Console add_user __main__ block creates a verified, hashed user."""
    import runpy

    # CWD is tmp_path via app_env; drive the interactive console block.
    monkeypatch.setattr(
        "builtins.input",
        lambda prompt="": {
            "Enter the name: ": "Console User",
            "Enter the username: ": "consoleuser",
            "Enter the password: ": "Verylongpassword1!",
        }[prompt],
    )
    import getpass

    monkeypatch.setattr(getpass, "getpass", lambda prompt="": "Verylongpassword1!")

    runpy.run_module("utilities.add_user", run_name="__main__")
    assert "added successfully" in capsys.readouterr().out
    with app_env.app.app_context():
        row = (
            app_env.db.session.query(UserTable).filter_by(username="consoleuser").one()
        )
        assert row.name == "Console User"
        from werkzeug.security import check_password_hash

        assert check_password_hash(row.password, "Verylongpassword1!")


def test_reset_password_main_block(app_env, monkeypatch, capsys):
    """Console reset_password __main__ updates and rehashes the password."""
    import runpy

    from tests import factories as fac

    # Seed a user first (same pattern as test_reset_password_function)
    with app_env.app.app_context():
        fac.seed_user(app_env, username="pwconsole")
        app_env.db.session.commit()

    monkeypatch.setattr(
        "builtins.input",
        lambda prompt="": {
            "Enter the username: ": "pwconsole",
            "Enter the password: ": "Anotherconsolepw1!",
        }[prompt],
    )
    import getpass

    monkeypatch.setattr(getpass, "getpass", lambda prompt="": "Anotherconsolepw1!")

    runpy.run_module("utilities.reset_password", run_name="__main__")
    out = capsys.readouterr().out
    assert "Password updated for 'pwconsole' successfully" in out
    with app_env.app.app_context():
        from werkzeug.security import check_password_hash

        row = app_env.db.session.query(UserTable).filter_by(username="pwconsole").one()
        assert check_password_hash(row.password, "Anotherconsolepw1!")


def test_add_user_integrity_error(app_env, capsys):
    """Duplicate username hits the IntegrityError handler in add_user."""
    import utilities.add_user as au

    with app_env.app.app_context():
        au.add_user("New User", "dupuser", "Verylongpassword1!", "Verylongpassword1!")
        app_env.db.session.commit()
        au.add_user("New User", "dupuser", "Verylongpassword1!", "Verylongpassword1!")
    assert "integrity error" in capsys.readouterr().out.lower()


def test_add_user_unexpected_error(app_env, capsys, monkeypatch):
    """Non-Integrity failure (UserTable construction blows up) hits the
    broad except handler."""
    import utilities.add_user as au

    def boom(*a, **k):
        """Raise unconditionally, standing in for a failing UserTable."""
        raise RuntimeError("kaboom")

    monkeypatch.setattr(au, "password_checks", lambda *a: ("n", "u", "h"))
    monkeypatch.setattr(au, "UserTable", boom)
    au.add_user("n", "u", "p1", "p2")
    assert "unexpected error" in capsys.readouterr().out.lower()


def test_reset_password_error_handlers(app_env, monkeypatch, capsys):
    """IntegrityError and unexpected exceptions raised while beginning the
    update transaction hit the two except handlers in reset_password."""
    import contextlib

    import utilities.reset_password as rp
    from sqlalchemy.exc import IntegrityError
    from tests import factories as fac

    with app_env.app.app_context():
        fac.seed_user(app_env, username="errcase")
        app_env.db.session.commit()

    def raising_begin(exc):
        """Return a callable yielding a context manager that raises ``exc``."""

        @contextlib.contextmanager
        def cm():
            """Context manager body that raises before yielding."""
            raise exc
            yield  # pragma: no cover

        return cm()

    monkeypatch.setattr(rp, "password_checks", lambda *a: ("n", "u", "h"))
    monkeypatch.setattr(
        app_env.db.session,
        "begin",
        lambda: raising_begin(IntegrityError("stmt", {}, Exception("dup"))),
    )
    rp.reset_password("errcase", "Anotherlongpw1!", "Anotherlongpw1!")
    assert "integrity error" in capsys.readouterr().out.lower()

    monkeypatch.setattr(
        app_env.db.session, "begin", lambda: raising_begin(RuntimeError("kaboom"))
    )
    rp.reset_password("errcase", "Anotherlongpw1!", "Anotherlongpw1!")
    assert "unexpected error" in capsys.readouterr().out.lower()
