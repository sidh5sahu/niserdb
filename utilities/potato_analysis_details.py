"""Resolve and display the artifacts for one persisted 2S Potato result."""

from __future__ import annotations

import datetime
import os
from utilities.potato_grade_help import GradeHelp, grade_help
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from sqlalchemy import case
from typing import TYPE_CHECKING, Iterator, Literal, TypedDict

if TYPE_CHECKING:
    from database_tables import PotatoTable  # pragma: no cover


_SIDES = ("FEHR", "FEHL")
_SIDE_BY_HYBRID = {"Right": "FEHR", "Left": "FEHL"}
_AMBIGUOUS = "Multiple Potato artifact names match this result."
_MISSING = "—"
_HIDDEN_GRADES = {"", "M", "N/A"}


@dataclass(frozen=True)
class _Artifacts:
    grader: Path | None = None
    analysis: Path | None = None
    root: Path | None = None
    message: str | None = None
    root_basename: str | None = None


class _Plot(TypedDict, total=False):
    scope: Literal["literal", "optical", "monitor-optical", "hybrid", "cbc"]
    names: list[str]
    side: str
    fallback: list[str]


@dataclass(frozen=True)
class _GradeGroup:
    key: str
    label: str
    grade: str
    inputs: list[tuple[str, str | None]]
    graph: list[_Plot] | None
    help: GradeHelp | None


@dataclass(frozen=True)
class _GradeDetail:
    groups: list[_GradeGroup]
    summaries: list[tuple[str, str]]
    notices: list[str]


def _directory(variable: str, default: Path) -> Path:
    return Path(os.environ.get(variable) or default)


def _dropbox_directories(variable: str, parent: Path) -> tuple[Path, ...]:
    override = os.environ.get(variable)
    if not override:
        return parent / "Dropbox", parent / "DropBox"
    configured = Path(override)
    if configured.name == "DropBox":
        return configured, configured.with_name("Dropbox")
    return (configured,)


def _exact_file(directories: tuple[Path, ...], basename: str) -> Path | None:
    for directory in directories:
        try:
            base = directory.resolve(strict=True)
            path = (base / basename).resolve(strict=True)
            if path.is_relative_to(base) and path.is_file():
                return path
        except (
            OSError,
            RuntimeError,
        ):  # RuntimeError for symlink loops before Python 3.13
            continue
    return None


def _potato_get(potato, *names):
    """Read the first non-None field from a PotatoTable row or dict mapping."""
    for name in names:
        val = (
            potato.get(name)
            if isinstance(potato, dict)
            else getattr(potato, name, None)
        )
        if val is None:
            continue
        if name.endswith("working_datetime") and isinstance(val, str):
            for fmt in (
                "%Y-%m-%d %H:%M:%S.%f",
                "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%d %H:%M",
                "%Y-%m-%dT%H:%M:%S",
            ):
                try:
                    return datetime.datetime.strptime(val, fmt)
                except ValueError:
                    continue
        return val
    return None


def _stem_has_bad_separator(potato) -> bool:
    return any(
        separator in component
        for component in (
            _potato_get(potato, "module_name", "module_id"),
            _potato_get(potato, "test_type", "potato_test_type"),
            _potato_get(potato, "ph2acf_version", "potato_ph2acf_version"),
            _potato_get(potato, "analysis_version", "potato_analysis_version"),
            _potato_get(potato, "grade", "potato_grade"),
            _potato_get(potato, "grader_version", "potato_grader_version"),
        )
        if component is not None
        for separator in ("/", "\\", "\0")
    )


