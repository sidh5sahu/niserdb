from __future__ import annotations
from dataclasses import dataclass

CUTS_VERSION = "v0-00"


@dataclass(frozen=True)
class GradeHelp:
    weight: int
    must_pass: bool
    cuts: tuple[str, ...]


_CHAIN = ("A: longest good phase chain >= 5 links", "B: >= 2", "C: >= 1", "F: < 1")

_BASE_HELP = {
    "SENSOR_TEMP": GradeHelp(
        30, False, ("A: |SENSOR_TEMP_C - TEMP_C| <= 10 °C", "otherwise C")
    ),
    "LV_CURR": GradeHelp(
        30,
        False,
        (
            "A: LV_CURR_MOD_UNCON_A <= 0.4 A and LV_CURR_MOD_CON_A <= 0.55 A",
            "otherwise C",
        ),
    ),
    "LV_POWER": GradeHelp(
        30,
        False,
        (
            "A: 0.2 <= LV_CURR_DUR_IV_A <= 0.45 A and 0.35 <= LV_CURR_MOD_END_TEST_A <= 0.55 A",
            "otherwise C",
        ),
    ),
    "HV_CURR_200V": GradeHelp(
        80, True, ("A: |HV_CURR_200V_UA| <= 5 µA", "otherwise C")
    ),
    "HV_CURR_350V": GradeHelp(
        80, True, ("A: |HV_CURR_350V_UA| <= 10 µA", "otherwise C")
    ),
    "HV_CURR_600V": GradeHelp(
        80, True, ("A: |HV_CURR_600V_UA| <= 10 µA", "otherwise C")
    ),
    "HV_CURR_800V": GradeHelp(
        50, False, ("A: |HV_CURR_800V_UA| <= 20 µA", "otherwise C")
    ),
    "IV_RATIO_350V200V": GradeHelp(
        50, False, ("A: IV_RATIO_350V200V <= 2.5", "otherwise C")
    ),
    "IV_RATIO_800V600V": GradeHelp(
        50, False, ("A: IV_RATIO_800V600V <= 2.5", "otherwise C")
    ),
    "IV_BREAKDOWN": GradeHelp(
        80,
        True,
        ("A: IV_BREAKDOWN_V >= 798 V", "B: >= 500 V", "C: >= 300 V", "F: < 300 V"),
    ),
    "NOISE_AVG": GradeHelp(
        100,
        True,
        (
            "A window by sensor spacing and carrier TEMP_C: 18 warm 4.5-7.5, 18 cold 3.5-6.5, 40 warm 4.5-8, 40 cold 3.5-7",
            "bottom-sensor windows: 18 warm 4.5-7.5, 18 cold 3.5-6.5, 40 warm 4.5-8.5, 40 cold 3.5-7.5",
            "outside the window C; value <= 0 T (test did not run)",
        ),
    ),
    "NOISE_RMS": GradeHelp(
        30,
        False,
        ("A: NOISE_RMS <= 0.6", "B: <= 0.9", "C: > 0.9", "<= 0 T (test did not run)"),
    ),
    "PED_AVG": GradeHelp(
        10,
        False,
        (
            "A: PED_AVG inside PED_AVG +/- 2 * PED_RMS",
            "otherwise C",
            "<= 0 T (test did not run)",
        ),
    ),
    "PED_RMS": GradeHelp(
        100,
        True,
        ("A: PED_RMS <= 0.5", "B: <= 0.8", "C: > 0.8", "<= 0 T (test did not run)"),
    ),
    "NOISE_NOUTL_LOW": GradeHelp(
        10,
        False,
        (
            "A: <= 1 % of strips (<= 81 module, <= 20 hybrid)",
            "B: <= 3 % (<= 243 module, <= 60 hybrid)",
            "C: above B",
        ),
    ),
    "NOISE_NOUTL_HIGH": GradeHelp(
        10,
        False,
        (
            "A: <= 1 % of strips (<= 81 module, <= 20 hybrid)",
            "B: <= 3 % (<= 243 module, <= 60 hybrid)",
            "C: above B",
        ),
    ),
    "NOISE_NOUTL_TOTAL": GradeHelp(
        100,
        True,
        (
            "A: <= 2 % (<= 162 module, <= 40 hybrid)",
            "B: <= 4 % (<= 325 module, <= 81 hybrid)",
            "C: <= 8 % (<= 650 module, <= 162 hybrid)",
            "F: > 8 %",
        ),
    ),
    "NOISE_NOUTL_LOW_BUMPS": GradeHelp(
        100,
        True,
        (
            "A: <= 0.2 % (<= 16 module, <= 4 hybrid)",
            "otherwise C (the A and B cuts are equal)",
        ),
    ),
    "PED_NOUTL_LOW": GradeHelp(
        10,
        False,
        (
            "A: <= 1 % of strips (<= 81 module, <= 20 hybrid)",
            "B: <= 3 % (<= 243 module, <= 60 hybrid)",
            "C: above B",
        ),
    ),
    "PED_NOUTL_HIGH": GradeHelp(
        10,
        False,
        (
            "A: <= 1 % of strips (<= 81 module, <= 20 hybrid)",
            "B: <= 3 % (<= 243 module, <= 60 hybrid)",
            "C: above B",
        ),
    ),
    "PED_NOUTL_TOTAL": GradeHelp(
        100,
        True,
        (
            "A: <= 2 % (<= 162 module, <= 40 hybrid)",
            "B: <= 4 % (<= 325 module, <= 81 hybrid)",
            "C: > 4 %",
        ),
    ),
    "CHIP_NOISE_LOW": GradeHelp(
        100,
        True,
        (
            "C: a CBC has >= 90 % of its strips below the noise window, with at most 1 such CBC per hybrid",
            "otherwise A",
        ),
    ),
    "CHIP_NOISE_HIGH": GradeHelp(
        100,
        True,
        (
            "C: a CBC has >= 90 % of its strips above the noise window, with at most 1 such CBC per hybrid",
            "otherwise A",
        ),
    ),
    "COM_NOISE_OUTL_TOP_SSA_OCC": GradeHelp(
        20,
        False,
        ("A: <= 20 % common-noise outlier hits", "B: <= 30 %", "C: <= 100 % (no F)"),
    ),
    "COM_NOISE_OUTL_BOT_MPA_OCC": GradeHelp(
        20,
        False,
        ("A: <= 20 % common-noise outlier hits", "B: <= 30 %", "C: <= 100 % (no F)"),
    ),
    "COM_NOISE_OUTL_TOP_SSA_SN3": GradeHelp(
        80,
        True,
        (
            "A: <= 20 % common-noise outlier hits on 3 sigma",
            "B: <= 30 %",
            "C: <= 100 % (no F)",
            "relaxed cuts A <= 30 %, B <= 50 %, C <= 100 % apply when at most 2 chips per hybrid fail and each has fewer than 8 high-noise channels",
        ),
    ),
    "COM_NOISE_OUTL_BOT_MPA_SN3": GradeHelp(
        80,
        True,
        (
            "A: <= 20 % common-noise outlier hits on 3 sigma",
            "B: <= 30 %",
            "C: <= 100 % (no F)",
            "relaxed cuts A <= 30 %, B <= 50 %, C <= 100 % apply when at most 2 chips per hybrid fail and each has fewer than 8 high-noise channels",
        ),
    ),
    "CH_OCC_0MIP": GradeHelp(
        100,
        True,
        (
            "A: <= 1 % bad channels (<= 81 module, <= 20 hybrid)",
            "B: <= 10 % (<= 812 module, <= 203 hybrid)",
            "C: above B (no F)",
        ),
    ),
    "CH_OCC_0P5MIP": GradeHelp(
        50,
        False,
        (
            "A: <= 1 % bad channels (<= 81 module, <= 20 hybrid)",
            "B: <= 2 % (<= 162 module, <= 40 hybrid)",
            "C: above B (no F)",
        ),
    ),
    "CH_OCC_0P5MIP_BUMPS": GradeHelp(
        100, True, ("A: <= 0.1 % (<= 8 module, <= 2 hybrid)", "otherwise C")
    ),
    "VTRX_YIELD": GradeHelp(
        50,
        True,
        (
            "C when VTRX_YIELD_MOD_SLOPE > -1 or VTRX_YIELD_BIAS_SLOPE < 2",
            "otherwise A: VTRX_YIELD_AVG >= 0.75",
            "B: >= 0.5",
            "C: < 0.5",
        ),
    ),
    "LPGBT_EYE_OFF_POW_0P3": GradeHelp(
        10,
        False,
        (
            "A: |LPGBT_EYE_OFF_POW0P3 - 15.5| <= 5.5",
            "B uses the same cut as A and is never awarded",
            "C: <= 10",
            "F: > 10",
        ),
    ),
    "LPGBT_EYE_OFF_POW_0P7": GradeHelp(
        100,
        True,
        (
            "A: |LPGBT_EYE_OFF_POW0P7 - 15.5| <= 5.5",
            "B uses the same cut as A and is never awarded",
            "C: <= 10",
            "F: > 10",
        ),
    ),
    "LPGBT_EYE_OFF_POW_1P0": GradeHelp(
        100,
        False,
        (
            "A: |LPGBT_EYE_OFF_POW1P0 - 15.5| <= 5.5",
            "B uses the same cut as A and is never awarded",
            "C: <= 10",
            "F: > 10",
        ),
    ),
    "LPGBT_EYE_WIDTH_POW_0P3": GradeHelp(
        10,
        False,
        (
            "A: <= 10 % of the 400 ps cycle (<= 40 ps)",
            "B: <= 20 % (<= 80 ps)",
            "C: <= 30 % (<= 120 ps)",
            "F: > 30 %",
        ),
    ),
    "LPGBT_EYE_WIDTH_POW_0P7": GradeHelp(
        10,
        False,
        (
            "A: <= 10 % of the 400 ps cycle (<= 40 ps)",
            "B: <= 20 % (<= 80 ps)",
            "C: <= 30 % (<= 120 ps)",
            "F: > 30 %",
        ),
    ),
    "LPGBT_EYE_WIDTH_POW_1P0": GradeHelp(
        30,
        False,
        (
            "A: <= 10 % of the 400 ps cycle (<= 40 ps)",
            "B: <= 20 % (<= 80 ps)",
            "C: <= 30 % (<= 120 ps)",
            "F: > 30 %",
        ),
    ),
    "LPGBT_EYE_AREA_POW_0P3": GradeHelp(
        10,
        False,
        (
            "A: >= 50 % of the scanned area",
            "B: >= 40 %",
            "C uses the same cut as B and is never awarded",
            "F: < 40 %",
        ),
    ),
    "LPGBT_EYE_AREA_POW_0P7": GradeHelp(
        100,
        True,
        (
            "A: >= 50 % of the scanned area",
            "B: >= 40 %",
            "C uses the same cut as B and is never awarded",
            "F: < 40 %",
        ),
    ),
    "LPGBT_EYE_AREA_POW_1P0": GradeHelp(
        100,
        False,
        (
            "A: >= 50 % of the scanned area",
            "B: >= 40 %",
            "C uses the same cut as B and is never awarded",
            "F: < 40 %",
        ),
    ),
    "BERT": GradeHelp(
        100,
        True,
        ("A: BERT_ERR / BERT_NBITS <= 1e-11", "B: <= 1e-10", "C: <= 1e-9", "F: > 1e-9"),
    ),
    "FEC": GradeHelp(
        80,
        True,
        ("A: FEC_ERR / BERT_NBITS <= 1e-11", "B: <= 1e-10", "C: <= 1e-9", "F: > 1e-9"),
    ),
    "REG_MATCH": GradeHelp(
        100,
        True,
        (
            "a chip or CIC below 0.99 efficiency counts as failing",
            "A: 0 failing chips",
            "B: <= 2 failing chips",
            "C: > 2 failing chips",
        ),
    ),
    "CIC_LPGBT_PH_AL_L1": GradeHelp(
        100, True, ("A: efficiency > 0.99 for the L1 line", "otherwise F")
    ),
    "CIC_LPGBT_PH_AL_STUB": GradeHelp(
        100, True, ("A: efficiency > 0.99 for all 5 stub lines", "otherwise F")
    ),
    "CIC_LPGBT_P_MATCH_L1": GradeHelp(
        100,
        True,
        (
            "A: error rate <= 5e-5 and tested bits >= 1e5",
            "B and C cuts equal A, so they are never awarded",
            "otherwise F",
            "tested bits below the cut add the W suffix",
        ),
    ),
    "CIC_LPGBT_P_MATCH_STUB": GradeHelp(
        100,
        True,
        (
            "A: error rate <= 1e-7 and tested bits >= 1e6",
            "B and C cuts equal A, so they are never awarded",
            "otherwise F",
            "tested bits below the cut add the W suffix",
        ),
    ),
    "CHIP_CIC_P_MATCH_L1": GradeHelp(
        100,
        True,
        (
            "per CBC A: <= 1 %",
            "B: <= 5 %",
            "C: <= 100 %",
            "all CBCs A gives A; any F gives F; otherwise B when B-CBCs outnumber C-CBCs, else C",
            "tested bits < 1e5 adds the W suffix",
        ),
    ),
    "CHIP_CIC_P_MATCH_STUB": GradeHelp(
        100,
        True,
        (
            "per CBC A: <= 1 %",
            "B: <= 5 %",
            "C: <= 100 %",
            "all CBCs A gives A; any F gives F; otherwise B when B-CBCs outnumber C-CBCs, else C",
            "A/B relax to 6 %/10 % when exactly one stub is stuck at 1.0 and the best SLVS stubs grade is A, B or C",
            "tested bits < 1e6 adds the W suffix",
        ),
    ),
    "CHIP_CIC_PH_SCAN_SIG0_L1": GradeHelp(100, True, _CHAIN),
    "CHIP_CIC_PH_SCAN_SIG0_STUB": GradeHelp(100, True, _CHAIN),
    "CHIP_CIC_PH_SCAN_SIG1_L1": GradeHelp(50, True, _CHAIN),
    "CHIP_CIC_PH_SCAN_SIG1_STUB": GradeHelp(50, True, _CHAIN),
    "CHIP_CIC_PH_SCAN_SIG2_L1": GradeHelp(10, False, _CHAIN),
    "CHIP_CIC_PH_SCAN_SIG2_STUB": GradeHelp(10, False, _CHAIN),
}


