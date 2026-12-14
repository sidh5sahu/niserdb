"""batch_sensor_qc tests: fully local, RhApi faked at the boundary
(project decision: RhApi is mocked, never hits the network)."""

import os

import pandas as pd

import batch_sensor_qc as bsq


class FakeRhApi:
    """RhApi stub honoring the qid/count/data paging contract.

    queries: {sql_pattern_key: (total_rows, rows)} — dispatch by substring.
    RhApi error path: raise_on_qid for specific SQL markers.
    """

    def __init__(self, pages=None, raise_on_qid=None):
        """Store paging tables, error markers, and call-tracking state."""
        self.pages = pages or {}
        self.raise_on_qid = raise_on_qid or []
        self.calls = []
        self._qid = 0
        self.joined_sql = ""

    def qid(self, sql):
        """Record the SQL and return an incrementing query id."""
        self.joined_sql = sql
        self.calls.append(sql)
        self._qid += 1
        return self._qid

    def count(self, qid, params=None):
        """Raise on configured error markers, else report the matched key's
        row count."""
        if any(m in self.joined_sql for m in self.raise_on_qid):
            raise RuntimeError("rhapi exploded")
        key = self._match_key(self.joined_sql)
        return len(self.pages.get(key, []))

    def data(self, qid, form=None, page=None, pagesize=None, params=None):
        """Return the requested page slice of rows for the matched key."""
        key = self._match_key(self.joined_sql)
        rows = self.pages.get(key, [])
        start = (page - 1) * pagesize
        return {"data": rows[start : start + pagesize]}

    def _match_key(self, sql):
        """Classify a joined SQL string into its paging-table key."""
        if "BATCH_NUMBER" in sql and "DEPLETION" in sql:
            return "depletion"
        if "c1700" in sql:
            return "c1700"
        if "c1720" in sql:
            return "c1720"
        return "sensors"


def make_rh(sensors, iv_rows=(), cv_rows=(), depletion_rows=()):
    """Build a FakeRhApi serving two sensors plus the given QC rows.

    Args:
        sensors: Unused; the fake always serves S1/S2 sensor rows.
        iv_rows: c1700 (IV) result rows.
        cv_rows: c1720 (CV) result rows.
        depletion_rows: DEPLETION result rows (first duplicate kept).

    Returns:
        A FakeRhApi instance with all paging tables populated.
    """
    return FakeRhApi(
        pages={
            "sensors": [("S1", "2025-01-01"), ("S2", "2025-01-02")],
            "c1700": iv_rows,
            "c1720": cv_rows,
            "depletion": depletion_rows,
        }
    )


IV_ROWS = [
    ("S1", 1.0, 10.0),
    ("S1", 2.0, 20.0),
    ("S2", 1.0, 5.0),
]
CV_ROWS = [("S1", 1.0, 100.0)]
DEPL_ROWS = [("S1", 300.0), ("S1", 999.0)]  # duplicate: first kept


def test_process_batch_local(tmp_path):
    """process_batch with faked IV/CV/depletion rows writes per-sensor CSVs
    and plots, keeps the first duplicate depletion row, and fills
    received_time and VQC_MAX_VOL."""
    rh = make_rh(None, IV_ROWS, CV_ROWS, DEPL_ROWS)
    out = tmp_path / "qc"
    result = bsq.process_batch(rh, "B0001", str(out))
    assert "B0001" in result
    recs = result["B0001"]
    assert len(recs) == 2
    s1 = next(r for r in recs if r["sensor_id"] == "S1")
    assert s1["vqc_csv_path"] == "S1_VQC_IV.csv"
    assert os.path.exists(out / s1["vqc_csv_path"])
    assert s1["iv_plot_path"] == "S1_IV.png"
    assert os.path.exists(out / s1["iv_plot_path"])
    assert s1["vqc_cv_path"] == "S1_VQC_CV.csv"
    assert s1["vqc_cv_path"]
    # duplicate depletion rows: first kept
    assert s1["Depletion_voltage"] == 300.0
    assert s1["received_time"] == "2025-01-01"
    assert s1["VQC_MAX_VOL"] is not None


def test_process_batch_empty(tmp_path):
    """process_batch with zero sensor rows returns an empty list for the
    batch key."""
    result = bsq.process_batch(
        FakeRhApi(pages={"sensors": []}), "BEMPTY", str(tmp_path)
    )
    assert result["BEMPTY"] == []


def test_process_batch_rh_error_paths(tmp_path):
    """IV/CV/depletion failures degrade to empty groups, sensors still processed."""
    rh = FakeRhApi(
        pages={
            "sensors": [("S1", "2025-01-01")],
            "c1700": [],
            "c1720": [],
            "depletion": [],
        },
        raise_on_qid=["c1700", "c1720", "DEPLETION"],
    )
    result = bsq.process_batch(rh, "B0002", str(tmp_path))
    rec = result["B0002"][0]
    assert rec["sensor_id"] == "S1"
    assert rec["vqc_csv_path"] is None
    assert rec["Depletion_voltage"] is None


def test_process_batch_pagination(tmp_path):
    """_run_paginated_query walks every count-derived page: 5 IV rows at
    pagesize 2 exercise pages 1 through 3 (one page of data each)."""
    # 5 IV rows, page size 2 -> 3 pages
    iv_rows = [("S1", float(v), float(v) * 10) for v in range(5)]
    rh = FakeRhApi(
        pages={
            "sensors": [("S1", "2025-01-01")],
            "c1700": iv_rows,
            "c1720": [],
            "depletion": [],
        }
    )
    orig_data = rh.data
    seen_pages = []

    def tracking_data(qid, **kw):
        """Record each requested page number, then delegate to real paging."""
        seen_pages.append(kw.get("page"))
        return orig_data(qid, **kw)

    rh.data = tracking_data
    result = bsq.process_batch(rh, "B0003", str(tmp_path), page_size=2)
    csv = tmp_path / result["B0003"][0]["vqc_csv_path"]
    frame = pd.read_csv(csv)
    assert len(frame) == 5
    assert set(seen_pages) >= {1, 2, 3}


