"""Authenticated Potato result details, artifact selection, and viewer links."""

import json
import re
from datetime import datetime, timedelta
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
from xml.etree.ElementTree import Element, ElementTree, SubElement

import pytest
from bs4 import BeautifulSoup

from database_tables import (
    BurninTestTable,
    HybridGluingTable,
    NoiseTestGiphtTable,
    PotatoTable,
)
from tests import factories
from utilities.potato_grade_help import _BASE_HELP, grade_help
from utilities.potato_analysis_details import _REGISTRY, grader_stem

MODULE_A = "2S_18_5_NIS-11111"
MODULE_B = "2S_18_6_NIS-22222"
TEST_TIME = datetime(2025, 2, 3, 4, 5, 6)
GRADE_LINK = 'a[href^="/potato_analysis_details/"]'
GRADER_NOTICE = "Grading XML unavailable."
ANALYSIS_NOTICE = "Analysis XML unavailable."
ROOT_NOTICE = "ROOT file unavailable."
AMBIGUOUS_NOTICE = "Multiple Potato artifact names match this result."


@pytest.fixture(autouse=True)
def potato_dir(monkeypatch, tmp_path):
    directory = tmp_path / "potato"
    monkeypatch.setenv("POTATODIR", str(directory))
    for kind in ("GRADER", "ANALYZER", "TEST_OUTPUT", "DROPBOX", "NEED_REVIEW"):
        monkeypatch.delenv(f"{kind}_FILES_DIR", raising=False)
        monkeypatch.delenv(f"NOT_UPLOADING_{kind}_FILES_DIR", raising=False)
    return directory


def _potato(env, **overrides):
    fields = dict(
        module_name=MODULE_A,
        working_datetime=TEST_TIME,
        temperature=22,
        test_type="2SfullTest",
        ph2acf_version="v6-32",
        run_type="mod_final",
        analysis_version="v0-23",
        grader_version="v0-25",
        grade="B",
        status="Graded",
        valid=True,
        dca_upload_flag=True,
    )
    row = PotatoTable(**(fields | overrides))
    env.db.session.add(row)
    env.db.session.flush()
    return row


def _paths(directory, row, temp, *, root_dir="TestOutput"):
    stem = (
        f"{row.module_name}_{row.working_datetime:%Y-%m-%d_%Hh%Mm%Ss}_"
        f"{temp}C_{row.test_type}_{row.ph2acf_version}"
    )
    analysis = f"{stem}_ANALYSIS_{row.analysis_version}"
    data_dir = (
        directory / "NotUploading"
        if root_dir.startswith("NotUploading/")
        else directory
    )
    return SimpleNamespace(
        root=directory / root_dir / f"{stem}.root",
        analysis=data_dir / "Analyzer" / f"{analysis}.xml",
        grader=data_dir / "Grader" / f"{analysis}_{row.grade}_{row.grader_version}.xml",
    )


def _put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _xml(path, fields, *, root_name, hybrids=(), chips=(), kind="2S Module"):
    root = Element("ROOT")
    module = SubElement(root, "DATA_SET")
    SubElement(SubElement(module, "PART"), "KIND_OF_PART").text = kind

    def add_data(scope, rows):
        for fields in rows:
            data = SubElement(scope, "DATA")
            for key, value in fields.items():
                SubElement(data, key).text = value

    add_data(module, ({"ROOT_FILE": root_name} | fields,))
    if hybrids or chips:
        hybrid = SubElement(SubElement(module, "CHILD_DATA_SET"), "DATA_SET")
        add_data(hybrid, hybrids)
        if chips:
            chip = SubElement(SubElement(hybrid, "CHILD_DATA_SET"), "DATA_SET")
            add_data(chip, chips)
    path.parent.mkdir(parents=True, exist_ok=True)
    ElementTree(root).write(path, encoding="utf-8")


def _detail(row):
    return f"/potato_analysis_details/{grader_stem(row)}"


def _raw(row):
    return f"/potato_root_file/{grader_stem(row)}"


def _download(row, kind):
    return f"/potato_download/{grader_stem(row)}/{kind}"


def _html(response):
    assert response.status_code == 200
    return BeautifulSoup(response.data, "html.parser")


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split())


def _module_row(page):
    heading = page.find(
        "h1", string=lambda s: s and s.strip() == "Potato Analysis Details"
    )
    return _text(heading.parent.find_next_sibling("p"))


def _metadata(page):
    # Locate the model-order metadata list without depending on presentation classes.
    for li in page.select("ul > li"):
        if _text(li).partition(":")[0].strip() == "Working Date and Time":
            entries = [
                _text(item).split(":", 1)
                for item in li.parent.find_all("li", recursive=False)
            ]
            return {label.strip(): value.strip() for label, value in entries}
    pytest.fail("Missing Potato metadata list")


def _measurement_groups(page):
    return {
        body["data-measurement"]: body
        for body in page.select("tbody[data-measurement]")
    }


def test_every_registered_grade_has_threshold_help():
    for key in _REGISTRY:
        help_obj = grade_help(key)
        assert help_obj is not None, f"Missing help for {key}"
        assert help_obj.weight > 0
        assert help_obj.cuts
        for line in help_obj.cuts:
            assert line

    for key, help_obj in _BASE_HELP.items():
        assert help_obj.cuts, f"Base help {key} has no cuts"
    assert grade_help("NOT_A_REAL_GRADE") is None
    assert grade_help("CIC_LPGBT_SLVS9_POL0_STR1_L1") is None
    assert grade_help("CIC_LPGBT_SLVS1_POL0") is None
    assert grade_help("CIC_LPGBT_SLVS1_POL0_L1_STUB") is None


def test_slvs_help_uses_setting_weights():

    # SLVS1
    h1 = grade_help("FEHR_CIC_LPGBT_SLVS1_POL1_STR7_L1")
    assert h1.weight == 10
    assert h1.must_pass is False
    assert any("longest good phase chain" in line for line in h1.cuts)

    # SLVS3 MUST PASS
    h3 = grade_help("FEHL_CIC_LPGBT_SLVS3_POL0_STR4_STUB")
    assert h3.weight == 80
    assert h3.must_pass is True

    # SLVS5 MUST PASS
    h5 = grade_help("CIC_LPGBT_SLVS5_POL1_STR7_L1")
    assert h5.weight == 100
    assert h5.must_pass is True


def test_all_a_help_survives_the_empty_default(app_env, auth_client, potato_dir):
    row = _potato(app_env, grade="A")
    paths = _paths(potato_dir, row, 22)
    _xml(paths.grader, {"LV_CURR": "A"}, root_name=paths.root.name)
    _put(paths.root, b"ROOT")
    response = auth_client.get(_detail(row))
    page = _html(response)
    assert page.select_one(".potato-grade-help-note") is not None
    assert page.select_one("table") is None
    assert "Hover the ?" in page.get_text()