def grader_stem(potato) -> str | None:
    """Build the grader XML filename stem for one persisted potato result.

    The stem is the underscore-separated tokens that identify a graded run:
    module name, date/time, temperature, test type, PH2ACF version, literal
    ``ANALYSIS``, analysis version, grade, grader version. The temperature
    uses the signed token (``+20C``) so the canonical stored string and the
    decoded request string agree. Returns ``None`` when a field is missing or
    the datetime/temperature cannot be formatted. Accepts either a
    ``PotatoTable`` ORM object or a raw-SQL row mapping (preferring the
    ``potato_*`` keys so ambient test-row columns never shadow them).
    """
    module_name = _potato_get(potato, "potato_module_name", "module_name", "module_id")
    working_datetime = _potato_get(
        potato, "potato_working_datetime", "working_datetime"
    )
    temperature = _potato_get(potato, "potato_temperature", "temperature")
    test_type = _potato_get(potato, "potato_test_type", "test_type")
    ph2acf_version = _potato_get(potato, "potato_ph2acf_version", "ph2acf_version")
    analysis_version = _potato_get(
        potato, "potato_analysis_version", "analysis_version"
    )
    grade = _potato_get(potato, "potato_grade", "grade")
    grader_version = _potato_get(potato, "potato_grader_version", "grader_version")
    if None in (
        module_name,
        working_datetime,
        temperature,
        test_type,
        ph2acf_version,
        analysis_version,
        grade,
        grader_version,
    ) or not isinstance(working_datetime, datetime.datetime):
        return None
    try:
        temperature_token = f"{int(temperature):+d}"
    except (TypeError, ValueError):
        return None
    return (
        f"{module_name}_"
        f"{working_datetime:%Y-%m-%d_%Hh%Mm%Ss}_"
        f"{temperature_token}C_{test_type}_{ph2acf_version}"
        f"_ANALYSIS_{analysis_version}_{grade}_{grader_version}"
    )


def potato_by_grader_stem(stem: str) -> PotatoTable | None:
    """Resolve a grader XML filename stem back to its PotatoTable row.

    Parses the request token with the same trailing positions as
    :func:`utilities.save_dict_to_db.extract_data_from_file_name` and
    accepts the stem only when it matches the canonical signed form or,
    for nonnegative temperatures, its unsigned variant. On duplicate stems
    across upload branches, prefers ``dca_upload_flag=True``, then
    ``False``, then anything else, with the smallest ``id`` as the final
    deterministic tie-break.
    """
    from database_tables import PotatoTable

    parts = stem.split("_")
    # The module name may itself contain underscores; the last nine tokens
    # are date, time, temperature, test type, PH2ACF version, ANALYSIS,
    # analysis version, grade and grader version.
    if len(parts) < 10 or parts[-4] != "ANALYSIS":
        return None
    module_name = "_".join(parts[:-9])
    if not module_name:
        return None
    try:
        working_datetime = datetime.datetime.strptime(
            f"{parts[-9]}_{parts[-8]}", "%Y-%m-%d_%Hh%Mm%Ss"
        )
    except ValueError:
        return None
    temp_token = parts[-7]
    if not temp_token.endswith("C"):
        return None
    try:
        temperature = int(temp_token[:-1])
    except ValueError:
        return None
    test_type = parts[-6]
    ph2acf_version = parts[-5]
    analysis_version = parts[-3]
    grade = parts[-2]
    grader_version = parts[-1]

    def build(temperature_token: str) -> str:
        return (
            f"{module_name}_{working_datetime:%Y-%m-%d_%Hh%Mm%Ss}_"
            f"{temperature_token}C_{test_type}_{ph2acf_version}"
            f"_ANALYSIS_{analysis_version}_{grade}_{grader_version}"
        )

    variants = [build(f"{temperature:+d}")]
    if temperature >= 0:
        variants.append(build(f"{temperature:d}"))
    if stem not in variants:
        return None

    priority = case(
        (PotatoTable.dca_upload_flag.is_(True), 0),
        (PotatoTable.dca_upload_flag.is_(False), 1),
        else_=2,
    )
    return (
        PotatoTable.query.filter_by(
            module_name=module_name,
            working_datetime=working_datetime,
            temperature=temperature,
            test_type=test_type,
            ph2acf_version=ph2acf_version,
            analysis_version=analysis_version,
            grade=grade,
            grader_version=grader_version,
        )
        .order_by(priority, PotatoTable.id)
        .first()
    )


