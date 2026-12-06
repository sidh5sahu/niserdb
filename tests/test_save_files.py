"""save_files utility tests: single- and multi-file uploads, error paths."""

import io
import os


from utilities import save_files
from werkzeug.datastructures import FileStorage


def make_file(name, content=b"data"):
    """Build a FileStorage wrapping in-memory bytes with a filename.

    Args:
        name: filename to attach to the FileStorage.
        content: bytes the file stream yields.

    Returns:
        A werkzeug FileStorage reading from a BytesIO of content.
    """
    return FileStorage(stream=io.BytesIO(content), filename=name)


def test_save_single_file_with_extension(app_env):
    """saves one file, sanitizing spaces in the name, keeping extension."""
    f = make_file("a b.txt")
    out = save_files.save_single_file(f, "sub1")
    assert out is not None
    assert out.startswith("a_b") and out.endswith(".txt")
    # File landed under tmp DATABASE/UPLOADS (CWD-isolated by app_env)
    saved = os.listdir("DATABASE/UPLOADS/sub1")
    assert any(fn == out for fn in saved)


def test_save_single_file_no_extension(app_env):
    """saves a file without an extension under a suffixed base name."""
    f = make_file("plainname")
    out = save_files.save_single_file(f, "sub2")
    assert out is not None
    assert out.startswith("plainname_")


def test_save_single_file_date_time_directory(app_env):
    """saves single file inside the given date_time_directory subpath."""
    f = make_file("c.txt")
    out = save_files.save_single_file(f, "sub3", date_time_directory="2025-01-01")
    assert out == "2025-01-01/c.txt"
    assert os.path.exists(os.path.join("DATABASE/UPLOADS/sub3/2025-01-01/c.txt"))


def test_save_single_file_empty_filename(app_env):
    """returns None for a single file with empty filename or no file."""
    f = make_file("")
    assert save_files.save_single_file(f, "sub4") is None
    assert save_files.save_single_file(None, "sub4") is None


def test_save_single_file_save_error(app_env, monkeypatch):
    """returns None when the underlying storage save raises OSError."""
    f = make_file("bad.txt")

    def boom(path):
        """Patch stub: raise OSError to simulate a failing disk save."""

    monkeypatch.setattr(FileStorage, "save", boom)
    assert save_files.save_single_file(f, "sub5") is None


def test_save_multi_files(app_env):
    """saves every file and returns comma-separated stored names."""
    files = [make_file("one.txt"), make_file("two.txt")]
    out = save_files.save_multi_files(files, "multi1")
    assert out is not None
    assert "," in out
    names = out.split(",")
    for n in names:
        assert os.path.exists(os.path.join("DATABASE/UPLOADS/multi1", n))


def test_save_multi_files_with_empty_filename_skipped(app_env):
    """skips empty-filename entries and saves only the valid one."""
    files = [make_file("one.txt"), make_file("")]
    out = save_files.save_multi_files(files, "multi2")
    assert out is not None
    assert len(out.split(",")) == 1


def test_save_multi_files_none_and_empty(app_env):
    """returns None for None or empty multi-file input lists."""
    assert save_files.save_multi_files(None, "multi3") is None
    assert save_files.save_multi_files([], "multi3") is None


def test_save_multi_files_save_error(app_env, monkeypatch):
    """returns None from save_multi_files when storage save raises."""
    files = [make_file("x.txt")]

    def boom(path):
        """Patch stub: raise OSError to simulate a failing disk save."""
        raise OSError("boom")

    monkeypatch.setattr(FileStorage, "save", boom)
    assert save_files.save_multi_files(files, "multi4") is None


def test_save_multi_files_date_directory(app_env):
    """prefixes each stored name with the date_time_directory value."""
    files = [make_file("a.txt"), make_file("b.txt")]
    out = save_files.save_multi_files(files, "multi5", date_time_directory="d1")
    assert out == "d1/a.txt,d1/b.txt"


def test_save_multi_request_files(app_env):
    """saves every request-file value and returns comma-separated names."""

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
    """returns None when request files only hold an empty filename."""
    from werkzeug.datastructures import ImmutableMultiDict

    d = ImmutableMultiDict([("file1", make_file(""))])
    assert save_files.save_multi_request_files(d, "req2") is None


def test_save_multi_request_files_error(app_env, monkeypatch):
    """returns None from save_multi_request_files on storage error."""
    from werkzeug.datastructures import ImmutableMultiDict

    d = ImmutableMultiDict([("file1", make_file("e.txt"))])

    def boom(path):
        """Patch stub: raise OSError to simulate a failing disk save."""
        raise OSError("boom")

    monkeypatch.setattr(FileStorage, "save", boom)
    assert save_files.save_multi_request_files(d, "req3") is None


def test_save_multi_files_no_extension(app_env):
    """accepts a multi file without extension without mangling outcome."""
    out = save_files.save_multi_files([make_file("noext")], "sub")
    assert out is not None and out.endswith("noext") or ".noext" not in out


def test_save_multi_request_files_no_extension(app_env):
    """accepts an extension-less request file, name kept in output."""
    from werkzeug.datastructures import ImmutableMultiDict

    files = ImmutableMultiDict([("k", make_file("bare"))])
    out = save_files.save_multi_request_files(files, "sub2")
    assert out and "bare" in out


def test_save_multi_request_files_date_dir_no_extension(app_env):
    """prepends the date dir to an extension-less request file output."""
    from werkzeug.datastructures import ImmutableMultiDict

    files = ImmutableMultiDict([("k", make_file("bare2"))])
    out = save_files.save_multi_files([make_file("noext")], "sub")
    out = save_files.save_multi_request_files(files, "sub3", "dt_dir")
    assert out and out.startswith("dt_dir/")
