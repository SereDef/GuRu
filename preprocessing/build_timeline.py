#!/usr/bin/env python3
"""Build assets/timeline.csv: one row per individual <wave> in the file-name protocol.

Input
-----
documentation/guru-build.qmd                     canonical wave list (period callouts)
preprocessing/Report_DatawikiFiles_corrected3.xlsx   file -> wave assignment
assets/variable_metadata_<date>.parquet          quartiles of the age variables

Output
------
assets/welcome_timeline.csv

Rules
-----
* Aggregate/collection waves (those containing '.') are **decomposed** into their
  source waves - `ur.10-14yr` becomes `urc10yr` + `urc13yr`, each with its own age.
  A file that aggregates several draws is listed under every source wave, so
  `file_count` sums to more than the number of real files; `file_count_unique_to_wave`
  counts only files whose wave is solely this one.
* `ms.*` (multiple-sources) waves are dropped - their contributing waves cannot be
  enumerated reliably. Every wave the protocol lists is present regardless, so the
  individual visits those files draw on still appear.
* `*Intake*` keeps a span, because intake timing is variable by design. See
  DOCUMENTED_SPAN: the maternal intake questionnaires run 10wg to 20 weeks after birth,
  the maternal intake visit 10wg to birth. These are protocol ranges, not measured
  distributions, so `age_source` reads "documented span (no age variable)".
* Ages are years relative to birth; prenatal is negative, -(40 - gestational_week)/52.
* `in_protocol` is FALSE for source waves the decomposition needs but guru-build.qmd
  does not yet list (e.g. `urc13yr`).
* `q1_age`/`q3_age` come from the parquet summaries of the wave's own age variables, and
  are left empty where no age variable was found. `age_known` is TRUE exactly when they
  are filled.
* `pill_start`/`pill_end`: for an age_known wave, the full min..max age range, widened to
  MIN_PILL_SPAN if narrower than that so it stays clickable. For a wave with no IQR, a flat
  NO_AGE_SPAN of one year centred on the age implied by the wave code - the plot draws
  those without an outline and the legend calls them "age not found".

Run:  python3 preprocessing/build_timeline.py
"""
from __future__ import annotations
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
QMD = ROOT / "documentation" / "guru-build.qmd"
REPORT = ROOT / "preprocessing" / "Report_DatawikiFiles_corrected3.xlsx"
OUT = ROOT / "assets" / "welcome_timeline.csv"
PARQUET = sorted((ROOT / "assets").glob("variable_metadata_*.parquet"))[-1:]

# a pill narrower than this (in years) is widened so it stays readable and clickable
MIN_PILL_SPAN = 0.45
# width given to a wave with no measured age distribution at all: one year, centred
NO_AGE_SPAN = 1.0

# --------------------------------------------------------------------------
# measured ages: (median, min, max, age_variables) in YEARS relative to birth.
# Extracted from assets/variable_metadata_20261127.parquet; months divided by 12.
# --------------------------------------------------------------------------
def _wg(week: float) -> float:
    """Gestational week as years relative to birth: 10wg -> -0.577, 40wg -> 0."""
    return -(40 - week) / 52


# --------------------------------------------------------------------------
# Spans documented in the protocol for waves that carry no age variable, as
# (median, min, max) in years. Intake timing is variable by design: enrolment runs from
# early pregnancy to well after birth, so these are ranges the PI gave, not measured
# distributions - age_source says so and the plot draws them without an outline.
# --------------------------------------------------------------------------
DOCUMENTED_SPAN: dict[str, tuple[float, float, float]] = {
    # maternal intake questionnaires: 10wg -> 20 weeks after birth (confirmed by PI).
    # The median is GR1001's nominal ~12wg, not a measured median.
    "qumIntake1": (_wg(12), _wg(10), 20 / 52),
    "qumIntake2": (_wg(12), _wg(10), 20 / 52),
    # maternal intake visit: 10wg -> 40wg, i.e. birth (confirmed by PI)
    "vimIntake": (_wg(12), _wg(10), 0.0),
}