def resolve_potato_artifacts(potato: PotatoTable) -> _Artifacts:
    """Find exact artifact names without reading XML or searching directory listings."""
    if grader_stem(potato) is None:
        return _Artifacts()

    if not potato.module_name.startswith("2S_"):
        return _Artifacts(message="Only 2S Potato results are supported.")

    if _stem_has_bad_separator(potato):
        return _Artifacts()

    parent = Path(os.environ.get("POTATODIR") or "/potatodata")
    if potato.dca_upload_flag is False:
        parent /= "NotUploading"
        grader_dirs = (_directory("NOT_UPLOADING_GRADER_FILES_DIR", parent / "Grader"),)
        analysis_dirs = (
            _directory("NOT_UPLOADING_ANALYZER_FILES_DIR", parent / "Analyzer"),
        )
        root_dirs = _dropbox_directories("NOT_UPLOADING_DROPBOX_FILES_DIR", parent)
    else:
        grader_dirs = (_directory("GRADER_FILES_DIR", parent / "Grader"),)
        analysis_dirs = (_directory("ANALYZER_FILES_DIR", parent / "Analyzer"),)
        output = _directory("TEST_OUTPUT_FILES_DIR", parent / "TestOutput")
        if potato.dca_upload_flag is True:
            root_dirs = (output,)
        else:
            root_dirs = (
                *_dropbox_directories("DROPBOX_FILES_DIR", parent),
                _directory("NEED_REVIEW_FILES_DIR", parent / "NeedReview"),
                output,
            )

    temperature = potato.temperature
    tokens = [f"{temperature:+d}"]
    if temperature >= 0:
        tokens.append(f"{temperature:d}")
    if temperature == 0:
        tokens.append("-0")
    stems = [
        f"{potato.module_name}_{potato.working_datetime:%Y-%m-%d_%Hh%Mm%Ss}"
        f"_{token}C_{potato.test_type}_{potato.ph2acf_version}"
        for token in tokens
    ]
    analysis_suffix = f"_ANALYSIS_{potato.analysis_version}"
    grader_suffix = f"{analysis_suffix}_{potato.grade}_{potato.grader_version}.xml"
    grader = None
    matched_stem = None
    for prefix in stems:
        path = _exact_file(grader_dirs, prefix + grader_suffix)
        if path is not None:
            if grader is not None:
                return _Artifacts(message=_AMBIGUOUS)
            grader, matched_stem = path, prefix

    # A grader name pins the whole triplet, even if a companion is absent.
    # Otherwise any surviving companions must agree on one temperature token.
    artifacts = _Artifacts()
    for prefix in (matched_stem,) if matched_stem is not None else stems:
        root_basename = prefix + ".root"
        analysis = _exact_file(analysis_dirs, prefix + analysis_suffix + ".xml")
        root = _exact_file(root_dirs, root_basename)
        if grader is not None or analysis is not None or root is not None:
            if artifacts.root_basename is not None:
                return _Artifacts(message=_AMBIGUOUS)
            artifacts = _Artifacts(grader, analysis, root, root_basename=root_basename)
    return artifacts


_Values = dict[str, str]
_AnalysisScope = Literal["module", "grade", "other aggregates", "cbc", "all cbcs"]


@dataclass(frozen=True)
class _Field:
    tag: str
    description: str = ""
    optional: bool = False


@dataclass(frozen=True)
class _Source:
    fields: tuple[_Field, ...]
    scope: _AnalysisScope


@dataclass(frozen=True)
class _Projection:
    sources: tuple[_Source, ...]
    plots: list[_Plot]


@dataclass(frozen=True)
class _Measurement:
    label: str
    side: str | None
    projection: _Projection
    split_noise: _Projection | None = None


def _source(*fields: str | _Field, scope: _AnalysisScope = "grade") -> _Source:
    return _Source(
        tuple(_Field(field) if isinstance(field, str) else field for field in fields),
        scope,
    )


def _plot(
    scope, *names: str, side: str | None = None, fallback: str | None = None
) -> _Plot:
    rule: _Plot = {"scope": scope, "names": list(names)}
    if side is not None:
        rule["side"] = side
    if fallback is not None:
        rule["fallback"] = [fallback]
    return rule