def _assert_grade(group, grade, variant=None):
    rows = group.find_all("tr", recursive=False)
    first, *rest = rows
    measurement, analysis, letter = first.find_all(["th", "td"], recursive=False)
    assert measurement["scope"] == "rowgroup"
    assert analysis.name == letter.name == "td"
    assert int(measurement["rowspan"]) == int(letter["rowspan"]) == len(rows)
    assert _text(letter.select_one(".potato-grade-letter")) == grade
    help_span = letter.select_one(".filter-help")
    assert help_span is not None
    assert help_span["data-tooltip"]
    assert help_span["tabindex"] == "0"
    assert {"text-center", "align-middle"} <= set(letter.get("class", []))
    for row in rows:
        assert {cls for cls in row.get("class", []) if cls.startswith("table-")} == (
            {variant} if variant else set()
        )
    for row in rest:
        assert [cell.name for cell in row.find_all(["th", "td"], recursive=False)] == [
            "td"
        ]


def _analysis_cells(group):
    return [
        row.find("td", recursive=False) for row in group.find_all("tr", recursive=False)
    ]


def _analysis_values(group):
    return [_text(cell).rpartition(":")[2].strip() for cell in _analysis_cells(group)]


def _open_root(page):
    return page.find(
        "a", string=lambda value: value and value.strip() == "Open ROOT in JSROOT"
    )


def _graph_rule(client, anchor, row):
    page = _html(client.get(anchor["href"]))
    assert page.select_one("#plot-links") is not None
    assert page.select_one("#simpleGUI") is None
    assert page.select_one("#potato-root-drawing") is not None
    browse = page.find("a", string=lambda s: s and s.strip() == "Browse full ROOT file")
    assert browse["href"] == _detail(row) + "/root"
    calls = [
        match.group(1)
        for script in page.select('script[type="module"]')
        if (
            match := re.search(
                r"\bawait\s+showPotatoGraph\s*\((.*?)\)\s*;", script.string or "", re.S
            )
        )
    ]
    (arguments,) = calls
    root_url, rule = json.loads(f"[{arguments}]")
    assert root_url == _raw(row)
    return rule