MEASURED: dict[str, tuple[float, float, float, str]] = {
    # ---- 0-4 questionnaires
    "qum02mo1": (2.804 / 12, 0.4289 / 12, 5.972 / 12, "agem_child_q1.02m"),
    "qum02mo2": (2.804 / 12, 0.4289 / 12, 5.972 / 12, "agem_child_q2.02m"),
    "qum06mo1": (6.335 / 12, 4.19 / 12, 11.91 / 12, "agem_child_q2.06m"),
    "qum06mo2": (6.302 / 12, 4.19 / 12, 11.91 / 12, "agem_child_q1.06m"),
    "qum12mo1": (12.01 / 12, 10.03 / 12, 40.65 / 12, "agem_child_q12m"),
    "qum12mo2": (12.90 / 12, 11.32 / 12, 33.55 / 12, "age_GR1060"),
    "qum18mo": (18.15 / 12, 16.63 / 12, 30.09 / 12, "agem_child_q18m"),
    "qum24mo": (24.22 / 12, 22.43 / 12, 46.55 / 12, "agem_child_q24m"),
    "qum30mo": (30.72 / 12, 28.90 / 12, 60.31 / 12, "agem_child_q30m"),
    "qum36mo": (36.23 / 12, 33.98 / 12, 55.53 / 12, "agem_child_q1.36m"),
    "qup36mo": (36.36 / 12, 35.14 / 12, 53.41 / 12, "agem_child_q2.36m"),
    "qum48mo": (48.27 / 12, 45.86 / 12, 74.13 / 12, "agem_child_q48m"),
    # ---- Focus visits / biosamples (one draw each, same contact)
    "subFocus-vic01mo": (1.485 / 12, 0.8248 / 12, 4.784 / 12, "AGE6W_M; AGE6W_W"),
    "subFocus-vic06mo": (6.335 / 12, 5.081 / 12, 11.02 / 12, "AGE6M_M; AGE6M_W"),
    "subFocus-vic14mo": (14.52 / 12, 11.98 / 12, 20.65 / 12, "AGE14M"),
    "subFocus-vic24mo": (25.11 / 12, 22.57 / 12, 31.61 / 12, "AGE24M_M; AGE24M_W"),
    "subFocus-vic36mo": (37.28 / 12, 34.74 / 12, 48.89 / 12,
                         "AGE36M; AGE36months; age_36months"),
    "subFocus-vih48mo": (51.11 / 12, 48.89 / 12, 57.84 / 12, "AGE_focusvisit04y"),
    # ---- 5-8
    "qum06yr1": (71.40 / 12, 58.73 / 12, 108.9 / 12,
                 "agem_child_q1.05y; agechild_GR1075"),
    "qum06yr2": (72.58 / 12, 58.73 / 12, 106.8 / 12, "agechildGR1076"),
    "qut06yr": (75.27 / 12, 49.85 / 12, 119.7 / 12, "age_TRF"),
    "qum08yr": (8.071, 7.507, 10.78, "agechild_GR1080"),
    "vic06yr": (6.026, 4.83, 9.12,
                "agey5child; agem5child; agey_child_v05y; agem_child_v05y"),
    "vim06yr": (6.026, 4.83, 9.12, "agey_child_v05y"),
    "subPsych-vih07yr": (6.793, 5.859, 10.02, "AGESCQHV5Y"),
    "subMRI-vic08yr": (7.956, 6.059, 10.70,
                       "ageNEPSYchild; ageT1child; ageHANDEDNESSchild"),
    "exc08yr": (7.666, 5.347, 10.94, "Age_years; Age_months"),
    "blc06yr": (6.026, 4.83, 9.12, "age_child5; ageChildYF5; ageChildMF5"),
    "blm06yr": (6.026, 4.83, 9.12, "ageChildYF5"),
    "urc06yr": (6.026, 4.83, 9.12, "age_child5; ageChildMF5"),
    "hac06yr": (6.04, 4.975, 7.888, "ageChildYF5; ageChildMF5"),
    "nsc06yr": (6.026, 4.83, 9.12, "ageChildYF5; ageChildMF5"),
    "sac06yr": (6.026, 4.83, 9.12, "ageChildYF5"),
    # ---- 9-12
    "qum10yr1": (9.673, 8.684, 12.47, "agey_child_q1.09y; AgeChild_CBCL9m"),
    "qum10yr2": (9.799, 8.539, 12.44, "agey_child_q2.09y; AgeChildGR1082"),
    "qup10yr": (9.741, 8.561, 12.40, "agey_child_q3.09y; AgeChild_CBCL9p"),
    "quc10yr": (9.780, 8.616, 12.47, "agey_child_q4.09y"),
    "vic10yr": (9.74, 8.55, 13.0, "agey_child_v09y; AgeChildMRI9_1"),
    "vim10yr": (9.74, 8.55, 13.0, "agey_child_v09y"),
    "blc10yr": (9.73, 8.526, 11.50, "child_age_09y"),
    "blm10yr": (9.73, 8.526, 11.50, "child_age_09y"),
    "urc10yr": (9.74, 8.55, 13.0, "agey_child_v09y"),
    "exc12yr": (11.88, 2.341, 14.16, "AgeChildCito_GR1093"),
    # ---- 13-17
    "qum13yr1": (13.48, 12.54, 16.63, "AGECHILD_GR1093"),
    "qum13yr2": (13.58, 12.59, 16.64, "AGECHILD_GR1094"),
    "quc13yr1": (13.52, 12.57, 16.84, "AGECHILD_GR1095"),
    "quc13yr2": (13.71, 12.61, 16.89, "AGECHILD_GR1096"),
    "vic13yr": (13.54, 12.59, 17.06,
                "AgeChildY_F13; agey_child_v13y; AGECHILD13"),
    "vim13yr": (13.54, 12.59, 17.06, "AGECHILD13"),
    "vip13yr": (13.54, 12.59, 17.06, "AGECHILD13"),
    "vic14yr": (13.82, 12.59, 17.11, "AGEMRI_F13"),
    "blc13yr": (13.52, 12.59, 16.04, "child_age_13y"),
    "urc13yr": (13.54, 12.59, 17.06, "AGECHILD13"),
    "subApp-rec13yr": (13.53, 10.55, 15.16,
                       "agechild13VTdownload; agechild13VTfirst; agechild13VTlast"),
    "subCOVID-quc16yr": (16.38, 14.34, 18.00, "Age_Cleaned_covid1Child"),
    "subCOVID-quc17yr1": (16.63, 14.82, 18.39, "Age_Cleaned_covid2Child"),
    "subCOVID-quc17yr2": (16.88, 14.98, 18.63, "Age_Cleaned_covidFU1Child"),
    "subCOVID-quc17yr3": (17.20, 15.31, 18.83, "Age_Cleaned_covidFU2Child"),
    # ---- 17-22
    "qum18yr1": (18.44, 16.53, 21.75, "agechild_GR1201"),
    "qup18yr": (18.41, 15.94, 22.01, "agechild_GR1202"),
    "quc18yr1": (18.41, 16.52, 21.68,
                 "agey_child_q317y; Age_GR1203; AgeChild_GR1203"),
    "quc18yr2": (18.41, 16.52, 21.68, "Age_GR1204; AgeChild_GR1204"),
    "quc20yr": (20.32, 18.50, 22.22, "agechild_GR1222"),
    "vic18yr": (18.45, 16.19, 21.74,
                "agey_child_v17y; ageChildEEG17; ageChildVA17; agechild_DXA17"),
    "vic19yr": (18.67, 16.19, 21.85, "ageChild_MRI17; agemri_child17y"),
    "subApp-rec18yr": (18.56, 16.49, 22.16,
                       "Age_onboarding_eye_app17Y; ageChild_App17_Teeth1"),
    "subApp-rec19yr": (18.82, 16.79, 22.30, "ageChild_App17_Teeth2"),
}
# swabs/blood/saliva share the Focus visit contact they were taken at
for _draw in ("01mo", "06mo", "14mo", "24mo", "36mo"):
    _src = MEASURED.get(f"subFocus-vic{_draw}")
    if _src:
        for _t in ("ns", "bl", "sa"):
            MEASURED.setdefault(f"subFocus-{_t}c{_draw}", _src)