def _make_registry() -> dict[str, _Measurement]:
    """Define analysis inputs and ROOT selectors together for each emitted 2S grade."""
    registry: dict[str, _Measurement] = {}

    def add(key, label, *sources, plots, side=None, split_noise=None):
        if side is not None:
            key, label = f"{side}_{key}", f"{label} ({side})"
        registry[key] = _Measurement(
            label, side, _Projection(sources, plots), split_noise
        )

    carrier = _source(_Field("TEMP_C", "carrier, °C"), scope="module")
    add(
        "SENSOR_TEMP",
        "Sensor temperature",
        _source(_Field("SENSOR_TEMP_C", "°C")),
        carrier,
        plots=[
            _plot("monitor-optical", "LpGBT_DQM_SensorTemp"),
            _plot("literal", "Monitor/CARRIER_Temperature"),
        ],
    )
    lv_plot = [_plot("literal", "Monitor/LV_Current", "MonitorHistory/LV_Current")]
    add(
        "LV_CURR",
        "LV current",
        _source(_Field("LV_CURR_MOD_UNCON_A", "A"), _Field("LV_CURR_MOD_CON_A", "A")),
        plots=lv_plot,
    )
    add(
        "LV_POWER",
        "LV power consumption",
        _source(_Field("LV_CURR_DUR_IV_A", "A"), _Field("LV_CURR_MOD_END_TEST_A", "A")),
        plots=lv_plot,
    )
    iv_plot = [_plot("literal", "IV/IV_Current")]
    for voltage in (200, 350, 600, 800):
        key = f"HV_CURR_{voltage}V"
        add(
            key,
            f"HV current at {voltage} V",
            _source(_Field(f"{key}_UA", "µA")),
            plots=iv_plot,
        )
    for high, low in ((350, 200), (800, 600)):
        key = f"IV_RATIO_{high}V{low}V"
        add(
            key,
            f"IV ratio {high} V / {low} V",
            _source(
                key,
                _Field(f"HV_CURR_{high}V_UA", "µA", optional=True),
                _Field(f"HV_CURR_{low}V_UA", "µA", optional=True),
            ),
            plots=iv_plot,
        )
    add(
        "IV_BREAKDOWN",
        "Breakdown voltage",
        _source(_Field("IV_BREAKDOWN_V", "V")),
        plots=iv_plot,
    )

    for side in (None, *_SIDES):

        def hybrid_plot(name, cbc_fallback=None):
            return _plot("hybrid", name, side=side, fallback=cbc_fallback)

        def cbc_plot(*names):
            return _plot("cbc", *names, side=side)

        pooled_noise = hybrid_plot("NoiseDistribution", "NoiseDistribution")
        add(
            "NOISE_AVG",
            "Noise mean",
            _source("NOISE_AVG"),
            carrier,
            side=side,
            plots=[pooled_noise],
            split_noise=_Projection(
                (_source("NOISE_AVG_TOP", "NOISE_AVG_BOT"), carrier),
                [
                    hybrid_plot("StripChannelNoiseTop", "ChannelNoiseTop"),
                    hybrid_plot("StripChannelNoiseBottom", "ChannelNoiseBottom"),
                ],
            ),
        )
        add(
            "NOISE_RMS",
            "Noise RMS",
            _source("NOISE_RMS"),
            side=side,
            plots=[pooled_noise],
        )
        for key, label, fields in (
            ("PED_AVG", "Pedestal mean", ("PED_AVG", "PED_RMS")),
            ("PED_RMS", "Pedestal RMS", ("PED_RMS",)),
        ):
            add(
                key,
                label,
                _source(*fields),
                side=side,
                plots=[cbc_plot("PedestalDistribution")],
            )

        for prefix, label, plot in (
            ("NOISE", "Noise", hybrid_plot("StripChannelNoise", "ChannelNoise")),
            ("PED", "Pedestal", cbc_plot("ChannelPedestal")),
        ):
            for cut, context in (
                ("LOW", ("LOW",)),
                ("HIGH", ("HIGH",)),
                ("TOTAL", ("LOW", "HIGH")),
            ):
                key = f"{prefix}_NOUTL_{cut}"
                add(
                    key,
                    f"{label} outliers, {cut.lower()}",
                    _source(
                        key,
                        *(
                            _Field(f"{prefix}_OUTL_{tag}", optional=True)
                            for tag in context
                        ),
                    ),
                    side=side,
                    plots=[plot],
                )
        add(
            "NOISE_NOUTL_LOW_BUMPS",
            "Noise outliers, low (bumps only)",
            _source(
                "NOISE_NOUTL_LOW_BUMPS",
                _Field(
                    "NOISE_OUTL_LOW",
                    "all low outliers, not bumps-filtered",
                    optional=True,
                ),
            ),
            side=side,
            plots=[hybrid_plot("StripChannelNoise", "ChannelNoise")],
        )
        for cut in ("LOW", "HIGH"):
            add(
                f"CHIP_NOISE_{cut}",
                f"CBC noise out of range, {cut.lower()}",
                _source("NOISE_NOUTL_LOW", "NOISE_NOUTL_HIGH", scope="cbc"),
                side=side,
                plots=[cbc_plot("ChannelNoise")],
            )

        for old_key, sensor, sensor_label in (
            ("TOP_SSA", "TOP", "top"),
            ("BOT_MPA", "BOT", "bottom"),
        ):
            for cut, label in (("OCC", "occupancy driven"), ("SN3", "3 sigma")):
                key = f"COM_NOISE_OUTL_{old_key}_{cut}"
                tag = f"COM_NOISE_OUTL_{sensor}_FRAC_{cut}"
                token = f"CommonNoiseHits{sensor_label.title()}_"
                sources = [_source(tag)]
                if cut == "SN3":
                    fraction = _Field(tag, optional=True)
                    sources.extend(
                        (
                            _source(fraction, scope="other aggregates"),
                            _source(
                                fraction,
                                _Field("NOISE_NOUTL_HIGH", optional=True),
                                scope="all cbcs",
                            ),
                        )
                    )
                    names = (token + "SigmaNoise_3.00", token + "SigmaNoise_3,00")
                else:
                    names = (token + "OccupancyDriven",)
                add(
                    key,
                    f"Common noise, {label} ({sensor_label})",
                    *sources,
                    side=side,
                    plots=[cbc_plot(*names) if side else _plot("optical", *names)],
                )

        for setting, label, field in (
            ("0MIP", "no injection", "CH_OCC_0MIP_N_BAD"),
            ("0P5MIP", "0.5 MIP injection", "CH_OCC_0P5MIP_N_BAD"),
            ("0P5MIP_BUMPS", "0.5 MIP injection, bumps only", "CH_OCC_0P5MIP_N_BUMPS"),
        ):
            names = ("0.000", "0,000") if setting == "0MIP" else ("0.500", "1,000")
            add(
                f"CH_OCC_{setting}",
                f"Channel occupancy, {label}",
                _source(field, scope="cbc"),
                side=side,
                plots=[
                    cbc_plot(*(f"ChannelOccupancy_Injection_{n}_MIP" for n in names))
                ],
            )

    add(
        "VTRX_YIELD",
        "VTRx light yield",
        _source("VTRX_YIELD_AVG", "VTRX_YIELD_MOD_SLOPE", "VTRX_YIELD_BIAS_SLOPE"),
        plots=[_plot("optical", "VTRx_LightYieldScan")],
    )
    for power, label, token in (
        ("0P3", "0.3", "0.333333"),
        ("0P7", "0.7", "0.666667"),
        ("1P0", "1.0", "1.000000"),
    ):
        prefix = "LpGBT_EyeOpeningScan_Power_"
        plots = [_plot("optical", prefix + token, prefix + token.replace(".", ","))]
        for cut, name, field in (
            ("OFF", "offset", "OFF"),
            ("WIDTH", "width", "TIME_WIDTH"),
            ("AREA", "area", "AREA"),
        ):
            add(
                f"LPGBT_EYE_{cut}_POW_{power}",
                f"lpGBT eye opening {name}, {label} power",
                _source(f"LPGBT_EYE_{field}_POW{power}"),
                plots=plots,
            )
    for key, label, counter in (
        ("BERT", "BERT error rate", "BERTerrorRate"),
        ("FEC", "FEC rate", "FECerrorCounter"),
    ):
        add(
            key,
            label,
            _source(f"{key}_ERR", "BERT_NBITS"),
            plots=[_plot("optical", counter), _plot("optical", "BERTtestedBitCounter")],
        )

    for side in _SIDES:

        def pattern_plots(name, settings=""):
            return [
                _plot("hybrid", f"{name}PatternMatching{field}{settings}", side=side)
                for field in ("ErrorRate", "TestedBits")
            ]

        add(
            "REG_MATCH",
            "Register matching efficiency",
            _source("CIC_REG_MATCH_EFF"),
            _source("CHIP_REG_MATCH_EFF", scope="cbc"),
            side=side,
            plots=[_plot("hybrid", "RegisterMatchingEfficiency", side=side)],
        )
        for lane, signals in (
            ("L1", ("L1",)),
            ("STUB", tuple(f"STUB{i}" for i in range(5))),
        ):
            add(
                f"CIC_LPGBT_PH_AL_{lane}",
                f"CIC-to-lpGBT phase alignment efficiency, {lane}",
                _source(
                    *(f"CIC_LPGBT_PH_AL_EFF_{side}_{signal}" for signal in signals),
                    scope="module",
                ),
                side=side,
                plots=[_plot("optical", "CICtoLpGBT_PhaseAlignmentEfficiency")],
            )
            add(
                f"CIC_LPGBT_P_MATCH_{lane}",
                f"CIC-to-lpGBT pattern matching, {lane}",
                _source(
                    *(
                        f"CIC_LPGBT_P_MATCH_{field}_{signal}"
                        for signal in signals
                        for field in ("ERR", "NBITS")
                    )
                ),
                side=side,
                plots=pattern_plots("CICtoLpGBT_"),
            )
            add(
                f"CHIP_CIC_P_MATCH_{lane}",
                f"CBC-to-CIC pattern matching, {lane}",
                _source(
                    f"CHIP_CIC_P_MATCH_ERR_{lane}",
                    f"CHIP_CIC_P_MATCH_NBITS_{lane}",
                    scope="cbc",
                ),
                side=side,
                plots=pattern_plots("CBCtoCIC_"),
            )
            for sig, current in enumerate((0, 8, 14)):
                signal = f"SIG{sig}_{lane}"
                add(
                    f"CHIP_CIC_PH_SCAN_{signal}",
                    f"CBC-to-CIC phase scan, SLVS {current}, {lane}",
                    _source("CHIP_CIC_PH_ERR_SLVS_SET"),
                    _source(
                        _Field(f"CHIP_CIC_PH_ERR_{signal}", "longest good phase chain"),
                        _Field(
                            f"CHIP_CIC_PH_NBITS_{signal}", "tested bits", optional=True
                        ),
                        scope="cbc",
                    ),
                    side=side,
                    plots=[
                        _plot(
                            "hybrid",
                            f"CBCtoCIC_PhaseScan{field}_CBC_SLVScurrent_{current}",
                            side=side,
                        )
                        for field in ("ErrorRate", "TestedBits")
                    ],
                )
            for current in (1, 3, 5):
                for polarity in (0, 1):
                    for strength in (1, 4, 7):
                        setting = f"SLVS{current}_POL{polarity}_STR{strength}_{lane}"
                        suffix = f"_CIC_SLVScurrent_{current}_LpGBT_Clock_Polarity_{polarity}_Clock_Strength_{strength}"
                        add(
                            f"CIC_LPGBT_{setting}",
                            f"CIC-to-lpGBT phase scan, SLVS {current}, polarity {polarity}, clock strength {strength}, {lane}",
                            _source(
                                _Field(
                                    f"CIC_LPGBT_ERR_{setting}",
                                    "longest good phase chain",
                                ),
                                _Field(
                                    f"CIC_LPGBT_NBITS_{setting}",
                                    "tested bits",
                                    optional=True,
                                ),
                            ),
                            side=side,
                            plots=pattern_plots("CICtoLpGBT_", suffix),
                        )
    return registry