def test_detail_projects_exact_grader_and_analysis_scopes(
    app_env, auth_client, potato_dir
):
    row = _potato(
        app_env,
        run_type="inc_mod_final",
        valid=False,
        dca_upload_flag=False,
        problem_type="Power consumption",
        comment="Reviewed manually",
        workflow_table="NoiseTestGiphtTable",
        workflow_row=73,
    )
    newer = _potato(app_env, grader_version="v0-26", dca_upload_flag=False)
    app_env.db.session.commit()
    files = _paths(potato_dir, row, "+22", root_dir="NotUploading/Dropbox")
    decoy = _paths(potato_dir, newer, "+22", root_dir="NotUploading/Dropbox")
    _xml(decoy.grader, {"SENSOR_TEMP": "F"}, root_name=decoy.root.name)
    _xml(
        files.grader,
        {
            "LV_CURR": " B ",
            "PED_RMS": "C",
            "LV_POWER": "D",
            "HV_CURR_350V": "F",
            "NOISE_RMS": "M",
            "HV_CURR_200V": " ",
            "PED_AVG": "N/A",
            "FEHR_SSA_MPA_P_MATCH_L1": "C",
            "TYPE": "Power consumption",
            "FEHR_OVERALL": "B",
            "FEHL_OVERALL": "C",
            "IV_BREAKDOWN": "A",
            "NOISE_AVG": "A",
            "FEHL_NOISE_AVG": "A",
            "FEHL_CH_OCC_0P5MIP": "B",
            "FEHL_CIC_LPGBT_P_MATCH_STUB": "C",
            "FEHL_CIC_LPGBT_PH_AL_STUB": "A",
        },
        root_name=files.root.name,
    )
    _xml(
        files.analysis,
        {
            "LV_CURR_MOD_UNCON_A": " 0 ",
            "LV_CURR_MOD_CON_A": "0.5",
            "LV_CURR_MOD_END_TEST_A": "0.00",
            "HV_CURR_350V_UA": "35.7",
            "IV_BREAKDOWN_V": "601",
            "PED_RMS": "11.1",
            "TEMP_C": "21.1",
            "NOISE_AVG_TOP": "31.1",
            "NOISE_AVG_BOT": "31.2",
            "NOISE_AVG": "31.3",
            "CH_OCC_0P5MIP_N_BAD": "999",
            "CIC_LPGBT_P_MATCH_ERR_STUB0": "999",
            **{
                f"CIC_LPGBT_PH_AL_EFF_FEHL_STUB{lane}": f"0.9{lane}"
                for lane in range(6)
            },
        },
        root_name=files.root.name,
        hybrids=(
            {
                "HYB_SIDE": "Right",
                "PED_RMS": "111.1",
                "NOISE_AVG_TOP": "131.1",
                "CIC_LPGBT_P_MATCH_ERR_STUB0": "999",
            },
            {
                "HYB_SIDE": "Left",
                "PED_RMS": "211.1",
                "NOISE_AVG_TOP": "231.1",
                "NOISE_AVG_BOT": "231.2",
                "NOISE_AVG": "231.3",
                "CH_OCC_0P5MIP_N_BAD": "999",
                **{
                    f"CIC_LPGBT_P_MATCH_ERR_STUB{lane}": str(20 + lane)
                    for lane in range(6)
                },
                **{
                    f"CIC_LPGBT_P_MATCH_NBITS_STUB{lane}": str(200 + lane)
                    for lane in range(6)
                },
            },
        ),
        chips=(
            {
                "HYB_SIDE": "Left",
                "CHIP_TYPE": "CBC",
                "CHIP_POS_HYB": "7",
                "CH_OCC_0P5MIP_N_BAD": "71",
            },
            {
                "HYB_SIDE": "Right",
                "CHIP_TYPE": "CBC",
                "CHIP_POS_HYB": "2",
                "CH_OCC_0P5MIP_N_BAD": "999",
            },
            {
                "HYB_SIDE": "Left",
                "CHIP_TYPE": "MPA",
                "CHIP_POS_HYB": "4",
                "CH_OCC_0P5MIP_N_BAD": "999",
            },
            {
                "HYB_SIDE": "Left",
                "CHIP_TYPE": "CBC",
                "CHIP_SERIAL": "left-serial",
                "CH_OCC_0P5MIP_N_BAD": "12",
            },
        ),
    )
    _put(files.root, b"root bytes")

    page = _html(auth_client.get(_detail(row) + "?show_all=1"))
    assert (
        _module_row(page)
        == f"{MODULE_A} · 2SfullTest · inc_mod_final · Overall grade: B · FEHR overall: B · FEHL overall: C"
    )
    for grade, variant in zip(
        page.select("p.lead span strong"),
        ("table-warning", "table-danger"),
        strict=True,
    ):
        assert variant in grade["class"]
    meta = _metadata(page)
    assert list(meta) == [
        "Working Date and Time",
        "Temperature (°C)",
        "Ph2ACF Version",
        "Analysis Version",
        "Grader Version",
        "Problem Type",
        "DCA Uploaded",
        "Workflow",
    ]
    assert datetime.fromisoformat(meta.pop("Working Date and Time")) == TEST_TIME
    assert meta.pop("DCA Uploaded").lower() == "false"
    assert meta == {
        "Temperature (°C)": "22",
        "Ph2ACF Version": "v6-32",
        "Analysis Version": "v0-23",
        "Grader Version": "v0-25",
        "Problem Type": "Power consumption",
        "Workflow": "NoiseTestGiphtTable,73",
    }
    groups = _measurement_groups(page)
    assert list(groups) == [
        "LV_CURR",
        "PED_RMS",
        "LV_POWER",
        "HV_CURR_350V",
        "IV_BREAKDOWN",
        "NOISE_AVG",
        "FEHL_NOISE_AVG",
        "FEHL_CH_OCC_0P5MIP",
        "FEHL_CIC_LPGBT_P_MATCH_STUB",
        "FEHL_CIC_LPGBT_PH_AL_STUB",
    ]
    table = groups["LV_CURR"].find_parent("table")
    assert [_text(th) for th in table.select("thead th")] == [
        "Measurement",
        "Analysis",
        "Grade",
    ]
    for key, grade, variant, values in (
        ("LV_CURR", "B", "table-warning", ["0", "0.5"]),
        ("PED_RMS", "C", "table-danger", ["11.1"]),
        ("LV_POWER", "D", "table-primary", ["—", "0.00"]),
        ("HV_CURR_350V", "F", "table-dark", ["35.7"]),
        ("IV_BREAKDOWN", "A", None, ["601"]),
        ("NOISE_AVG", "A", None, ["31.1", "31.2", "21.1"]),
        ("FEHL_NOISE_AVG", "A", None, ["231.1", "231.2", "21.1"]),
        ("FEHL_CH_OCC_0P5MIP", "B", "table-warning", ["71", "12"]),
        (
            "FEHL_CIC_LPGBT_P_MATCH_STUB",
            "C",
            "table-danger",
            [str(value) for lane in range(5) for value in (20 + lane, 200 + lane)],
        ),
        ("FEHL_CIC_LPGBT_PH_AL_STUB", "A", None, [f"0.9{lane}" for lane in range(5)]),
    ):
        _assert_grade(groups[key], grade, variant)
        assert _analysis_values(groups[key]) == values
    assert "fw-bold" not in table["class"]
    # Measurement cells stay bold; Analysis and Grade cells are unbolded
    first_row = groups["LV_CURR"].find("tr")
    th = first_row.find("th")
    assert "fw-bold" in th.get("class", [])
    analysis_td, grade_td = first_row.find_all("td", recursive=False)
    assert "fw-bold" not in analysis_td.get("class", [])
    assert "fw-bold" not in grade_td.get("class", [])
    assert "fw-normal" in analysis_td.get("class", [])
    assert "fw-normal" in grade_td.get("class", [])
    assert "fst-italic" not in table["class"]
    hv_first_row = groups["HV_CURR_350V"].find("tr")
    hv_grade_td = hv_first_row.find_all("td")[1]
    assert "fw-bold" in hv_grade_td.get("class", [])
    for table_row in groups["HV_CURR_350V"].find_all("tr", recursive=False):
        assert "fst-italic" in table_row["class"]
    for table_row in groups["LV_CURR"].find_all("tr", recursive=False):
        assert "fst-italic" not in table_row["class"]
    note = page.select_one(".potato-grade-help-note")
    assert note is not None
    assert "Hover the ?" in _text(note)
    assert "MUST PASS measurements are italicized" in _text(note)
    assert "grades are bold" in _text(note)
    assert "must-pass" in _text(note)
    lv_title = groups["LV_CURR"].select_one(".filter-help")["data-tooltip"]
    assert "Weight: 30" in lv_title
    assert "NOT must-pass" in lv_title
    assert "LV_CURR_MOD_UNCON_A <= 0.4 A" in lv_title
    hv_title = groups["HV_CURR_350V"].select_one(".filter-help")["data-tooltip"]
    assert "Weight: 80" in hv_title
    assert "MUST PASS" in hv_title
    assert "HV_CURR_350V_UA" in hv_title
    noise_title = groups["FEHL_NOISE_AVG"].select_one(".filter-help")["data-tooltip"]
    assert "A window by sensor spacing" in noise_title
    assert [_text(cell) for cell in _analysis_cells(groups["LV_CURR"])] == [
        "Module: LV_CURR_MOD_UNCON_A (A): 0",
        "Module: LV_CURR_MOD_CON_A (A): 0.5",
    ]
    assert [_text(cell) for cell in _analysis_cells(groups["FEHL_CH_OCC_0P5MIP"])] == [
        "FEHL CBC 7: CH_OCC_0P5MIP_N_BAD: 71",
        "FEHL CBC left-serial: CH_OCC_0P5MIP_N_BAD: 12",
    ]
    assert "FEHL" in _text(groups["FEHL_CH_OCC_0P5MIP"].find("th"))

    root_page_url = _detail(row) + "/root"
    whole_file = _open_root(page)
    assert (
        whole_file.parent.find("h1").get_text(strip=True) == "Potato Analysis Details"
    )
    assert whole_file["href"] == root_page_url and whole_file["target"] == "_blank"
    root_page = _html(auth_client.get(whole_file["href"]))
    assert _text(root_page.title) == files.root.name
    assert root_page.select_one("#simpleGUI")["file"] == _raw(row)
    iv = groups["HV_CURR_350V"].find("a")
    assert _text(iv) == "TH"
    assert iv["target"] == "_blank"
    assert iv["aria-label"] == "Open ROOT graph for HV current at 350 V"
    assert {"link-primary", "text-decoration-underline"} <= set(iv["class"])
    target = urlsplit(iv["href"])
    assert target.path == root_page_url
    assert parse_qs(target.query) == {"measurement": ["HV_CURR_350V"]}
    assert _graph_rule(auth_client, iv, row) == [
        {"scope": "literal", "names": ["IV/IV_Current"]}
    ]
    assert _graph_rule(auth_client, groups["FEHL_NOISE_AVG"].find("a"), row) == [
        {
            "scope": "hybrid",
            "names": ["StripChannelNoiseTop"],
            "side": "FEHL",
            "fallback": ["ChannelNoiseTop"],
        },
        {
            "scope": "hybrid",
            "names": ["StripChannelNoiseBottom"],
            "side": "FEHL",
            "fallback": ["ChannelNoiseBottom"],
        },
    ]
    for token in (
        "",
        "no-such-measurement",
        "NOISE_RMS",
        "HV_CURR_200V",
        "FEHR_SSA_MPA_P_MATCH_L1",
    ):
        assert (
            auth_client.get(
                root_page_url, query_string={"measurement": token}
            ).status_code
            == 404
        )

    newer_page = _html(auth_client.get(_detail(newer)))
    assert _metadata(newer_page)["Grader Version"] == "v0-26"
    assert list(_measurement_groups(newer_page)) == ["SENSOR_TEMP"]