MEASURED.setdefault("subFocus-nsm24mo", MEASURED["subFocus-vic24mo"])

# --------------------------------------------------------------------------
# how each aggregate wave decomposes.  ms.* is deliberately absent -> dropped.
# {} keys may be subject-conditional: (default, {"Partner": [...]})
# --------------------------------------------------------------------------
# collections kept in the report but left off the timeline, like the ms.* files: a score
# derived from a decade of questionnaires has no single age, and the questionnaires that
# feed it are not documented, so it can be neither placed nor honestly decomposed.
DROP_WAVES = {"qu.Birth-10yr"}

DECOMPOSE: dict[str, object] = {
    "bl.Preg": (["blmIntake", "blm20wg"], {"Partner": ["blpIntake"]}),
    "ur.Preg": (["urmIntake", "urm20wg", "urm30wg"], {}),
    "qu.Preg": (["qumIntake1", "qumIntake2", "qum20wg", "qum30wg"],
                {"Partner": ["qup20wg"]}),
    "vi.Preg": (["vimIntake", "vim20wg", "vim30wg"], {"Partner": ["vipIntake"]}),
    "qu.02-06mo": (["qum02mo1", "qum02mo2", "qum06mo1", "qum06mo2"], {}),
    "qu.02mo-36mo": (["qum02mo1", "qum02mo2", "qum06mo1", "qum06mo2", "qum12mo1",
                      "qum12mo2", "qum18mo", "qum24mo", "qum30mo", "qum36mo"], {}),
    "qu.06mo-04yr": (["qum06mo1", "qum06mo2", "qum12mo1", "qum12mo2", "qum18mo",
                      "qum24mo", "qum30mo", "qum36mo", "qum48mo"], {}),
    "qu.01-04yr": (["qum12mo1", "qum12mo2", "qum18mo", "qum24mo", "qum36mo",
                    "qum48mo"], {}),
    "qu.02-04yr": (["qum24mo", "qum30mo", "qum36mo", "qum48mo"], {}),
    "qu.10yr": (["qum10yr1", "qum10yr2", "qup10yr", "quc10yr"], {}),
    "qu.14-18yr": (["quc13yr1", "vic18yr"], {}),   # menarche: GR1095 + F17 interview
    "vi.14-24mo": (["subFocus-vic14mo", "subFocus-vic24mo"], {}),
    "vi.10-14yr": (["vic10yr", "vic13yr"], {}),
    "vi.10-18yr": (["vic10yr", "vic13yr", "vic18yr"], {}),
    "bl.10-14yr": (["blc10yr", "blc13yr"], {}),
    "ur.10-14yr": (["urc10yr", "urc13yr"], {}),
    "subFocus-vi.01-14mo": (["subFocus-vic01mo", "subFocus-vic06mo",
                             "subFocus-vic14mo"], {}),
    "subFocus-vi.01-24mo": (["subFocus-vic01mo", "subFocus-vic06mo",
                             "subFocus-vic14mo", "subFocus-vic24mo"], {}),
    "bl.Birth-18yr": (["blcBirth", "blc06yr", "blc10yr", "blc13yr", "blc18yr"], {}),
    "bl.Birth-10yr": (["blcBirth", "blc06yr", "blc10yr"], {}),
    "bl.06mo-06yr": (["subFocus-blc06mo", "subFocus-blc14mo", "subFocus-blc24mo",
                      "blc06yr"], {}),
    "subFocus-ns.01-36mo": (["subFocus-nsc01mo", "subFocus-nsc06mo",
                             "subFocus-nsc14mo", "subFocus-nsc24mo",
                             "subFocus-nsc36mo"], {}),
}

