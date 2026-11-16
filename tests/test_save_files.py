import io
import os


from utilities import save_files
from werkzeug.datastructures import FileStorage


def make_file(name, content=b"data"):
    return FileStorage(stream=io.BytesIO(content), filename=name)


def test_save_single_file_with_extension(app_env):
    f = make_file("a b.txt")
    out = save_files.save_single_file(f, "sub1")
    assert out is not None
    assert out.startswith("a_b") and out.endswith(".txt")
    # File landed under tmp DATABASE/UPLOADS (CWD-isolated by app_env)
    saved = os.listdir("DATABASE/UPLOADS/sub1")
    assert any(fn == out for fn in saved)


def test_save_single_file_no_extension(app_env):
    f = make_file("plainname")
    out = save_files.save_single_file(f, "sub2")
    assert out is not None
    assert out.startswith("plainname_")


def test_save_single_file_date_time_directory(app_env):
    f = make_file("c.txt")
    out = save_files.save_single_file(f, "sub3", date_time_directory="2025-01-01")
    assert out == "2025-01-01/c.txt"
    assert os.path.exists(os.path.join("DATABASE/UPLOADS/sub3/2025-01-01/c.txt"))


def test_save_single_file_empty_filename(app_env):
    f = make_file("")
    assert save_files.save_single_file(f, "sub4") is None
    assert save_files.save_single_file(None, "sub4") is None


def test_save_single_file_save_error(app_env, monkeypatch):
    f = make_file("bad.txt")

    def boom(path):
        raise OSError("disk full")

    monkeypatch.setattr(FileStorage, "save", boom)
    assert save_files.save_single_file(f, "sub5") is None


def test_save_multi_files(app_env):
    files = [make_file("one.txt"), make_file("two.txt")]
    out = save_files.save_multi_files(files, "multi1")
    assert out is not None
    assert "," in out
    names = out.split(",")
    for n in names:
        assert os.path.exists(os.path.join("DATABASE/UPLOADS/multi1", n))


def test_save_multi_files_with_empty_filename_skipped(app_env):
    files = [make_file("one.txt"), make_file("")]
    out = save_files.save_multi_files(files, "multi2")
    assert out is not None
    assert len(out.split(",")) == 1


def test_save_multi_files_none_and_empty(app_env):
    assert save_files.save_multi_files(None, "multi3") is None
    assert save_files.save_multi_files([], "multi3") is None


def test_save_multi_files_save_error(app_env, monkeypatch):
    files = [make_file("x.txt")]

    def boom(path):
        raise OSError("boom")

    monkeypatch.setattr(FileStorage, "save", boom)
    assert save_files.save_multi_files(files, "multi4") is None


def test_save_multi_files_date_directory(app_env):
    files = [make_file("a.txt"), make_file("b.txt")]
    out = save_files.save_multi_files(files, "multi5", date_time_directory="d1")
    assert out == "d1/a.txt,d1/b.txt"


def test_save_multi_request_files(app_env):
    from werkzeug.datastructures import ImmutableMultiDict

    d = ImmutableMultiDict(
        [("file1", make_file("r1.txt")), ("file1", make_file("r2.txt"))]
    )
    out = save_files.save_multi_request_files(d, "req1")
    assert out is not None
    assert len(out.split(",")) == 2
    for n in out.split(","):
        assert os.path.exists(os.path.join("DATABASE/UPLOADS/req1", n))


def test_save_multi_request_files_empty(app_env):
    from werkzeug.datastructures import ImmutableMultiDict

    d = ImmutableMultiDict([("file1", make_file(""))])
    assert save_files.save_multi_request_files(d, "req2") is None


def test_save_multi_request_files_error(app_env, monkeypatch):
    from werkzeug.datastructures import ImmutableMultiDict

    d = ImmutableMultiDict([("file1", make_file("e.txt"))])

    def boom(path):
        raise OSError("boom")

    monkeypatch.setattr(FileStorage, "save", boom)
    assert save_files.save_multi_request_files(d, "req3") is None


def test_save_multi_files_no_extension(app_env):
    out = save_files.save_multi_files([make_file("noext")], "sub")
    assert out is not None and out.endswith("noext") or ".noext" not in out


def test_save_multi_request_files_no_extension(app_env):
    from werkzeug.datastructures import ImmutableMultiDict

    files = ImmutableMultiDict([("k", make_file("bare"))])
    out = save_files.save_multi_request_files(files, "sub2")
    assert out and "bare" in out


def test_save_multi_request_files_date_dir_no_extension(app_env):
    from werkzeug.datastructures import ImmutableMultiDict

    files = ImmutableMultiDict([("k", make_file("bare2"))])
    out = save_files.save_multi_request_files(files, "sub3", "dt_dir")
    assert out and out.startswith("dt_dir/")