_REGISTRY = _make_registry()


def _index_fields(data: ET.Element) -> _Values:
    return {field.tag: (field.text or "").strip() for field in data}


def _read_module(
    path: Path | None, root_basename: str | None
) -> tuple[ET.Element, _Values] | None:
    if path is None:
        return None
    try:
        document = ET.parse(path).getroot()
    except (OSError, ET.ParseError, LookupError, ValueError):
        return None
    dataset = document.find("DATA_SET")
    if dataset is None:
        return None
    kind = dataset.find("PART/KIND_OF_PART")
    if kind is not None and (kind.text or "").strip() != "2S Module":
        return None
    data = dataset.find("DATA")
    if data is None:
        return None
    values = _index_fields(data)
    if "ROOT_FILE" in values and values["ROOT_FILE"] != root_basename:
        return None
    return dataset, values


@dataclass(frozen=True)
class _Analysis:
    module: _Values
    hybrids: dict[str, _Values]
    chips: dict[str, list[tuple[str, _Values]]]

    def aggregates(
        self, scope: _AnalysisScope, side: str | None
    ) -> Iterator[tuple[str, _Values]]:
        if scope in ("cbc", "all cbcs"):
            for chip_side in _SIDES if side is None or scope == "all cbcs" else (side,):
                yield from self.chips[chip_side] or ((f"{chip_side} CBC", {}),)
        elif scope == "other aggregates":
            if side is not None:
                yield "Module", self.module
            for hybrid_side in _SIDES:
                if hybrid_side != side:
                    yield hybrid_side, self.hybrids.get(hybrid_side, {})
        elif scope == "module" or side is None:
            yield "Module", self.module
        else:
            yield side, self.hybrids.get(side, {})