# --------------------------------------------------------------------------
DATA_TYPE = {
    "qu": "Questionnaire", "vi": "Visit", "in": "Interview",
    "ex": "ExternalRecord", "re": "Recording", "zc": "ZipCode",
    "bl": "Blood", "ur": "Urine", "sa": "Saliva", "ns": "NasalSwab",
    "ha": "Hair", "fe": "Faeces", "sp": "Sperm",
}
REPORTER = {"m": "mother", "p": "partner", "c": "child",
            "t": "teacher", "h": "home"}

# the five rows of the welcome-page timeline, in display order
DATA_GROUPS = ["Biological samples & molecular data", "Centre visits",
               "Home visits", "Questionnaires & interviews", "Records"]
GROUP_OF_TYPE = {
    "Blood": DATA_GROUPS[0], "Urine": DATA_GROUPS[0], "Saliva": DATA_GROUPS[0],
    "NasalSwab": DATA_GROUPS[0], "Hair": DATA_GROUPS[0], "Faeces": DATA_GROUPS[0],
    "Sperm": DATA_GROUPS[0], "Genotype": DATA_GROUPS[0],
    "Questionnaire": DATA_GROUPS[3], "Interview": DATA_GROUPS[3],
    "ExternalRecord": DATA_GROUPS[4], "Recording": DATA_GROUPS[4],
    "ZipCode": DATA_GROUPS[4],
}