@pytest.mark.parametrize("missing_tag", ["NOISE_AVG_TOP", "NOISE_AVG_BOT"])
def test_one_missing_module_split_noise_value_uses_pooled_hybrid_noise(
    app_env,
    auth_client,
    potato_dir,
    missing_tag,
):
    row = _potato(app_env)
    app_env.db.session.commit()
    files = _paths(potato_dir, row, "+22")
    module = {
        "NOISE_AVG_TOP": "110",
        "NOISE_AVG_BOT": "120",
        "NOISE_AVG": "130",
        "TEMP_C": "22",
    }
    module.pop(missing_tag)
    _xml(files.grader, {"FEHL_NOISE_AVG": "A"}, root_name=files.root.name)
    _xml(
        files.analysis,
        module,
        root_name=files.root.name,
        hybrids=(
            {"HYB_SIDE": "Right", "NOISE_AVG": "230"},
            {
                "HYB_SIDE": "Left",
                "NOISE_AVG_TOP": "310",
                "NOISE_AVG_BOT": "320",
                "NOISE_AVG": "330",
            },
        ),
    )
    _put(files.root, b"ROOT payload")
    group = _measurement_groups(_html(auth_client.get(_detail(row) + "?show_all=1")))[
        "FEHL_NOISE_AVG"
    ]
    assert _analysis_values(group) == ["330", "22"]
    assert _graph_rule(auth_client, group.find("a"), row) == [
        {
            "scope": "hybrid",
            "names": ["NoiseDistribution"],
            "side": "FEHL",
            "fallback": ["NoiseDistribution"],
        },
    ]


@pytest.mark.parametrize(
    ("dca_flag", "temp_token", "root_dir", "decoy"),
    [
        (True, "+22", "TestOutput", "NotUploading/Dropbox"),
        (False, "22", "NotUploading/Dropbox", "TestOutput"),
        (None, "-30", "Dropbox", "TestOutput"),
        (None, "-30", "NeedReview", "NotUploading/Dropbox"),
        (None, "-0", "DropBox", "NotUploading/Dropbox"),
    ],
)
def test_raw_root_uses_exact_filename_and_upload_branch(
    app_env,
    auth_client,
    potato_dir,
    dca_flag,
    temp_token,
    root_dir,
    decoy,
):
    row = _potato(app_env, temperature=int(temp_token), dca_upload_flag=dca_flag)
    app_env.db.session.commit()
    files = _paths(potato_dir, row, temp_token, root_dir=root_dir)
    wrong = _paths(potato_dir, row, temp_token, root_dir=decoy)
    payload = b"ROOT payload from the matching branch"
    _put(files.root, payload)
    _put(wrong.root, b"wrong branch")
    _xml(files.grader, {"LV_CURR": "B"}, root_name=files.root.name)
    if wrong.grader != files.grader:
        _xml(wrong.grader, {"SENSOR_TEMP": "F"}, root_name=wrong.root.name)

    page = _html(auth_client.get(_detail(row)))
    assert list(_measurement_groups(page)) == ["LV_CURR"]
    flag_value = _metadata(page)["DCA Uploaded"]
    assert flag_value.lower() == ("—" if dca_flag is None else str(dca_flag).lower())
    response = auth_client.get(_raw(row))
    assert response.status_code == 200
    assert response.data == payload
    assert response.headers["Content-Disposition"].startswith("inline;")
    response = auth_client.get(_raw(row), headers={"Range": "bytes=0-3"})
    assert response.status_code == 206
    assert response.data == b"ROOT"
    assert response.headers["Content-Range"] == f"bytes 0-3/{len(payload)}"


def test_artifact_downloads_serve_resolved_files(app_env, auth_client, potato_dir):
    row = _potato(app_env)
    app_env.db.session.commit()
    files = _paths(potato_dir, row, "+22")
    payloads = {
        "root": (files.root, ("Download ROOT", b"ROOT payload")),
        "analysis": (
            files.analysis,
            ("Download Analysis XML", b"<ROOT>analysis</ROOT>"),
        ),
        "grader": (files.grader, ("Download Grader XML", b"<ROOT>grader</ROOT>")),
    }
    for path, (_, payload) in payloads.values():
        _put(path, payload)

    page = _html(auth_client.get(_detail(row)))
    links = {anchor["href"]: _text(anchor) for anchor in page.select("a[download]")}
    assert links == {
        _download(row, kind): label for kind, (_, (label, _)) in payloads.items()
    }

    for kind, (path, (_, payload)) in payloads.items():
        response = auth_client.get(_download(row, kind))
        assert response.status_code == 200
        assert response.data == payload
        assert response.headers["Content-Disposition"] == (
            f"attachment; filename={path.name}"
        )

    files.analysis.unlink()
    page = _html(auth_client.get(_detail(row)))
    assert [a["href"] for a in page.select("a[download]")] == [
        _download(row, "root"),
        _download(row, "grader"),
    ]
    assert auth_client.get(_download(row, "analysis")).status_code == 404
    assert auth_client.get(_download(row, "latest")).status_code == 404