def _index_analysis(dataset: ET.Element, module: _Values) -> _Analysis:
    hybrid_path = "CHILD_DATA_SET/DATA_SET"
    hybrids = {}
    for element in dataset.findall(f"{hybrid_path}/DATA"):
        data = _index_fields(element)
        side = _SIDE_BY_HYBRID.get(data.get("HYB_SIDE"))
        if side is not None:
            hybrids[side] = data

    chips = {side: [] for side in _SIDES}
    for element in dataset.findall(f"{hybrid_path}/{hybrid_path}/DATA"):
        data = _index_fields(element)
        side = _SIDE_BY_HYBRID.get(data.get("HYB_SIDE"))
        if side is not None and data.get("CHIP_TYPE") == "CBC":
            identity = (
                data.get("CHIP_POS_HYB")
                or data.get("CHIP_SERIAL")
                or len(chips[side]) + 1
            )
            chips[side].append((f"{side} CBC {identity}", data))
    return _Analysis(module, hybrids, chips)


def _project_grade(
    key: str, grade: str, measurement: _Measurement, analysis: _Analysis | None
) -> _GradeGroup:
    projection = measurement.projection
    split = measurement.split_noise
    if analysis is None:
        plots = split.plots + projection.plots if split else projection.plots
        return _GradeGroup(
            key,
            measurement.label,
            grade,
            [("Analysis unavailable", None)],
            plots or None,
            grade_help(key),
        )
    if (
        split
        and analysis.module.get("NOISE_AVG_TOP")
        and analysis.module.get("NOISE_AVG_BOT")
    ):
        projection = split

    inputs = []
    for source in projection.sources:
        for label, values in analysis.aggregates(source.scope, measurement.side):
            for field in source.fields:
                value = values.get(field.tag)
                if value or not field.optional:
                    description = f" ({field.description})" if field.description else ""
                    inputs.append(
                        (f"{label}: {field.tag}{description}", value or _MISSING)
                    )
    return _GradeGroup(
        key, measurement.label, grade, inputs, projection.plots or None, grade_help(key)
    )


def load_potato_grades(artifacts: _Artifacts) -> _GradeDetail:
    """Project grade XML in document order, with raw values from their analyzer scopes."""
    groups, summaries, notices = [], [], []
    if artifacts.message is None:
        grading = _read_module(artifacts.grader, artifacts.root_basename)
        analyzer = _read_module(artifacts.analysis, artifacts.root_basename)
        if grading is None:
            notices.append("Grading XML unavailable.")
        if analyzer is None:
            notices.append("Analysis XML unavailable.")
        if grading is not None:
            analysis = _index_analysis(*analyzer) if analyzer is not None else None
            for key, grade in grading[1].items():
                if grade in _HIDDEN_GRADES:
                    continue
                if key in ("FEHR_OVERALL", "FEHL_OVERALL"):
                    summaries.append((f"{key[:4]} overall", grade))
                elif key in _REGISTRY:
                    groups.append(_project_grade(key, grade, _REGISTRY[key], analysis))
            if not groups:
                notices.append("No graded 2S measurements.")
    return _GradeDetail(groups, summaries, notices)