# "Information about" - the legend categories. Keyed on the sorted set of <subject>
# values across the wave's files; anything unlisted falls back to the reporter.
SUBJECTS_TO_LABEL = {
    ("Child",): "Child", ("Mother",): "Mother", ("Partner",): "Partner",
    ("Family",): "Family",
    ("Child", "Mother"): "Mother-child",
    ("Child", "Family", "Mother"): "Mother-child",
    ("Child", "Family"): "Mother-child",
    ("Family", "Mother"): "Mother-child",
    ("Mother", "Partner"): "Mother-partner",
    ("Family", "Mother", "Partner"): "Mother-partner",
    ("Family", "Partner"): "Mother-partner",
    ("Child", "Partner"): "Mother-partner",
    ("Child", "Mother", "Partner"): "Mother-partner",
}
REPORTER_TO_LABEL = {"mother": "Mother", "partner": "Partner", "child": "Child",
                     "teacher": "Teacher", "home": "Mother-child", "": "Child"}


def strip_section(wave: str) -> str:
    """`qum20wg-A` -> `qum20wg`.  A section tag starts with an uppercase letter."""
    return re.sub(r"-[A-Z][A-Za-z0-9,\-]*$", "", str(wave))


def parse_wave(wave: str) -> tuple[str, str, str]:
    """-> (sub_study, data_type, reporter)"""
    sub = re.match(r"^sub([A-Za-z0-9]+)-", wave)
    core = re.sub(r"^sub[A-Za-z0-9]+-", "", wave)
    if wave.startswith("sub") and "-" not in wave:          # subTaqMan, subGWAv3 ...
        return wave[3:], "Genotype", ""
    dtype = DATA_TYPE.get(core[:2], "Other")
    rep = REPORTER.get(core[2:3], "")
    return (sub.group(1) if sub else ""), dtype, rep


def data_group(dtype: str, reporter: str) -> str:
    """Which of the five timeline rows this wave belongs in."""
    if dtype == "Visit":
        return "Home visits" if reporter == "home" else "Centre visits"
    return GROUP_OF_TYPE.get(dtype, "Records")


def information_about(subjects: set[str], reporter: str) -> str:
    """Legend category: the file subjects when they are informative, else the reporter."""
    if reporter == "teacher":
        return "Teacher"
    key = tuple(sorted(s for s in subjects if s and s != "nan"))
    if key in SUBJECTS_TO_LABEL:
        return SUBJECTS_TO_LABEL[key]
    return REPORTER_TO_LABEL.get(reporter, "Child")


def age_from_code(wave: str) -> float | None:
    """Median age implied by the wave code itself."""
    t = re.search(r"(\d{2})(mo|yr|wg)\b", wave)
    if t:
        n, unit = int(t.group(1)), t.group(2)
        if unit == "wg":
            return -(40 - n) / 52
        return n / 12 if unit == "mo" else float(n)
    if "Intake" in wave:
        return -(40 - 12) / 52
    if "Birth" in wave:
        return 0.0
    if "Preg" in wave:
        return -(40 - 20) / 52
    return None