def test_custom_artifact_directories_retain_dropbox_spelling_fallback(
    app_env,
    auth_client,
    potato_dir,
    tmp_path,
    monkeypatch,
):
    row = _potato(app_env, dca_upload_flag=False)
    app_env.db.session.commit()
    files = _paths(potato_dir, row, "+22", root_dir="NotUploading/Dropbox")
    mounted = tmp_path / "mounted"
    monkeypatch.setenv("NOT_UPLOADING_GRADER_FILES_DIR", str(mounted / "grades"))
    monkeypatch.setenv("NOT_UPLOADING_ANALYZER_FILES_DIR", str(mounted / "analysis"))
    monkeypatch.setenv("NOT_UPLOADING_DROPBOX_FILES_DIR", str(mounted / "DropBox"))
    _xml(
        mounted / "grades" / files.grader.name,
        {"HV_CURR_200V": "C"},
        root_name=files.root.name,
    )
    _xml(
        mounted / "analysis" / files.analysis.name,
        {"HV_CURR_200V_UA": "17"},
        root_name=files.root.name,
    )
    _put(mounted / "Dropbox" / files.root.name, b"custom mount")
    _put(files.root, b"default mount")
    page = _html(auth_client.get(_detail(row)))
    assert _analysis_values(_measurement_groups(page)["HV_CURR_200V"]) == ["17"]
    assert auth_client.get(_raw(row)).data == b"custom mount"


def test_exact_grader_stem_controls_companions_even_when_missing(
    app_env, auth_client, potato_dir
):
    row = _potato(app_env)
    app_env.db.session.commit()
    signed = _paths(potato_dir, row, "+22")
    unsigned = _paths(potato_dir, row, "22")
    _xml(signed.grader, {"LV_CURR": "B"}, root_name=signed.root.name)
    _xml(unsigned.analysis, {"LV_CURR_MOD_UNCON_A": "91"}, root_name=unsigned.root.name)
    _put(unsigned.root, b"ROOT for a different filename stem")
    page = _html(auth_client.get(_detail(row)))
    assert ROOT_NOTICE in _text(page) and ANALYSIS_NOTICE in _text(page)
    group = _measurement_groups(page)["LV_CURR"]
    _assert_grade(group, "B", "table-warning")
    assert len(_analysis_cells(group)) == 1
    assert "Analysis unavailable" in _text(_analysis_cells(group)[0])
    assert group.find("a") is None and _open_root(page) is None
    assert auth_client.get(_raw(row)).status_code == 404
    assert auth_client.get(_detail(row) + "/root").status_code == 404


@pytest.mark.parametrize(
    "bad_analysis", ["missing", "malformed", "wrong-root", "wrong-kind"]
)
def test_missing_or_bad_analysis_keeps_grades(
    app_env, auth_client, potato_dir, bad_analysis
):
    row = _potato(app_env)
    app_env.db.session.commit()
    files = _paths(potato_dir, row, "+22")
    _xml(files.grader, {"LV_CURR": "B", "HV_CURR_350V": "F"}, root_name=files.root.name)
    if bad_analysis == "malformed":
        _put(files.analysis, b"<ROOT><DATA_SET>")
    elif bad_analysis != "missing":
        _xml(
            files.analysis,
            {"LV_CURR_MOD_UNCON_A": "91"},
            root_name=(
                "another.root" if bad_analysis == "wrong-root" else files.root.name
            ),
            kind="PS Module" if bad_analysis == "wrong-kind" else "2S Module",
        )
    page = _html(auth_client.get(_detail(row)))
    assert ANALYSIS_NOTICE in _text(page) and GRADER_NOTICE not in _text(page)
    groups = _measurement_groups(page)
    assert list(groups) == ["LV_CURR", "HV_CURR_350V"]
    for group in groups.values():
        cells = _analysis_cells(group)
        assert len(cells) == 1
        assert "Analysis unavailable" in _text(cells[0])


@pytest.mark.parametrize("bad_grader", ["missing", "malformed", "foreign-root"])
def test_whole_root_without_a_usable_grader(
    app_env, auth_client, potato_dir, bad_grader
):
    row = _potato(app_env)
    app_env.db.session.commit()
    files = _paths(potato_dir, row, "+22")
    _put(files.root, b"safe ROOT bytes")
    _xml(files.analysis, {"HV_CURR_350V_UA": "20"}, root_name=files.root.name)
    if bad_grader == "malformed":
        _put(files.grader, b"<ROOT><DATA_SET>")
    elif bad_grader == "foreign-root":
        _xml(files.grader, {"HV_CURR_350V": "F"}, root_name="../../different.root")
    else:
        newer_grader = files.grader.with_name(
            files.grader.name.replace("_v0-25.xml", "_v0-26.xml")
        )
        _xml(newer_grader, {"HV_CURR_350V": "F"}, root_name=files.root.name)
    page = _html(auth_client.get(_detail(row)))
    assert GRADER_NOTICE in _text(page)
    assert not _measurement_groups(page)
    assert _open_root(page)["href"] == _detail(row) + "/root"
    assert auth_client.get(_raw(row)).data == b"safe ROOT bytes"
    assert (
        auth_client.get(_detail(row) + "/root?measurement=HV_CURR_350V").status_code
        == 404
    )


@pytest.mark.parametrize("with_graders", [False, True])
def test_ambiguous_stems_do_not_choose_an_artifact(
    app_env, auth_client, potato_dir, with_graders
):
    row = _potato(app_env)
    app_env.db.session.commit()
    for token, grade in (("+22", "A"), ("22", "C")):
        files = _paths(potato_dir, row, token)
        _put(files.root, token.encode())
        if with_graders:
            _xml(files.grader, {"LV_CURR": grade}, root_name=files.root.name)
    page = _html(auth_client.get(_detail(row)))
    assert AMBIGUOUS_NOTICE in _text(page)
    assert not _measurement_groups(page) and _open_root(page) is None
    assert auth_client.get(_raw(row)).status_code == 404
    assert auth_client.get(_detail(row) + "/root").status_code == 404


def test_symlink_cannot_serve_a_root_file_outside_artifact_directory(
    app_env,
    auth_client,
    potato_dir,
    tmp_path,
):
    row = _potato(app_env)
    app_env.db.session.commit()
    files = _paths(potato_dir, row, "+22")
    outside = tmp_path / files.root.name
    _put(outside, b"private ROOT from outside the configured directory")
    files.root.parent.mkdir(parents=True)
    files.root.symlink_to(outside)
    _xml(files.grader, {"HV_CURR_350V": "F"}, root_name=files.root.name)
    page = _html(auth_client.get(_detail(row)))
    assert ROOT_NOTICE in _text(page)
    assert _open_root(page) is None
    assert _measurement_groups(page)["HV_CURR_350V"].find("a") is None
    assert auth_client.get(_raw(row)).status_code == 404


@pytest.mark.parametrize("version", ["v6/32", r"v6\32"])
def test_filename_components_cannot_contain_separators(
    app_env, auth_client, potato_dir, version
):
    row = _potato(app_env, ph2acf_version=version)
    app_env.db.session.commit()
    files = _paths(potato_dir, row, "+22")
    _put(files.root, b"not an approved artifact basename")
    page = _html(auth_client.get(_detail(row)))
    assert _metadata(page)["Ph2ACF Version"] == version
    assert ROOT_NOTICE in _text(page) and _open_root(page) is None
    assert auth_client.get(_raw(row)).status_code == 404