def grade_help(key: str) -> GradeHelp | None:
    if key.startswith(("FEHR_", "FEHL_")):
        key = key[5:]
    if key in _BASE_HELP:
        return _BASE_HELP[key]

    # CIC_LPGBT_SLVS{1,3,5}_POL{0,1}_STR{1,4,7}_{L1,STUB}
    if not key.startswith("CIC_LPGBT_SLVS"):
        return None
    parts = key.split("_")
    if len(parts) < 6:
        return None
    slvs = parts[2]  # SLVS1, SLVS3, SLVS5
    str_part = next((part for part in parts if part.startswith("STR")), None)
    if str_part is None:
        return None

    _SLVS_HELP = {
        ("SLVS1", "STR1"): GradeHelp(10, False, _CHAIN),
        ("SLVS1", "STR4"): GradeHelp(10, False, _CHAIN),
        ("SLVS1", "STR7"): GradeHelp(10, False, _CHAIN),
        ("SLVS3", "STR1"): GradeHelp(10, False, _CHAIN),
        ("SLVS3", "STR4"): GradeHelp(80, True, _CHAIN),
        ("SLVS3", "STR7"): GradeHelp(80, True, _CHAIN),
        ("SLVS5", "STR1"): GradeHelp(10, False, _CHAIN),
        ("SLVS5", "STR4"): GradeHelp(80, True, _CHAIN),
        ("SLVS5", "STR7"): GradeHelp(100, True, _CHAIN),
    }
    return _SLVS_HELP.get((slvs, str_part))