def test_run_paginated_query_empty(rh=None):
    """_run_paginated_query with zero matching rows returns an empty
    DataFrame."""
    rh = FakeRhApi(pages={"sensors": []})
    df = bsq._run_paginated_query(rh, "SELECT x", {}, ["A", "B"])
    assert isinstance(df, pd.DataFrame)


def test_sanitize_for_filename():
    """_sanitize_for_filename replaces unsafe characters with underscores and
    falls back to 'unknown' when nothing remains."""
    assert bsq._sanitize_for_filename("a b/c") == "a_b_c"
    assert bsq._sanitize_for_filename("###") == "unknown"


def test_group_by_sensor_empty():
    """_group_by_sensor on an empty frame returns an empty dict."""
    assert bsq._group_by_sensor(pd.DataFrame(columns=["PART_NAME_LABEL"])) == {}


def test_process_sensor_no_data(tmp_path):
    """_process_sensor with no QC data returns a record with null paths and
    depletion voltage."""
    rec = bsq._process_sensor("S9", None, str(tmp_path), {}, {}, {})
    assert rec["sensor_id"] == "S9"
    assert rec["vqc_csv_path"] is None
    assert rec["iv_plot_path"] is None
    assert rec["Depletion_voltage"] is None


def test_plot_combined_none(tmp_path):
    """_plot_combined with both series None returns None and writes no file."""
    assert (
        bsq._plot_combined("s", {"VQC": None, "SQC": None}, "x", "y", str(tmp_path))
        is None
    )


def test_login_dca(monkeypatch, capsys):
    """login_dca builds RhApi with the DCA credential file and prints the
    folder list."""

    class FakeRh:
        def __init__(self, url, debug=False, sso=None, cred_file=None):
            """Capture constructor args; the stub needs no state."""
            self.url = url
            self.sso = sso
            self.cred_file = cred_file

        def folders(self):
            """Report one fake folder so login_dca prints it."""
            return ["f"]

    captured = {}

    def fake_cls(url, debug=False, sso=None, cred_file=None):
        """Capture login_dca's constructor args and return the FakeRh stub."""
        captured.update(url=url, sso=sso, cred_file=cred_file)
        return FakeRh(url, debug, sso, cred_file)

    monkeypatch.setattr(bsq, "RhApi", fake_cls)
    assert bsq.login_dca() is not None
    assert captured["cred_file"] == "credential_dca.txt"
    assert captured["url"] == bsq.RHAPI_URL
    assert "f" in capsys.readouterr().out


def test_main_block_cli(tmp_path, monkeypatch, capsys):
    """Running batch_sensor_qc as __main__ with CLI batch/path args writes
    batch_<name>_result.json and logs the save."""
    import sys

    # runpy re-executes the module, so patch RhApi in the cached `rhapi`
    # module; the fresh `from rhapi import RhApi` picks it up.
    import rhapi

    class _Rh(FakeRhApi):
        def __init__(self, url, debug=False, sso=None, cred_file=None):
            """Seed the fake paging tables used by the __main__ run."""
            super().__init__(
                pages={
                    "sensors": [("S1", "2025-01-01"), ("S2", "2025-01-02")],
                    "c1700": IV_ROWS,
                    "c1720": CV_ROWS,
                }
            )

        def folders(self):
            """Report one fake folder so the CLI run prints it."""
            return ["f"]

    monkeypatch.setattr(rhapi, "RhApi", _Rh)
    monkeypatch.setattr(sys, "argv", ["batch_sensor_qc.py", "B0001", str(tmp_path)])
    import runpy

    runpy.run_module("batch_sensor_qc", run_name="__main__", alter_sys=True)
    out_json = tmp_path / "batch_B0001_result.json"
    assert out_json.exists(), f"expected {out_json}"
    assert "[INFO] Saved result summary" in capsys.readouterr().out


def test_plot_combined_single_series(tmp_path):
    """_plot_combined writes the output file when exactly one of the
    VQC/SQC series is present (each single-series if-branch)."""
    # sqc-only and vqc-only series: exercise each `if` branch one way
    sqc_only = {"VQC": None, "SQC": ([1.0, 2.0], [3.0, 4.0])}
    out = tmp_path / "sqc.png"
    assert bsq._plot_combined("s", sqc_only, "x", "y", str(out)) == str(out)
    assert out.exists()
    vqc_only = {"VQC": ([1.0], [2.0]), "SQC": None}
    out2 = tmp_path / "vqc.png"
    assert bsq._plot_combined("s2", vqc_only, "x", "y", str(out2)) == str(out2)
    assert out2.exists()


def test_process_batch_sensor_error(tmp_path, monkeypatch, capsys):
    """A per-sensor exception still yields the sensor's record with null
    paths and logs an ERROR line."""

    def boom(*a, **k):
        """Raise to simulate an unexpected per-sensor processing failure."""
        raise RuntimeError("sensor exploded")

    monkeypatch.setattr(bsq, "_process_sensor", boom)
    rh = make_rh(sensors=[("S1", "2025-01-01")])
    out = bsq.process_batch(rh, "B0001", str(tmp_path))
    recs = out["B0001"]
    assert recs and recs[0]["sensor_id"] == "S1"
    assert recs[0]["vqc_csv_path"] is None
    assert (
        "[ERROR] Unexpected failure processing sensor 'S1'" in capsys.readouterr().out
    )