def test_non_2s_and_empty_2s_results_show_distinct_messages(
    app_env, auth_client, potato_dir
):
    ps = _potato(app_env, module_name="PS_18_NIS-33333", dca_upload_flag=None)
    empty = _potato(app_env, dca_upload_flag=None)
    app_env.db.session.commit()
    for row, fields in ((ps, {"LV_CURR": "B"}), (empty, {"LV_CURR": "M"})):
        files = _paths(potato_dir, row, "+22", root_dir="Dropbox")
        _xml(files.grader, fields, root_name=files.root.name)
        _xml(files.analysis, {}, root_name=files.root.name)
    ps_page = _html(auth_client.get(_detail(ps)))
    assert "Only 2S Potato results are supported." in _text(ps_page)
    assert _module_row(ps_page).startswith(f"{ps.module_name} · ")
    assert not _measurement_groups(ps_page)
    empty_page = _html(auth_client.get(_detail(empty)))
    assert "No graded 2S measurements." in _text(empty_page)
    assert not _measurement_groups(empty_page)
    meta = _metadata(empty_page)
    for field in ("Problem Type", "DCA Uploaded", "Workflow"):
        assert meta[field] == "—"


def test_detail_defaults_to_non_a_grades_with_one_clickable_filter(
    app_env, auth_client, potato_dir
):
    row = _potato(app_env)
    app_env.db.session.commit()
    files = _paths(potato_dir, row, "+22")
    _xml(
        files.grader,
        {"LV_CURR": "B", "IV_BREAKDOWN": "A", "PED_RMS": "A"},
        root_name=files.root.name,
    )

    page = _html(auth_client.get(_detail(row)))
    assert list(_measurement_groups(page)) == ["LV_CURR"]
    filter_row = page.select_one(".potato-grade-filter")
    assert _text(filter_row).startswith("Showing non-A grades only.")
    (toggle,) = filter_row.find_all("a")
    assert _text(toggle) == "Show all grades"
    target = urlsplit(toggle["href"])
    assert target.path == _detail(row)
    assert parse_qs(target.query) == {"show_all": ["1"]}

    page = _html(auth_client.get(toggle["href"]))
    assert list(_measurement_groups(page)) == ["LV_CURR", "IV_BREAKDOWN", "PED_RMS"]
    filter_row = page.select_one(".potato-grade-filter")
    assert _text(filter_row).startswith("Showing all grades.")
    (toggle,) = filter_row.find_all("a")
    assert _text(toggle) == "Show non-A grades only"
    target = urlsplit(toggle["href"])
    assert target.path == _detail(row)
    assert parse_qs(target.query) == {}


def test_all_a_grades_hide_the_table_by_default(app_env, auth_client, potato_dir):
    row = _potato(app_env)
    app_env.db.session.commit()
    files = _paths(potato_dir, row, "+22")
    _xml(
        files.grader,
        {"LV_CURR": "A", "PED_RMS": "A"},
        root_name=files.root.name,
    )

    page = _html(auth_client.get(_detail(row)))
    assert not page.select("tbody[data-measurement]")
    assert page.select_one(".table-responsive") is None
    assert "No graded 2S measurements." not in _text(page)
    filter_row = page.select_one(".potato-grade-filter")
    assert _text(filter_row).startswith("Showing non-A grades only.")
    (toggle,) = filter_row.find_all("a")
    assert _text(toggle) == "Show all grades"

    page = _html(auth_client.get(toggle["href"]))
    assert list(_measurement_groups(page)) == ["LV_CURR", "PED_RMS"]
    table = page.select_one(".table-responsive table")
    assert [_text(th) for th in table.select("thead th")] == [
        "Measurement",
        "Analysis",
        "Grade",
    ]


def test_existing_result_endpoints_redirect_anonymous_sessions(
    app_env, client, potato_dir
):
    row = _potato(app_env)
    app_env.db.session.commit()
    files = _paths(potato_dir, row, "+22")
    _put(files.root, b"ROOT payload")
    for path in (
        _detail(row),
        _detail(row) + "/root",
        _raw(row),
        _download(row, "grader"),
    ):
        response = client.get(path)
        assert response.status_code == 302
        location = urlsplit(response.headers["Location"])
        assert location.path == "/login"
        assert parse_qs(location.query) == {"next": [path]}


def test_result_endpoints_404_for_missing_id(auth_client):
    good_stem = (
        "2S_18_5_NIS-11111_2025-02-03_04h05m06s_+22C_2SfullTest_v6-32_"
        "ANALYSIS_v0-23_B_v0-25"
    )
    malformed = "not-a-potato-stem"
    for path in (
        f"/potato_analysis_details/{good_stem}",
        f"/potato_analysis_details/{good_stem}/root",
        f"/potato_root_file/{good_stem}",
        f"/potato_download/{good_stem}/root",
        f"/potato_analysis_details/{malformed}",
        f"/potato_root_file/{malformed}",
        f"/potato_download/{malformed}/root",
    ):
        assert auth_client.get(path).status_code == 404


def test_duplicate_stem_prefers_uploaded_row(auth_client, app_env):
    fields = dict(
        module_name=MODULE_A,
        working_datetime=TEST_TIME,
        temperature=20,
        test_type="2SfullTest",
        ph2acf_version="v6-32",
        run_type="mod_final",
        analysis_version="v0-23",
        grader_version="v0-25",
        grade="B",
        status="Graded",
        valid=True,
        workflow_table=None,
        workflow_row=None,
    )
    not_uploaded = _potato(
        app_env, **fields, dca_upload_flag=False, problem_type="stale"
    )
    uploaded = _potato(app_env, **fields, dca_upload_flag=True, problem_type="fresh")
    app_env.db.session.commit()

    stem = grader_stem(uploaded)
    page = _html(auth_client.get(f"/potato_analysis_details/{stem}"))
    meta = _metadata(page)
    assert meta["Problem Type"] == "fresh"

    # Reverse seed order must not change the winner.
    app_env.db.session.delete(not_uploaded)
    app_env.db.session.delete(uploaded)
    app_env.db.session.commit()
    uploaded_again = _potato(
        app_env, **fields, dca_upload_flag=True, problem_type="fresh"
    )
    not_uploaded_again = _potato(
        app_env, **fields, dca_upload_flag=False, problem_type="stale"
    )
    app_env.db.session.commit()
    page = _html(auth_client.get(f"/potato_analysis_details/{stem}"))
    assert _metadata(page)["Problem Type"] == "fresh"