def load_quartiles() -> dict[str, tuple[float, float, float]]:
    """variable name -> (1stQ, median, 3rdQ) exactly as the parquet summary records them.

    Units are whatever the variable uses; convert_to_years() below rescales using the
    median we already trust from MEASURED.
    """
    if not PARQUET:
        print("  ! no variable_metadata parquet found - IQR columns will be empty")
        return {}
    df = pd.read_parquet(PARQUET[0], columns=["variable", "summary"])
    pat = re.compile(r"1stQ:\s*([-\d.e+]+).*?median:\s*([-\d.e+]+).*?3rdQ:\s*([-\d.e+]+)")
    out: dict[str, tuple[float, float, float]] = {}
    for var, summ in zip(df["variable"], df["summary"].astype(str)):
        m = pat.search(summ)                      # first '||' variant wins
        if m:
            try:
                out[str(var)] = tuple(float(g) for g in m.groups())  # type: ignore
            except ValueError:
                pass
    return out


def quartiles_for(age_variables: str, med_years: float | None,
                  quart: dict[str, tuple[float, float, float]]
                  ) -> tuple[float | None, float | None]:
    """First listed age variable's 1stQ/3rdQ, rescaled to years.

    The parquet reports some ages in months and some in years. Rather than guess the
    unit, scale by the ratio between the median we already converted (MEASURED) and the
    median in the parquet - they are the same quantity, so the ratio is the unit factor.
    """
    if not age_variables or med_years is None:
        return None, None
    for var in (v.strip() for v in str(age_variables).split(";")):
        if var in quart:
            q1, med_raw, q3 = quart[var]
            if med_raw == 0:
                return None, None
            factor = med_years / med_raw
            if factor <= 0:                 # prenatal / sign mismatch: not rescalable
                return None, None
            return round(q1 * factor, 3), round(q3 * factor, 3)
    return None, None


def qmd_waves(path: Path) -> list[tuple[str, str]]:
    """(period_block, wave) for every wave bulleted inside a period callout."""
    out, block = [], None
    for line in path.read_text().splitlines():
        m = re.match(r':::\{\.callout-(?:note|warning|caution)\s+title="([^"]+)"', line)
        if m:
            block = m.group(1)
            continue
        if line.strip() == ":::":
            block = None
            continue
        if block:
            b = re.match(r"\s*\*\s+`([^`]+)`", line)
            if b:
                out.append((block, b.group(1)))
    return out