def test_canonical_stem_validation(app_env, auth_client):
    fields = dict(
        module_name=MODULE_A,
        working_datetime=TEST_TIME,
        temperature=22,
        test_type="2SfullTest",
        ph2acf_version="v6-32",
        run_type="mod_final",
        analysis_version="v0-23",
        grader_version="v0-25",
        grade="B",
        status="Graded",
        valid=True,
        dca_upload_flag=True,
    )
    row = _potato(app_env, **fields)
    app_env.db.session.commit()
    stem = grader_stem(row)

    # Extra underscore-suffix token is rejected.
    assert auth_client.get(f"/potato_analysis_details/{stem}_EXTRA").status_code == 404
    # Unsigned variant of a nonnegative row resolves to the same row.
    unsigned = stem.replace("+22C", "22C")
    page = _html(auth_client.get(f"/potato_analysis_details/{unsigned}"))
    assert _metadata(page)["Grader Version"] == "v0-25"
    assert auth_client.get(f"/potato_analysis_details/{unsigned}").status_code == 200


@pytest.mark.parametrize("temp,token", [(22, "+22C"), (-30, "-30C"), (0, "+0C")])
def test_temperature_token_round_trip(app_env, auth_client, potato_dir, temp, token):
    row = _potato(app_env, temperature=temp)
    app_env.db.session.commit()
    stem = grader_stem(row)
    page = _html(auth_client.get("/potato_viewer?show_all=1"))
    links = page.select(GRADE_LINK)
    assert any(f"/potato_analysis_details/{stem}" == a["href"] for a in links)
    assert token in stem
    detail = _html(auth_client.get(f"/potato_analysis_details/{stem}"))
    assert _metadata(detail)["Grader Version"] == row.grader_version


def _workflow_rows(env):
    ids = factories.seed_full_chain(env)
    station = ids["station"]["center_assembly_1"]
    other_hybrid = HybridGluingTable(
        module_id=MODULE_B,
        sensor_gluing_id=ids["sensor_gluing2"],
        skeleton_id=ids["skeleton2"],
        glue_part_A_id=ids["glue"]["polytec_tc437_part_a"],
        glue_part_B_id=ids["glue"]["polytec_tc437_part_b"],
        glue_prepared_at=TEST_TIME,
        station_id=station,
        jig_id=ids["jig"]["hgf_jig_1"],
        user_id=ids["user"],
        date_time_id=ids["dt"],
        temp_humi_dew_id=ids["thd"],
    )
    env.db.session.add(other_hybrid)
    env.db.session.flush()
    noise_fields = dict(
        date_time_id=ids["dt"],
        user_id=ids["user"],
        temp_humi_dew_id=ids["thd"],
        hybrid_gluing_id=ids["hybrid_gluing"],
        station_id=station,
        gipht_version="v1",
        run_type="mod_final",
        test_type="physics2s",
        root_file="n.root",
        dca_upload_flag=True,
    )
    noise = NoiseTestGiphtTable(id=1829, **noise_fields)
    other_noise = NoiseTestGiphtTable(**noise_fields)
    burnin = dict(
        run_start_date_time_id=ids["dt"],
        run_start_user_id=ids["user"],
        station_id=ids["station"]["burnin_1"],
        run_status="start",
        iteration_plan="1,2",
    )
    run77 = BurninTestTable(
        **burnin, run=77, module1L_id=ids["hybrid_gluing"], module1R_id=other_hybrid.id
    )
    run88 = BurninTestTable(
        **burnin, run=88, module5L_id=other_hybrid.id, module5R_id=ids["hybrid_gluing"]
    )
    env.db.session.add_all([noise, other_noise, run77, run88])
    env.db.session.flush()
    return noise, run77, run88


def _assert_grade_link(client, anchor, potato):
    assert _text(anchor) == potato.grade
    assert anchor["href"] == _detail(potato)
    page = _html(client.get(anchor["href"]))
    assert _module_row(page).endswith(f"· Overall grade: {potato.grade}")
    assert _metadata(page)["Grader Version"] == potato.grader_version


def test_stem_helpers_reject_malformed_rows_and_tokens(app_env):
    from utilities.potato_analysis_details import (
        grader_stem,
        potato_by_grader_stem,
        resolve_potato_artifacts,
    )

    base = dict(
        module_name=MODULE_A,
        working_datetime=TEST_TIME,
        temperature=22,
        test_type="2SfullTest",
        ph2acf_version="v6-32",
        analysis_version="v0-23",
        grade="B",
        grader_version="v0-25",
    )
    # Missing fields, unparsable datetimes, and non-int temperatures.
    assert grader_stem({}) is None
    assert grader_stem({"module_name": MODULE_A}) is None
    assert grader_stem({**base, "working_datetime": "garbage"}) is None
    assert grader_stem({**base, "temperature": "hot"}) is None
    # Raw-SQL string datetimes parse like ORM datetimes.
    expected = grader_stem(base)
    assert (
        grader_stem({**base, "working_datetime": "2025-02-03 04:05:06.000000"})
        == expected
    )
    assert grader_stem({**base, "working_datetime": "2025-02-03 04:05:06"}) == expected
    # A row without a usable stem resolves to empty artifacts.
    empty = resolve_potato_artifacts({"module_name": MODULE_A})
    assert empty.root is None and empty.message is None

    good = (
        "2S_18_5_NIS-11111_2025-02-03_04h05m06s_+22C_2SfullTest_v6-32_"
        "ANALYSIS_v0-23_B_v0-25"
    )
    assert potato_by_grader_stem(good.replace("2025-02-03", "not-a-date")) is None
    assert potato_by_grader_stem(good.replace("+22C", "+22X")) is None
    assert potato_by_grader_stem(good.replace("+22C", "+xC")) is None
    assert potato_by_grader_stem(good.replace(MODULE_A, "")) is None
    assert potato_by_grader_stem(good.replace("+22C", "+022C")) is None


def test_artifact_helpers_cover_override_and_unusable_xml(
    app_env, auth_client, potato_dir, tmp_path, monkeypatch
):
    # A configured dropbox directory without the "DropBox" spelling has no
    # case-variant twin to fall back to.
    monkeypatch.setenv("DROPBOX_FILES_DIR", str(tmp_path / "mounted"))
    row = _potato(app_env, dca_upload_flag=None)
    app_env.db.session.commit()
    assert ROOT_NOTICE in _text(_html(auth_client.get(_detail(row))))

    # Well-formed XML without a DATA node is unusable.
    files = _paths(potato_dir, row, "+22", root_dir="Dropbox")
    _put(
        files.grader,
        b"<ROOT><DATA_SET><PART><KIND_OF_PART>2S Module</KIND_OF_PART>"
        b"</PART></DATA_SET></ROOT>",
    )
    assert GRADER_NOTICE in _text(_html(auth_client.get(_detail(row))))


def test_grade_projection_handles_other_aggregates_and_unknown_hybrid(
    app_env, auth_client, potato_dir
):
    row = _potato(app_env)
    app_env.db.session.commit()
    files = _paths(potato_dir, row, "+22")
    _xml(
        files.grader,
        {
            "COM_NOISE_OUTL_TOP_SSA_SN3": "B",
            "FEHR_COM_NOISE_OUTL_TOP_SSA_SN3": "B",
        },
        root_name=files.root.name,
    )
    _xml(
        files.analysis,
        {},
        root_name=files.root.name,
        hybrids=({"HYB_SIDE": "Middle"},),
    )
    helps = _html(auth_client.get(_detail(row) + "?show_all=1"))
    groups = _measurement_groups(helps)
    assert list(groups) == [
        "COM_NOISE_OUTL_TOP_SSA_SN3",
        "FEHR_COM_NOISE_OUTL_TOP_SSA_SN3",
    ]


def test_load_potato_grades_skips_projection_for_message_artifacts():
    from utilities.potato_analysis_details import _Artifacts, load_potato_grades

    detail = load_potato_grades(_Artifacts(message=AMBIGUOUS_NOTICE))
    assert detail.groups == [] and detail.summaries == []


def test_grade_links_follow_exact_potato_and_ranked_workflow_results(
    app_env, auth_client
):
    noise, run77, run88 = _workflow_rows(app_env)
    final = dict(workflow_table="NoiseTestGiphtTable", workflow_row=noise.id)
    newest_final = _potato(app_env, **final, grader_version="v0-26", grade="C")
    old_final = _potato(app_env, **final, grader_version="v0-24", grade="D")
    bonded = _potato(
        app_env, run_type="inc_mod_bonded", grade="B", problem_type="Bonded warning"
    )
    burn = dict(workflow_table="BurninTestTable", run_type="inc_burnin")
    left77_later = _potato(
        app_env,
        **burn,
        workflow_row=run77.id,
        grade="B",
        working_datetime=TEST_TIME + timedelta(hours=1),
        temperature=-30,
    )
    left77_latest = _potato(
        app_env, **burn, workflow_row=run77.id, grade="C", grader_version="v0-26"
    )
    left77_old = _potato(
        app_env, **burn, workflow_row=run77.id, grade="D", grader_version="v0-24"
    )
    right77 = _potato(
        app_env, **burn, workflow_row=run77.id, module_name=MODULE_B, grade="F"
    )
    left88 = _potato(
        app_env, **burn, workflow_row=run88.id, module_name=MODULE_B, grade="A"
    )
    right88 = _potato(app_env, **burn, workflow_row=run88.id, grade="F")
    app_env.db.session.commit()

    rows = (
        bonded,
        old_final,
        newest_final,
        left77_later,
        left77_latest,
        left77_old,
        right77,
        left88,
        right88,
    )
    potato_page = _html(auth_client.get("/potato_viewer?show_all=1"))
    all_grades = potato_page.select(f"#potato-table {GRADE_LINK}")
    expected = {_detail(row): row for row in rows}
    stems = [_detail(row) for row in rows]
    assert {link["href"] for link in all_grades} == set(expected)
    seen = set()
    for link in all_grades:
        row = expected[link["href"]]
        _assert_grade_link(auth_client, link, row)
        # Duplicate stems collapse distinct rows into one URL; only assert
        # column placement when the stem maps to exactly one row.
        if stems.count(link["href"]) > 1 or link["href"] in seen:
            continue
        seen.add(link["href"])
        # The final three cells are Bonded, Final and Burnin respectively.
        bonded_cell, final_cell, burnin_cell = link.find_parent("tr").find_all(
            "td", recursive=False
        )[-3:]
        assert link.find_parent("td") is (
            bonded_cell
            if row is bonded
            else final_cell if row in (newest_final, old_final) else burnin_cell
        )
    bonded_link = potato_page.find("a", href=_detail(bonded))
    assert "Bonded warning" in bonded_link["title"]
    assert "overline" in bonded_link.find("span")["style"]
    bonded_stem = grader_stem(bonded)
    assert bonded_link["href"] == f"/potato_analysis_details/{bonded_stem}"
    assert not any(
        segment.isdigit() for segment in urlsplit(bonded_link["href"]).path.split("/")
    )

    noise_page = _html(
        auth_client.get("/workflow_viewer?workflow_name=Noise+Test+Gipht")
    )
    (noise_grade,) = noise_page.select(GRADE_LINK)
    _assert_grade_link(auth_client, noise_grade, newest_final)
    assert len(noise_page.select(".tile")) == 2
    noise_detail = _html(auth_client.get(noise_grade["href"]))
    noise_workflow = noise_detail.find("a", string="NoiseTestGiphtTable,1829")
    assert noise_workflow["href"] == (
        "/workflow_viewer?workflow_name=Noise+Test+Gipht&id=1829"
    )
    noise_target = _html(auth_client.get(noise_workflow["href"]))
    (noise_tile,) = noise_target.select(".tile")
    assert _text(noise_tile.find("strong", string="ID: ").parent) == "ID: 1829"

    burnin_page = _html(auth_client.get("/workflow_viewer?workflow_name=Burnin+Test"))
    assert len(burnin_page.select(GRADE_LINK)) == 5
    for run, slot, rows in (
        (77, "module1L", (left77_latest, left77_later)),
        (77, "module1R", (right77,)),
        (88, "module5L", (left88,)),
        (88, "module5R", (right88,)),
    ):
        run_title = burnin_page.find(
            "a", string=lambda value: value and value.strip() == f"Run {run}"
        )
        tile = run_title.find_parent(class_="burnin-entry")
        cell = tile.select_one(f'input[value="{slot}"]').find_parent("td")
        assert (
            cell.select_one(".burnin-module-name").get_text(strip=True)
            == rows[0].module_name
        )
        links = cell.select(GRADE_LINK)
        assert len(links) == len(rows)
        for link, row in zip(links, rows):
            _assert_grade_link(auth_client, link, row)

    for row, run in ((left77_later, 77), (left88, 88)):
        detail = _html(auth_client.get(_detail(row)))
        workflow = detail.find("a", string=f"BurninTestTable,{row.workflow_row}")
        target = _html(auth_client.get(workflow["href"]))
        (entry,) = target.select(".burnin-entry")
        assert entry.find(
            "a", string=lambda value: value and value.strip() == f"Run {run}"
        )