def main() -> int:
    if not REPORT.exists():
        sys.exit(f"missing {REPORT}")
    fn = pd.read_excel(REPORT, sheet_name="File names")
    fn = fn.dropna(subset=["wave"]).copy()
    fn["base_wave"] = fn["wave"].astype(str).map(strip_section)

    protocol = qmd_waves(QMD)
    block_of = {w: b for b, w in protocol}
    in_protocol = set(block_of)

    # ---- map every file onto one or more source waves -------------------
    contrib: dict[str, list[str]] = {}          # wave -> [proposed file name]
    subjects: dict[str, set[str]] = {}          # wave -> {<subject> of its files}
    sections: dict[str, set[str]] = {}
    n_waves_per_file: dict[str, int] = {}
    dropped_ms = []
    for _, r in fn.iterrows():
        base, name = r["base_wave"], str(r["file_name_proposed"])
        subject = str(r["subject"])
        if base.startswith("ms.") or base.startswith("GGD.") or base in DROP_WAVES:
            dropped_ms.append((name, base))
            continue
        if base in DECOMPOSE:
            default, by_subject = DECOMPOSE[base]
            targets = by_subject.get(subject, default)
        else:
            targets = [base]
        n_waves_per_file[name] = len(targets)
        for t in targets:
            contrib.setdefault(t, []).append(name)
            subjects.setdefault(t, set()).add(subject)
            sec = re.search(r"-([A-Z][A-Za-z0-9,\-]*)$", str(r["wave"]))
            if sec and len(targets) == 1:
                sections.setdefault(t, set()).add(sec.group(1))

    quart = load_quartiles()

    # ---- one row per wave: protocol waves + any extra source wave -------
    rows = []
    for wave in sorted(set(contrib) | in_protocol):
        files = sorted(set(contrib.get(wave, [])))
        unique = [f for f in files if n_waves_per_file.get(f, 1) == 1]
        if wave in MEASURED:
            med, lo, hi, avars = MEASURED[wave]
            src = "measured"
        elif wave in DOCUMENTED_SPAN:
            med, lo, hi = DOCUMENTED_SPAN[wave]
            avars = ""
            src = "documented span (no age variable)"
        else:
            med = age_from_code(wave)
            lo = hi = med
            avars = ""
            src = "wave_code" if med is not None else "none"
        sub, dtype, rep = parse_wave(wave)
        if dtype == "Genotype":
            src = "none (platform wave - documented exception, carries no time element)"

        # --- IQR, and the pill geometry derived from it ------------------
        q1, q3 = quartiles_for(avars, med, quart)
        age_known = q1 is not None and q3 is not None
        if age_known:
            start, end = lo, hi                # the pill shows the FULL observed range
            if end - start < MIN_PILL_SPAN:    # widen so it stays readable + clickable
                half = MIN_PILL_SPAN / 2
                start, end = med - half, med + half
        elif lo is not None and hi is not None and hi > lo:
            # no age variable, but a span documented in the protocol (Intake): keep it
            start, end = lo, hi
            if end - start < MIN_PILL_SPAN:
                half = MIN_PILL_SPAN / 2
                start, end = (lo + hi) / 2 - half, (lo + hi) / 2 + half
        elif med is not None:                 # no distribution: a flat one-year pill
            half = NO_AGE_SPAN / 2
            start, end = med - half, med + half
        else:                                 # no age at all (genotyping platforms)
            start = end = None

        rows.append({
            "name": wave,
            "period_block": block_of.get(wave, ""),
            "data_group": data_group(dtype, rep),
            "information_about": information_about(subjects.get(wave, set()), rep),
            "sub_study": sub,
            "data_type": dtype,
            "reporter": rep,
            "in_protocol": wave in in_protocol,
            "file_count": len(files),
            "file_count_unique_to_wave": len(unique),
            "med_age": None if med is None else round(med, 3),
            "q1_age": None if q1 is None else round(q1, 3),
            "q3_age": None if q3 is None else round(q3, 3),
            "min_age": None if lo is None else round(lo, 3),
            "max_age": None if hi is None else round(hi, 3),
            "pill_start": None if start is None else round(start, 3),
            "pill_end": None if end is None else round(end, 3),
            "age_known": age_known,
            "age_source": src,
            "age_variables": avars,
            "sections": "; ".join(sorted(sections.get(wave, []))),
            "files": "; ".join(files),
        })
    tl = pd.DataFrame(rows).sort_values(["med_age", "name"], na_position="last")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tl.to_csv(OUT, index=False)

    print(f"wrote {OUT}: {len(tl)} waves")
    print(f"  in protocol: {int(tl.in_protocol.sum())}   "
          f"extra source waves: {int((~tl.in_protocol).sum())}")
    print(f"  measured ages: {(tl.age_source == 'measured').sum()}   "
          f"from wave code: {(tl.age_source == 'wave_code').sum()}   "
          f"none: {tl.med_age.isna().sum()}")
    print(f"  file slots: {tl.file_count.sum()}   "
          f"unique-to-wave: {tl.file_count_unique_to_wave.sum()}")
    print(f"  real IQR from the parquet (age_known): {int(tl.age_known.sum())}   "
          f"drawn as a flat {NO_AGE_SPAN:g}-year 'age not found' pill: "
          f"{int((~tl.age_known & tl.med_age.notna()).sum())}   "
          f"no age at all: {int(tl.med_age.isna().sum())}")
    print("\n=== data_group x information_about ===")
    print(pd.crosstab(tl.data_group, tl.information_about).to_string())
    print(f"  files left off the timeline (ms.*, GGD.*, {', '.join(sorted(DROP_WAVES))}):"
          f" {len(dropped_ms)}")
    for n, b in dropped_ms:
        print(f"      {b:<18} {n}")
    empty = tl[tl.file_count == 0]["name"].tolist()
    print(f"  protocol waves with no file yet ({len(empty)}): {', '.join(empty)}")
    extra = tl[~tl.in_protocol]["name"].tolist()
    print(f"  NOT in guru-build.qmd ({len(extra)}): {', '.join(extra)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
