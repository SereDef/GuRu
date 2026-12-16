"""Build Report_DatawikiFiles_corrected2.xlsx

Inputs
------
Report_DatawikiFiles_Wiki_271126.xlsx : authoritative *current* file list (DATAFILE)
Report_DatawikiFiles_corrected.xlsx   : previous manual review (subject/content/notes)
assets/datawiki_scrape_20261127.csv   : wiki scrape; only its record_type == "data" rows
                                        are used, to cross-check the file list
presentation/guru-build.qmd            : the file-name protocol encoded in WAVE_MAP / GR_WAVE

Output
------
Report_DatawikiFiles_corrected2.xlsx with sheets:
  File names        - one row per file, with file_name_proposed + status + notes
  Wave vocabulary   - the old-wave -> protocol-wave mapping actually used
  Dropped files     - rows of the previous review no longer in the wiki
  Scrape diff       - current list vs. the wiki scrape, classified
  (00_scrape_datawiki.py already dropped QC docs, syntax and nameless entries)
  Abbreviations     - from the wiki workbook
"""

import difflib
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

PREP = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
WIKI = PREP / "Report_DatawikiFiles_Wiki_271126.xlsx"
PREV = PREP / "Report_DatawikiFiles_corrected.xlsx"
SCRAPE = PREP.parent / "assets" / "datawiki_scrape_20261127.csv"
OUT = PREP / "Report_DatawikiFiles_corrected2.xlsx"

CLEAR, CHECK, UNCLEAR = "clear", "check", "unclear"
RANK = {CLEAR: 0, CHECK: 1, UNCLEAR: 2}

# --------------------------------------------------------------------------
# 1. Protocol vocabulary (guru-build.qmd)
# --------------------------------------------------------------------------

# <subject>: Child | Mother | Partner | Family | [Fetal]
SUBJECT_OK = {"Child", "Mother", "Partner", "Family", "Fetal"}
SUBJECT_FIX = {  # off-vocabulary subject -> protocol subject (always flagged)
    "Father": "Partner",
    "ChildFocus": "Child",
    "Parents": "Family",
    "Parent": "Mother",
    "Woman": "Mother",
}

# reporter / subject specifier inside <wave>: m p c t h
REPORTER = {
    "Child": "c",
    "Mother": "m",
    "Partner": "p",
    "Father": "p",
    "Fetal": "m",   # measured on the mother, cf. Fetal_KidneyUltrasound_vimIntake
    "Family": "m",
    "Parent": "m",
    "Parents": "m",
    "Woman": "m",
}

# <wave> for each GR questionnaire code.  Ages are *median child age*.
GR_WAVE = {
    # pregnancy
    "GR1001": ("qumIntake1", CLEAR, ""),
    "GR1026": ("qumIntake1", CLEAR, "24-week variant of the intake questionnaire, merged into qumIntake1"),
    "GR1031": ("qumIntake1", CLEAR, "postnatally recruited mothers/partners, merged into qumIntake1"),
    "GR1002": ("qumIntake2", CLEAR, ""),
    "GR1003": ("qum20wg", CLEAR, ""),
    "GR1004": ("qup20wg", CLEAR, ""),
    "GR1005": ("qum30wg", CLEAR, ""),
    # 0-4 years
    "GR1018": ("qum02mo1", CLEAR, ""),
    "GR1019": ("qum02mo2", CLEAR, ""),
    "GR1024": ("qum06mo1", CLEAR, ""),
    "GR1025": ("qum06mo2", CLEAR, ""),
    "GR1028": ("qum12mo1", CLEAR, ""),
    "GR1060": ("qum12mo2", CLEAR, "diet questionnaire at 1 year"),
    "GR1029": ("qum18mo", CLEAR, ""),
    "GR1032": ("qum24mo", CLEAR, ""),
    "GR1064": ("subFocus-qum24mo", CHECK, "qmd queries whether GR1064 (diet, 2y) is focus-cohort only"),
    "GR1062": ("qum30mo", CLEAR, ""),
    "GR1065": ("qum36mo", CLEAR, ""),
    "GR1066": ("qup36mo", CLEAR, ""),
    "GR1067": ("qum48mo", CLEAR, ""),
    # 5-8 years
    "GR1075": ("qum06yr1", CLEAR, ""),
    "GR1076": ("qum06yr2", CLEAR, ""),
    "GR1079": ("qut07yr", CLEAR, ""),
    "GR1080": ("qum08yr", CLEAR, ""),
    # 9-12 years
    "GR1081": ("qum10yr1", CLEAR, ""),
    "GR1082": ("qum10yr2", CLEAR, ""),
    "GR1083": ("qup10yr", CLEAR, ""),
    "GR1084": ("quc10yr", CLEAR, ""),
    # 13-16 years
    "GR1093": ("qum14yr1", CLEAR, ""),
    "GR1094": ("qum14yr2", CLEAR, ""),
    "GR1095": ("quc14yr1", CLEAR, ""),
    "GR1096": ("quc14yr2", CLEAR, ""),
    "GR1097": ("quc14yr3", UNCLEAR, "GR1097 is not described in the protocol; wave assigned by numbering only"),
    # 17-22 years -- the protocol section is still [TODO]
    "GR1201": ("qum18yr1", CHECK, "17-22y block is [TODO] in the protocol; GR1201 = Quest17y, mother/family reporter -> qum18yr1 by analogy with GR1081"),
    "GR1202": ("qup18yr", CHECK, "17-22y block is [TODO]; GR1202 = Quest17y, partner/father reporter -> qup18yr by analogy with GR1083"),
    "GR1203": ("quc18yr1", CHECK, "17-22y block is [TODO]; GR1203 = Quest17y, child reporter -> quc18yr1 by analogy with GR1084/GR1095"),
    "GR1204": ("quc18yr2", CHECK, "17-22y block is [TODO]; GR1204 = Quest17y, second child questionnaire -> quc18yr2"),
    "GR1222": ("quc18yr3", UNCLEAR, "GR1222 = 'ExtraQuest17y' (extra/additional-info questionnaire); protocol has no tag for these yet -> placeholder quc18yr3"),
}

# <wave> for every non-GR source value seen in either workbook.
# {r} = reporter letter taken from <subject>.
WAVE_MAP = {
    # ---- single waves, unambiguous -------------------------------------
    "06Y": ("zch06yr", CLEAR, "child zip code at the 6-year wave"),
    "08Y": ("qum08yr", CLEAR, "8-year diet questionnaire = GR1080"),
    "01Y": ("qum12mo2", CLEAR, "1-year FFQ comes from GR1060 = qum12mo2"),
    "Blood05Y": ("bl{r}06yr", CLEAR, "nominal 5y visit, median child age ~6y"),
    "Blood06Y": ("bl{r}06yr", CLEAR, ""),
    "Blood09Y": ("bl{r}10yr", CLEAR, "nominal 9y visit, median child age ~10y"),
    "Blood10Y": ("bl{r}10yr", CLEAR, ""),
    "DNABlood05Y": ("bl{r}06yr", CLEAR, "DNAm assay belongs in <content>, wave is the 6-year blood draw"),
    "DNABlood09Y": ("bl{r}10yr", CLEAR, "DNAm assay belongs in <content>, wave is the 10-year blood draw"),
    "Cordblood": ("blcBirth", CLEAR, ""),
    "DNACordblood": ("blcBirth", CLEAR, "DNAm assay belongs in <content>"),
    "miRNACordblood": ("blcBirth", CLEAR, "miRNA assay belongs in <content>"),
    "Hair05Y": ("ha{r}06yr", CLEAR, "nominal 5y visit, median child age ~6y"),
    "Hair06Y": ("ha{r}06yr", CLEAR, ""),
    "Urine05Y": ("ur{r}06yr", CLEAR, "nominal 5y visit, median child age ~6y"),
    "Urine06Y": ("ur{r}06yr", CLEAR, ""),
    "Visit05Y": ("vi{r}06yr", CLEAR, "nominal 5y visit, median child age ~6y"),
    "Visit06Y": ("vi{r}06yr", CLEAR, ""),
    "Visit09Y": ("vi{r}10yr", CLEAR, "nominal 9y visit, median child age ~10y"),
    "Visit10Y": ("vi{r}10yr", CLEAR, ""),
    "Visit13Y": ("vi{r}14yr", CLEAR, "nominal 13y visit, median child age ~14y"),
    "Visit14Y": ("vi{r}14yr", CLEAR, ""),
    "FocusVisit06M": ("subFocus-vi{r}06mo", CLEAR, ""),
    "FocusVisit14M": ("subFocus-vi{r}14mo", CLEAR, ""),
    "FocusVisit02Y": ("subFocus-vi{r}24mo", CLEAR, ""),
    "FocusVisit24M": ("subFocus-vi{r}24mo", CLEAR, ""),
    "FocusVisit03Y": ("subFocus-vi{r}36mo", CLEAR, ""),
    "FocusVisit36M": ("subFocus-vi{r}36mo", CLEAR, ""),
    "HomeVisit0Y": ("vih03mo", CLEAR, "3-month home visit ('Thuisobservatie Sociale Determinanten' / Prechtl at 11 weeks)"),
    "HomeVisit11W": ("vih03mo", CLEAR, "11 weeks -> rounded median 3 months"),
    "HomeVisit06M": ("subFocus-vih06mo", CLEAR, "6-month focus home visit"),
    "App13Y": ("subApp-rec13yr", CLEAR, "'tracking teens' app recording, protocol example"),

    # ---- single waves needing confirmation -----------------------------
    "02M": ("qum02mo1", CHECK, "2-month questionnaire about the child = GR1018; confirm it is not GR1019 (about the mother)"),
    "02Y": ("subFocus-qum24mo", CHECK, "previous review suggests GR1064 as source for the 2-year FFQ; confirm focus-cohort scope"),
    "11Y": ("exc11yr", CHECK, "CITO school records; the protocol marks the CITO wave as open (exc11yr-CITO?)"),
    "17Y": ("vi{r}18yr", CHECK, "17-22y block is [TODO]; nominal 17y -> median 18y"),
    "Visit17Y": ("vi{r}18yr", CHECK, "17-22y block is [TODO]; nominal 17y visit -> median 18y"),
    "Visit18Y": ("vi{r}18yr", CHECK, "17-22y block is [TODO] in the protocol"),
    "Visit24M": ("vi{r}24mo", CHECK, "protocol lists the 2-year centre visit as focus-cohort only (subFocus-vic24mo) - confirm scope"),
    "App17Y": ("subApp-rec17yr", CHECK, "protocol example uses subApp-rec17yr, but the median-age rule would give 18yr"),
    "HomeVisit04Y": ("subFocus-vih48mo", CHECK, "protocol: 4-year focus home visit; confirm focus-cohort scope"),
    "FocusVisit48M": ("subFocus-vih48mo", CHECK, "protocol states the 4-year focus visit was a *home* visit, not a centre visit"),
    "HomeVisit05Y": ("vih06yr", CHECK, "protocol queries whether the 6-year assessment had a home-visit component"),
    "HomeVisit06Y": ("vih06yr", CHECK, "protocol queries whether the 6-year assessment had a home-visit component"),
    "HomeVisitPreg30W": ("subFocus-vih32wg", CHECK, "'Focus 30 weken' home visit; protocol lists subFocus-vim32wg / subFocus-inm32wg at 32wg - confirm data type and age"),
    "Interview06Y": ("in{r}06yr", CHECK, "interview data type 'in' at the 6-year wave; not listed in the protocol"),
    "Interview6Y": ("in{r}06yr", CHECK, "interview data type 'in' at the 6-year wave; not listed in the protocol"),
    "EarlyPregnancy": ("vimIntake", CHECK, "early-pregnancy fetal ultrasound -> intake visit; confirm"),
    "UltrasoundEarlyPregnancy": ("vimIntake", CHECK, "ultrasound is an 'unintended subset' -> move 'US' into <content>"),
    "LatePregnancy": ("vim30wg", CHECK, "late pregnancy -> 30wg visit; confirm"),
    "UltrasoundLatePregnancy": ("vim30wg", CHECK, "ultrasound is an 'unintended subset' -> move 'US' into <content>"),
    "Delivery": ("excBirth", CHECK, "delivery record ('partusverslagen') -> excBirth"),
    "NeonatalScreening": ("excBirth", CHECK, "protocol queries whether neonatal screening is its own wave or part of excBirth"),
    "Birth": ("excBirth", CHECK, "birth record; see content-specific override for zip code / cord blood"),
    "Saliva14M": ("subFocus-sa{r}14mo", CHECK, "protocol lists subFocus-sac14mo and sah14mo (salivette) - confirm which"),
    "SleepStudy10Y": ("subSleep-rec11yr", CHECK, "sleep sub-study; protocol notes a bimodal age (subSleep-rec11yr vs subSleep-rec10-14yr)"),
    "9-13Y": ("subSleep-rec11yr", CHECK, "sleep sub-study, nominal 9-13y; protocol notes a bimodal age - check the actual median"),
    "Quest03Y": ("qum36mo", CHECK, "3-year questionnaire = GR1065; confirm reporter"),
    "Quest36M": ("qu.36mo", CHECK, "aggregated over reporters (GR1065 mother + GR1066 partner) -> collection"),
    "Quest06Y": ("qu.06yr", CHECK, "aggregated over the two 6-year questionnaires (GR1075 + GR1076)"),
    "Quest09Y": ("qu.10yr", CHECK, "nominal 9y = median 10y; aggregated over GR1081/GR1082/GR1083/GR1084"),
    "Quest10Y": ("qu.10yr", CHECK, "aggregated over the 10-year questionnaires"),
    "QuestPregnancy": ("qu.Preg", CHECK, "aggregated over the pregnancy questionnaires"),
    "BloodPregnancy": ("bl.Preg", CHECK, "aggregated over blmIntake / blm20wg - specify the draw if it is a single one"),
    "UrinePregnancy": ("ur.Preg", CHECK, "aggregated over urmIntake / urm20wg / urm30wg"),
    "UltrasoundPregnancy": ("vi.Preg", CHECK, "aggregated fetal ultrasound over pregnancy visits; 'US' belongs in <content>"),
    "Pregnancy": ("ms.Preg", CHECK, "multi-source pregnancy collection; see content-specific overrides"),

    # ---- collections over time -----------------------------------------
    "0-1Y": ("ms.Birth-01yr", CHECK, "derived growth measure spanning birth to 1 year"),
    "0-2Y": ("ms.Birth-02yr", CHECK, "collection spanning birth to 2 years - confirm data type(s)"),
    "0-3Y": ("qu.01-36mo", CHECK, "questionnaire collection spanning 0-3 years"),
    "0-4Y": ("ms.Birth-04yr", CHECK, "collection spanning birth to 4 years - confirm data type(s)"),
    "Birth-04Y": ("ms.Birth-04yr", CHECK, "collection spanning birth to 4 years"),
    "0-9Y": ("ms.Birth-10yr", CHECK, "nominal 0-9y = birth to median 10y"),
    "0-10Y": ("ms.Birth-10yr", CHECK, "derived score spanning birth to 10 years"),
    "Birth-10Y": ("ms.Birth-10yr", CHECK, "collection spanning birth to 10 years"),
    "0-13Y": ("ms.Birth-14yr", CHECK, "nominal 0-13y = birth to median 14y"),
    "Birth-14Y": ("ms.Birth-14yr", CHECK, "collection spanning birth to 14 years"),
    "0-17Years": ("ms.Birth-18yr", CHECK, "nominal 0-17y = birth to median 18y"),
    "Birth-18Y": ("ms.Birth-18yr", CHECK, "collection spanning birth to 18 years"),
    "Postnatal": ("ms.Birth-10yr", CHECK, "'Postnatal' gives no time range; previous review proposed Birth-10Y"),
    "0-14M": ("subFocus-vi.01-14mo", CHECK, "Prechtl sum scores across the focus visits up to 14 months"),
    "01-04Y": ("qu.01-04yr", CHECK, "questionnaire collection, 1-4 years"),
    "02-04Y": ("qu.02-04yr", CHECK, "only the 2y and 4y waves are used (Rijlaarsdam et al. 2016)"),
    "02-06M": ("qu.02-06mo", CHECK, "only the 2m and 6m questionnaires are used"),
    "06M-04Y": ("qu.06mo-04yr", CHECK, "questionnaire collection, 6 months - 4 years"),
    "Quest02M-03Y": ("qu.02mo-36mo", CHECK, "questionnaire collection, 2 months - 3 years"),
    "1-2Y": ("vi.14-24mo", CHECK, "abdominal ultrasound at the 14m and 24m visits - confirm focus-cohort scope"),
    "Visit14M-02Y": ("vi.14-24mo", CHECK, "visit collection, 14 months - 2 years"),
    "Visit06W-02Y": ("subFocus-vi.01-24mo", CHECK, "focus visit collection, 6 weeks - 2 years"),
    "HomeVisit6W-14M": ("subFocus-vi.01-14mo", CHECK, "focus visit collection, 6 weeks - 14 months"),
    "PregnancyVisit30W-FocusVisit06W": ("subFocus-vi.30wg-01mo", CHECK, "spans the 30wg pregnancy visit and the 6-week focus visit"),
    "Pregnancy-0-2Y": ("ms.Preg-24mo", CHECK, "collection from pregnancy to 2 years"),
    "Pregnancy-24M": ("ms.Preg-24mo", CHECK, "collection from pregnancy to 2 years"),
    "LatePregnancy-02Y": ("ms.30wg-24mo", CHECK, "collection from late pregnancy to 2 years"),
    "10-14Y": ("vi.10-14yr", CHECK, "visit collection, 10-14 years"),
    "Blood09-13Y": ("bl.10-14yr", CHECK, "nominal 9-13y = median 10-14y"),
    "Urine09-13Y": ("ur.10-14yr", CHECK, "nominal 9-13y = median 10-14y"),
    "Urine10-14Y": ("ur.10-14yr", CHECK, "aggregated over the 10-year and 14-year urine collections - confirm which contribute"),
    "09-17Y": ("vi.10-18yr", CHECK, "nominal 9-17y = median 10-18y; confirm which visits contribute"),
    "9-17y": ("vi.10-18yr", CHECK, "nominal 9-17y = median 10-18y; note the inconsistent lower-case / unpadded spelling"),
    "13-17Y": ("qu.14-18yr", CHECK, "nominal 13-17y = median 14-18y"),
    "13-18Y": ("qu.14-18yr", CHECK, "collection, 14-18 years"),
    "Multi-0-3Y": ("subFocus-ns.01-36mo", CHECK, "nasopharyngeal swabs across the focus visits, 0-3 years"),
    "Swab0-3Y": ("subFocus-ns.01-36mo", CHECK, "nasopharyngeal swabs across the focus visits, 0-3 years"),
    "Swab06W-03Y": ("subFocus-ns.01-36mo", CHECK, "nasopharyngeal swabs across the focus visits, 6 weeks - 3 years"),

    # ---- external / school records -------------------------------------
    "2008-2012Y": ("qut07yr", CHECK, "teacher report collected 2008-2012; the protocol maps the teacher questionnaire (GR1079) to qut07yr"),
    "2011-2012Y": ("ext07yr", UNCLEAR, "peer nominations collected in school classes; data type and age both unconfirmed (previous review proposed 06Y)"),

    # ---- not expressible under the current protocol --------------------
    "Tagman": ("", UNCLEAR, "TaqMan candidate-gene genotyping: a platform, not a wave. The protocol has no platform slot - the assay belongs in <content> and <wave> should be the biosample it was run on"),
    "GSA": ("", UNCLEAR, "Global Screening Array genotyping: a platform, not a wave - see Tagman"),
    "GWAv3": ("", UNCLEAR, "GWA release v3: a platform/release, not a wave - see Tagman"),
    "GWAv4": ("", UNCLEAR, "GWA release v4: a platform/release, not a wave - see Tagman"),
    "QuestPh01": ("", UNCLEAR, "Generation R NEXT questionnaire, phase 1 - the NEXT cohort is not covered by this protocol (no wave vocabulary, and 'Woman' is not a protocol <subject>)"),
    "QuestPh1": ("", UNCLEAR, "Generation R NEXT questionnaire, phase 1 - not covered by this protocol; also note Ph1 vs Ph01 are used inconsistently"),
    "QuestPh2": ("", UNCLEAR, "Generation R NEXT questionnaire, phase 2 - not covered by this protocol"),
    "VisitPh01": ("", UNCLEAR, "Generation R NEXT visit, phase 1 - not covered by this protocol"),
    "Quest": ("", UNCLEAR, "'Quest' carries no time or reporter information - the wave cannot be derived"),
    "D1-8": ("", UNCLEAR, "a questionnaire *section* has been put in the <wave> slot; the file name has 5 parts"),
    "D17": ("", UNCLEAR, "a questionnaire *section* has been put in the <wave> slot and <content> is missing"),
    "GASSeroPrevalence": ("", UNCLEAR, "the file name has only 3 parts - <wave> is missing entirely"),
    "counts": ("", UNCLEAR, "overflow from a malformed 7-part miRNA file name - processing steps belong in <content>"),
    "logCPM": ("", UNCLEAR, "overflow from a malformed miRNA file name - processing steps belong in <content>"),
    "covariates": ("", UNCLEAR, "overflow from a malformed miRNA file name"),
}

# content-dependent overrides: (wave value, regex on content) -> (wave, status, comment)
CONTENT_OVERRIDE = [
    ("Birth", r"ZipCode", ("zchBirth", CLEAR, "home zip code at birth")),
    ("Birth", r"miRNA|DNAm|450k|MethylEPIC|Houseman|Bakulski|Gervin|Salas|^Counts|^Covariates|^Descriptives",
     ("blcBirth", CLEAR, "cord-blood omics; the assay and processing step belong in <content>")),
    ("Birth", r"Partus|Anthropometry|RandomSample|Hearing", ("excBirth", CLEAR, "birth record ('partusverslagen' / neonatal screening)")),
    ("17Y", r"^App", ("subApp-rec18yr", CHECK, "app recording at the nominal 17y wave; 17-22y block is [TODO]")),
    ("17Y", r"NeighbourhoodSES", ("zch18yr", CHECK, "neighbourhood SES is derived from the home zip code -> zc data type")),
    ("9-13Y", r"Actigraphy|Movement|WatchRemoved|TimeAwake", ("subSleep-rec11yr", CHECK, "accelerometer recording in the sleep sub-study; protocol notes a bimodal age")),
    ("9-13Y", r"Diary|SDSC|Routines", ("subSleep-qu{r}11yr", CHECK, "self/parent-reported sleep diary in the sleep sub-study")),
    ("SleepStudy10Y", r"Diary|SDSC|Routines", ("subSleep-qu{r}11yr", CHECK, "self/parent-reported sleep diary in the sleep sub-study")),
    ("Pregnancy", r"FFQ|Smoking|Alcohol|Caffeine|FolicAcid|Medication|Benzo|MenstrualCycle|EarlyLifeStress", ("qu.Preg", CHECK, "self-reported over the pregnancy questionnaires")),
    ("Pregnancy", r"BloodPressure|Complications|Growth|Circulation|Placenta|CRL|Brain", ("vi.Preg", CHECK, "measured at the pregnancy centre visits")),
    ("Pregnancy", r"GeneralData|BiologicalSamples|BirthCountry|ThyroidFunction", ("ms.Preg", CHECK, "multi-source pregnancy collection")),
]

# content strings that are really questionnaire section codes, not content
SECTION_ONLY = re.compile(r"^[A-Z]\d*(?:[-,]\d+)*$")


def norm_section(sec):
    """GR1003.A01-07 -> 'A'  (protocol: qumIntake-G keeps only the section letter)."""
    if not sec:
        return "", ""
    m = re.match(r"^([A-Z]+)", sec)
    return (m.group(1) if m else ""), sec


def resolve_wave(src, subject, content):
    """Return (wave, status, comment, section_detail)."""
    src = "" if pd.isna(src) else str(src).strip()
    rep = REPORTER.get(subject, "m")

    m = re.match(r"^(GR\d{4})(?:\.(.+))?$", src)
    if m:
        code, sec = m.group(1), m.group(2) or ""
        base, status, note = GR_WAVE.get(code, ("", UNCLEAR, f"{code} is not in the protocol's questionnaire list"))
        letter, detail = norm_section(sec)
        if not base:
            return "", UNCLEAR, note, detail
        wave = f"{base}-{letter}" if letter else base
        if sec and not letter:
            status = max(status, CHECK, key=lambda s: RANK[s])
            note = (note + "; " if note else "") + f"section spec {sec!r} does not start with a section letter"
        return wave, status, note, detail

    for key, pat, (wave, status, note) in CONTENT_OVERRIDE:
        if src == key and re.search(pat, str(content)):
            return wave.format(r=rep), status, note, ""

    if src in WAVE_MAP:
        wave, status, note = WAVE_MAP[src]
        return wave.format(r=rep), status, note, ""

    return "", UNCLEAR, f"source value {src!r} has no mapping to the protocol <wave> vocabulary", ""


# --------------------------------------------------------------------------
# 2. Load inputs
# --------------------------------------------------------------------------

wiki = pd.read_excel(WIKI, sheet_name=None, engine="openpyxl")
DATA_SHEETS = ["Child&Family", "Coredata", "Parents", "Omics"]
raw = pd.concat([wiki[s].assign(wiki_sheet=s) for s in DATA_SHEETS], ignore_index=True)
raw["DATAFILE"] = raw["DATAFILE"].astype(str).str.strip()
raw = raw[raw["DATAFILE"].notna() & (raw["DATAFILE"] != "nan")]


def join_historic(s):
    vals = []
    for v in s:
        v = str(v).strip()
        if v and v not in {"nan", "-", "None"} and v not in vals:
            vals.append(v)
    return ", ".join(vals)


agg = (
    raw.groupby("DATAFILE", as_index=False)
    .agg(
        old_file_name_wiki=("HISTORIC_DATAFILE", join_historic),
        wiki_source=("SOURCE", lambda s: join_historic(s) if "SOURCE" in raw else ""),
        wiki_tag=("TAG", join_historic),
        wiki_sheet=("wiki_sheet", lambda s: ", ".join(sorted(set(s)))),
        n_variables=("VARIABLE_NAME", "count"),
    )
)

prev = pd.read_excel(PREV, sheet_name="File names", engine="openpyxl")
prev = prev.rename(columns={"file_name": "prev_file_name", "file_name_proposal": "prev_proposal"})
# collapse the 4 malformed miRNA rows' overflow columns away
prev = prev[["old_file_name", "prev_file_name", "prev_proposal", "notes",
             "time_points", "subject", "content", "source", "date"]]

# --------------------------------------------------------------------------
# 3. Match current files to the previous review
# --------------------------------------------------------------------------

def key_full(s):
    return re.sub(r"_\d{8}$", "", str(s).strip())


def key_loose(s):
    return re.sub(r"[^a-z0-9]", "", key_full(s).lower())


def key_content(s):
    """subject + content only, loosely normalised (catches wave-slot rewrites)."""
    p = key_full(s).split("_")
    return re.sub(r"[^a-z0-9]", "", "_".join(p[:2]).lower()) if len(p) >= 2 else ""


prev["k_full"] = prev["prev_file_name"].map(key_full)
prev["k_loose"] = prev["prev_file_name"].map(key_loose)
prev["k_content"] = prev["prev_file_name"].map(key_content)

# Dedup order matters: Report_DatawikiFiles_corrected.xlsx contains a handful of
# self-inconsistent rows (its own notes call them "Error recoding this file name"),
# where `content` does not match the content slot of `prev_file_name`.  Prefer the
# self-consistent row first, then the richest one.
_prev_content = prev["prev_file_name"].map(
    lambda s: "_".join(key_full(s).split("_")[1:-1])
)
prev["_consistent"] = (_prev_content == prev["content"].astype(str)).astype(int)
prev["_rich"] = prev[["notes", "subject", "content", "source"]].notna().sum(axis=1)
prev = prev.sort_values(["_consistent", "_rich"], ascending=False)

maps = {k: prev.drop_duplicates(subset=[k]).set_index(k) for k in ["k_full", "k_loose", "k_content"]}

cur = agg.rename(columns={"DATAFILE": "current_file_name"}).copy()
cur["k_full"] = cur["current_file_name"].map(key_full)
cur["k_loose"] = cur["current_file_name"].map(key_loose)
cur["k_content"] = cur["current_file_name"].map(key_content)

PREV_COLS = ["old_file_name", "prev_file_name", "prev_proposal", "notes", "time_points",
             "subject", "content", "source"]
for c in PREV_COLS:
    cur[c] = pd.NA
cur["review_match"] = "new file (not in previous review)"

for key, label in [("k_full", "exact"), ("k_loose", "normalised name"), ("k_content", "subject+content")]:
    todo = cur["prev_file_name"].isna() & cur[key].isin(maps[key].index) & (cur[key] != "")
    if todo.any():
        src = maps[key].loc[cur.loc[todo, key]]
        for c in PREV_COLS:
            cur.loc[todo, c] = src[c].to_numpy()
        cur.loc[todo, "review_match"] = label

# --------------------------------------------------------------------------
# 4. Decide subject / content / wave / date
# --------------------------------------------------------------------------


def merge_notes(human, reasons):
    """One `notes` column: the previous review's free-text, then our reasons.

    The reasons are what makes `status` readable - why a row is check or
    unclear - so they ship alongside the human notes rather than separately.
    """
    out = []
    if pd.notna(human) and str(human).strip():
        out.append(str(human).strip().rstrip(";"))
    out += [reason for reason in reasons if reason not in out]
    return "; ".join(out)


parts = cur["current_file_name"].str.split("_")
cur["n_parts"] = parts.map(len)
cur["cur_subject"] = parts.str[0]
cur["date"] = parts.str[-1].str.extract(r"(\d{8})")[0]
cur["cur_source"] = [p[-2] if len(p) >= 4 else "" for p in parts]
cur["cur_content"] = ["_".join(p[1:-2]) if len(p) >= 4 else ("_".join(p[1:-1]) if len(p) == 3 else "") for p in parts]

rows = []
for _, r in cur.iterrows():
    reasons = []
    statuses = []

    # ---- subject ----
    subject = r["subject"] if pd.notna(r["subject"]) else r["cur_subject"]
    subject = str(subject).strip()
    if subject not in SUBJECT_OK:
        fixed = SUBJECT_FIX.get(subject)
        if fixed:
            reasons.append(f"<subject> '{subject}' is not in the protocol vocabulary -> '{fixed}'; confirm")
            subject = fixed
            statuses.append(CHECK)
        else:
            reasons.append(f"<subject> '{subject}' is not in the protocol vocabulary and no mapping is obvious")
            statuses.append(UNCLEAR)
    elif pd.notna(r["subject"]) and str(r["subject"]).strip() != str(r["cur_subject"]).strip():
        reasons.append(f"<subject> corrected in the previous review: {r['cur_subject']} -> {subject}")
        statuses.append(CHECK)

    # ---- content ----
    content = r["content"] if pd.notna(r["content"]) else r["cur_content"]
    content = str(content).strip()
    if not content:
        reasons.append("<content> is missing from the current file name")
        statuses.append(UNCLEAR)
    elif SECTION_ONLY.match(content):
        reasons.append(f"<content> is still a questionnaire section code ('{content}'); the protocol requires an informative, controlled-vocabulary content label")
        statuses.append(UNCLEAR)

    # ---- wave ----
    # The previous review's corrected source wins, unless it cannot be resolved
    # while the source slot of the current file name can.
    prev_src = str(r["source"]).strip() if pd.notna(r["source"]) else ""
    cur_src = str(r["cur_source"]).strip()
    src = prev_src or cur_src
    wave, wstatus, wnote, section = resolve_wave(src, subject, content)
    if wstatus == UNCLEAR and prev_src and cur_src and cur_src != prev_src:
        alt = resolve_wave(cur_src, subject, content)
        if alt[1] != UNCLEAR:
            wave, wstatus, wnote, section = alt
            src = cur_src
            reasons.append(f"the previous review's source '{prev_src}' has no protocol mapping; fell back to the current file's '{cur_src}'")
    statuses.append(wstatus)
    if wnote:
        reasons.append(wnote)
    elif wstatus != CLEAR:
        # Safety net: a wave that is not `clear` must say why, or the status
        # would be unexplained in `notes`.
        reasons.append(f"<wave> '{wave}' is marked {wstatus} in the wave vocabulary - confirm it")
    if subject == "Family" and wave and not wave.startswith(("ms.", "qu.", "vi.")):
        reasons.append("<subject> Family has no reporter letter in the protocol's m/p/c/t/h list; 'm' used as a placeholder")
        statuses.append(CHECK)
    if section and re.search(r"\d", section):
        reasons.append(f"item range '{section}' dropped from the section tag; uniqueness now rests on <content>")

    # ---- structural ----
    if r["n_parts"] != 4:
        reasons.append(f"current file name splits into {r['n_parts']} parts, not 4")
        statuses.append(UNCLEAR)
    if r["current_file_name"] != r["current_file_name"].strip():
        reasons.append("current file name has leading/trailing whitespace")
        statuses.append(CHECK)
    if pd.isna(r["date"]):
        reasons.append("no YYYYMMDD date found in the current file name")
        statuses.append(UNCLEAR)

    # ---- carry-over flags from the previous review ----
    nt = str(r["notes"]) if pd.notna(r["notes"]) else ""
    if re.search(r"remove|duplicate", nt, re.I):
        reasons.append("previous review flagged this file as a duplicate / for removal")
        statuses.append(CHECK)
    elif re.search(r"check|discuss|\?", nt):
        statuses.append(CHECK)

    status = max(statuses, key=lambda s: RANK[s]) if statuses else CLEAR
    date = r["date"] if pd.notna(r["date"]) else ""
    # Placeholders keep a partial proposal usable: anything containing "<" is
    # incomplete by construction and will always carry status unclear.
    proposal = "_".join([
        subject or "<subject>",
        content or "<content>",
        wave or "<wave>",
        date or "<date>",
    ])

    rows.append(dict(
        file_name_old=join_historic([x for x in [r["old_file_name_wiki"], r["old_file_name"]] if pd.notna(x) and str(x) != "nan"]),
        file_name_current_report=r["current_file_name"],
        file_name_proposed=proposal,
        status=status,
        notes=merge_notes(r["notes"], reasons),
        subject=subject,
        content=content,
        wave=wave,
        date=date,
        qu_section=section,
        prev_proposal=r["prev_proposal"],
        review_match=r["review_match"],
        wiki_source=r["wiki_source"],
        wiki_tag=r["wiki_tag"],
        wiki_sheet=r["wiki_sheet"],
        n_variables=r["n_variables"],
        time_points=r["time_points"],
    ))

out = pd.DataFrame(rows)

# --------------------------------------------------------------------------
# 5. Side sheets
# --------------------------------------------------------------------------

vocab = []
for code, (wave, status, note) in sorted(GR_WAVE.items()):
    vocab.append(dict(old_source=code, kind="GR questionnaire", proposed_wave=wave, status=status, rationale=note))
for src, (wave, status, note) in sorted(WAVE_MAP.items()):
    vocab.append(dict(old_source=src, kind="other", proposed_wave=wave or "(none)", status=status, rationale=note))
for key, pat, (wave, status, note) in CONTENT_OVERRIDE:
    vocab.append(dict(old_source=f"{key}  [content ~ {pat}]", kind="content override",
                      proposed_wave=wave, status=status, rationale=note))
vocab = pd.DataFrame(vocab)
used = set(cur["cur_source"]) | set(cur["source"].dropna().astype(str))
used |= {re.match(r"^(GR\d{4})", s).group(1) for s in used if re.match(r"^GR\d{4}", s)}
vocab["used"] = vocab["old_source"].str.split("  ").str[0].isin(used)

dropped = prev.loc[~prev["k_loose"].isin(set(cur["k_loose"])) & ~prev["k_content"].isin(set(cur["k_content"])),
                   ["old_file_name", "prev_file_name", "prev_proposal", "notes", "subject", "content", "source"]]
dropped = dropped.drop_duplicates().rename(columns={"prev_file_name": "file_name_in_previous_review"})
dropped["comment"] = "present in Report_DatawikiFiles_corrected.xlsx but not in Report_DatawikiFiles_Wiki_271126.xlsx"

abbr = wiki["Abbreviations"].rename(columns={"Abbrevation": "Abbreviation"})
# --------------------------------------------------------------------------
# 5b. Join the wiki scrape to the report list
# --------------------------------------------------------------------------
# Two independent lists of "what is on the data wiki":
#   file_name_current_report - DATAFILE in Report_DatawikiFiles_Wiki_271126.xlsx
#   file_name_current_wiki   - the scraped shop pages (record_type == "data")
# wiki_mismatch says how they disagree.  Neither list is automatically right.

DOMAIN_GAP = {"MRI", "Microbiome"}
KNOWN_EXT = r"\.(sav|por|sas7bdat|dta|csv|tsv|txt|dat|xlsx|xls|rdata|rds|robject|parquet|zip|pdf|docx?|sps)$"


def tidy(name):
    """Strip the dirt a scraped link picks up, keeping the file-name stem."""
    n = re.sub(KNOWN_EXT, "", str(name).strip(), flags=re.I)   # file extension
    n = re.sub(r"\s*\([^)]*\)\s*$", "", n)                     # "(Nightingale)"
    m = re.search(r"\d{8}", n)
    if m:                                                      # drop trailing text
        n = n[: m.end()]
    return n.strip().strip("_")


def file_date(name):
    m = re.search(r"(?<!\d)(\d{8})(?!\d)", tidy(name))
    return m.group(1) if m else ""


def loose(name):
    """Comparison key: tidied, date dropped, punctuation and case ignored."""
    return re.sub(r"[^a-z0-9]", "", re.sub(r"_?\d{8}$", "", tidy(name)).lower())


def unpadded(name):
    """As `loose`, but 05Y and 5Y collapse - so zero-padding is not a difference."""
    return re.sub(r"0+(\d)", r"\1", loose(name))


def letters_only_difference(a, b):
    """True when a and b differ only in letters, not in digits.

    'Benzodiazpine' vs 'Benzodiazepine' is a typo for the same file;
    'Release2' vs 'Release3' is a different file. Both score ~0.98 on
    difflib, so similarity alone cannot tell them apart.
    """
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if tag != "equal" and (
            any(ch.isdigit() for ch in a[i1:i2]) or any(ch.isdigit() for ch in b[j1:j2])
        ):
            return False
    return True


TYPO_MIN = 0.93   # below this the two names differ by more than a typo

scrape = pd.read_csv(SCRAPE)
# The scrape carries every wiki shop entry; only the datasets are comparable
# with the report.  record_type is set by 00_scrape_datawiki.py.
scrape = scrape[scrape["record_type"] == "data"].copy()
scrape["file_name"] = scrape["file_name"].astype(str).str.strip()
scrape = scrape[scrape["file_name"] != "nan"]
scrape_meta = scrape.drop_duplicates("file_name").set_index("file_name")

wiki_names = sorted(scrape["file_name"].unique())
report_names = list(out["file_name_current_report"])


def index_by(names, key):
    d = {}
    for n in names:
        d.setdefault(key(n), []).append(n)
    return d


def stem_exact(name):
    """Tidied name minus the trailing date, case and punctuation preserved."""
    return re.sub(r"_?\d{8}$", "", tidy(name))


def classify_pair(report_name, wiki_name):
    """'' (agree) / 'date' / 'typo' for a matched pair.

    Only an otherwise-identical name counts as 'date'; a pair that also differs
    in spelling, padding or trailing cruft is a 'typo', even when the date moved
    too.
    """
    if report_name == wiki_name:
        return ""
    if (stem_exact(report_name) == stem_exact(wiki_name)
            and file_date(report_name) != file_date(wiki_name)):
        return "date"
    return "typo"


# Greedy 1:1 assignment, strongest evidence first, so one wiki file is never
# claimed by two report rows (the report does hold near-duplicates that differ
# only by date stamp - those must surface as only_in_excel, not share a match).
unclaimed = set(wiki_names)
assigned = {}

for stage in ("exact", "stem", "fuzzy"):
    pool_loose = index_by(sorted(unclaimed), loose)
    pool_unpad = index_by(sorted(unclaimed), unpadded)
    for report_name in report_names:
        if report_name in assigned:
            continue
        hit = ""
        if stage == "exact":
            hit = report_name if report_name in unclaimed else ""
        elif stage == "stem":
            hit = next(iter(pool_loose.get(loose(report_name), [])), "")
        else:
            near = difflib.get_close_matches(unpadded(report_name), list(pool_unpad),
                                             n=1, cutoff=TYPO_MIN)
            if near and letters_only_difference(unpadded(report_name), near[0]):
                hit = pool_unpad[near[0]][0]
        if hit and hit in unclaimed:
            assigned[report_name] = hit
            unclaimed.discard(hit)
            pool_loose = index_by(sorted(unclaimed), loose)
            pool_unpad = index_by(sorted(unclaimed), unpadded)

out["file_name_current_wiki"] = [assigned.get(n, "") for n in out["file_name_current_report"]]
out["wiki_mismatch"] = [
    classify_pair(n, assigned[n]) if n in assigned else "only_in_excel"
    for n in out["file_name_current_report"]
]

wiki_only = sorted(unclaimed)

# No note is added for a mismatch: wiki_mismatch already says which kind it is.

PERIOD_WAVE = {           # scraped period -> protocol time, for a best-effort guess
    "Fetal Period (Phase 1)": "Preg",
    "Years 0-4 (Phase 2)": "01-48mo",
    "Years 5-8 (Phase 3)": "06yr",
    "Years 9-12 (Phase 3)": "10yr",
    "Focus op 13": "14yr",
    "Focus op 17": "18yr",
}
DTYPE_WAVE = {            # scraped data_type -> protocol data type + sub-study
    "MRI": "subMRI-vic",
    "Microbiome": "fec",
    "Biomarker": "blc",
    "Omics": "blc",
    "Questionnaires": "qum",
    "Interviews & Questionnaires": "qum",
    "Hands on measurements and ultrasounds": "vic",
    "General data": "ms.",
}
# Checked in order, so the more specific token wins ("parents" before "parent",
# and both before "child", which appears in many wiki paths as "Generation R Child")
SUBJECT_TOKENS = [
    ("parentmri", "Family"), ("mriparent", "Family"), ("parents", "Family"),
    ("mother", "Mother"), ("partner", "Partner"), ("father", "Partner"),
    ("parent", "Mother"), ("fetal", "Fetal"), ("woman", "Mother"),
    ("child", "Child"),
]


# Any spelling of a subject -> its protocol spelling ("CHILD" -> "Child")
CANON_SUBJECT = {s.lower(): s for s in SUBJECT_OK}
CANON_SUBJECT.update({k.lower(): v for k, v in SUBJECT_FIX.items()})


def guess_subject(name, wiki_path):
    """(subject, where it came from). The file name beats the wiki path."""
    for source, label in ((name, "the file name"), (wiki_path, "the wiki path")):
        flat = re.sub(r"[^a-z]", "", str(source).lower())
        for token, subject in SUBJECT_TOKENS:
            if token in flat:
                return subject, label
    return "", ""


def iso_date(name):
    """YYYYMMDD from the name, converting the legacy DDMMYYYY spelling."""
    raw = file_date(name)
    if not raw:
        return "", ""
    for fmt in ("%Y%m%d", "%d%m%Y"):
        try:
            parsed = datetime.strptime(raw, fmt)
        except ValueError:
            continue
        iso = parsed.strftime("%Y%m%d")
        return iso, ("" if fmt == "%Y%m%d" else
                     f"<date> rewritten from the legacy DDMMYYYY '{raw}' to '{iso}'")
    return "", f"'{raw}' is not a valid date in any known format"


def guess_from_scrape(name):
    """Best-effort proposal parts for a name the report never listed.

    These are legacy names (CHILDMRI9_*, parentmri_freesurfer_*) with no entry
    in the previous review and no protocol wave.  <subject> comes from the name
    or the wiki path, <wave> from the scraped period + data type - all guesses,
    never protocol.  <content> is always left as a placeholder: the old names
    do not carry it in any recoverable form.
    """
    meta = scrape_meta.loc[name]
    period = str(meta.get("period", "") or "")
    dtype = str(meta.get("data_type", "") or "")
    path = str(meta.get("wiki_path", "") or "")

    subject, source = guess_subject(name, path)
    stem, time = DTYPE_WAVE.get(dtype, ""), PERIOD_WAVE.get(period, "")
    wave = f"{stem}{time}" if stem and time else ""
    date, date_note = iso_date(name)

    inferred = []
    if subject:
        inferred.append(f"<subject> '{subject}' guessed from {source}")
    if wave:
        inferred.append(f"<wave> '{wave}' guessed from the scraped period "
                        f"'{period}' and data type '{dtype}', not from the protocol")
    if date_note:
        inferred.append(date_note)
    return subject, wave, date, inferred


def propose_wiki_only(name):
    """(subject, content, wave, date, reasons) for a name the report never listed.

    Many of these already follow <subject>_<content>_<wave>_<date>, so the
    protocol resolver gets first try on them.  Only a genuinely legacy name
    (CHILDMRI9_*, parentmri_freesurfer_*) falls back to guessing from the
    scraped period and data type.
    """
    dtype = str(scrape_meta.loc[name].get("data_type", "") or "")
    reasons = ["listed on the wiki but absent from Report_DatawikiFiles_Wiki_271126.xlsx"]
    if dtype in DOMAIN_GAP:
        reasons.append(f"the report carries no {dtype} domain at all")

    date, date_note = iso_date(name)
    if date_note:
        reasons.append(date_note)

    # A name already in <subject>_<content>_<wave>_<date> shape can be read off.
    # The first part has to be a recognisable subject, or this is just a legacy
    # name that happens to have four parts (MRIparent_CMB_infarcten_31052021).
    subject = content = wave = ""
    parts = tidy(name).split("_")
    if len(parts) == 4 and parts[0].lower() in CANON_SUBJECT:
        subject, content = CANON_SUBJECT[parts[0].lower()], parts[1]
        wave, _, wave_note, _ = resolve_wave(parts[2], subject, content)
        if wave and wave_note:
            reasons.append(wave_note)
        if SECTION_ONLY.match(content):
            reasons.append(f"<content> is still a questionnaire section code ('{content}')")

    if not wave:
        # Guess the wave from the scraped metadata, keeping whatever the name gave
        guess_subject_, guess_wave, _, inferred = guess_from_scrape(name)
        subject = subject or guess_subject_
        wave = guess_wave
        reasons += inferred
    if not content:
        reasons.append("<content> must be assigned by hand - the old name does not carry it")
    return subject, content, wave, date, reasons


for name in wiki_only:
    subject, content, wave, date, reasons = propose_wiki_only(name)
    out.loc[len(out)] = {
        **{c: "" for c in out.columns},
        # file_name_old stays empty: the report records no rename history for
        # these, and the legacy name is already in file_name_current_wiki
        "file_name_current_wiki": name,
        "file_name_current_report": "",
        "wiki_mismatch": "only_in_wiki",
        "file_name_proposed": "_".join([
            subject or "<subject>", content or "<content>",
            wave or "<wave>", date or "<date>",
        ]),
        "status": UNCLEAR,
        # no previous-review row exists for these, so notes is reasons only
        "notes": merge_notes(None, reasons),
        "subject": subject,
        "content": content,
        "wave": wave,
        "date": date,
    }

# pi / wiki_path come from the scrape, so only rows with a wiki name have them
for col, src in [("pi", "pi"), ("wiki_path", "wiki_path")]:
    out[col] = [
        str(scrape_meta.loc[n, src]) if n and n in scrape_meta.index
        and pd.notna(scrape_meta.loc[n, src]) else ""
        for n in out["file_name_current_wiki"]
    ]

# --------------------------------------------------------------------------
# 5c. Finish the proposals
# --------------------------------------------------------------------------

# duplicate proposals (placeholders excluded - they are not real names)
out["complete"] = ~out["file_name_proposed"].str.contains("<")
dup = out.loc[out["complete"], "file_name_proposed"]
dups = set(dup[dup.duplicated(keep=False)])
mask = out["complete"] & out["file_name_proposed"].isin(dups)
out.loc[mask, "notes"] = out.loc[mask, "notes"].fillna("").str.cat(
    pd.Series(["proposed name is not unique - two or more files collapse onto it"] * mask.sum(),
              index=out.index[mask]),
    sep="; ").str.strip("; ")
out.loc[mask & (out["status"] == CLEAR), "status"] = CHECK

COLUMNS = [
    "file_name_old", "file_name_current_wiki", "file_name_current_report",
    "wiki_mismatch", "file_name_proposed", "status", "notes",
    "pi", "wiki_path",
    # supporting detail
    "subject", "content", "wave", "date", "qu_section", "prev_proposal",
    "review_match", "wiki_source", "wiki_tag", "wiki_sheet", "n_variables",
    "time_points",
]
out = (out.drop(columns=["complete"])
          .reindex(columns=COLUMNS)
          .sort_values(["status", "subject", "wave", "content"],
                       key=lambda c: c.map(RANK) if c.name == "status" else c)
          .reset_index(drop=True)
          .fillna(""))
# wiki_mismatch is NA when the two lists agree
out["wiki_mismatch"] = out["wiki_mismatch"].replace("", pd.NA)


README = {
    "file_name_old": "historical name(s): HISTORIC_DATAFILE from the report, several joined with '; '. Empty when the report records no rename history, and always empty for an only_in_wiki row (where the current wiki name is itself still the old-style one).",
    "file_name_current_wiki": "name on the scraped wiki shop pages (assets/datawiki_scrape_<date>.csv, record_type == 'data')",
    "file_name_current_report": "DATAFILE in Report_DatawikiFiles_Wiki_271126.xlsx (downloaded 27-11-2026)",
    "wiki_mismatch": "NA = the two lists agree | date = same name, different date stamp | typo = same file, name differs otherwise (spelling, padding, stray extension) | only_in_wiki = scraped but not in the report | only_in_excel = in the report but not scraped",
    "file_name_proposed": "<subject>_<content>_<wave>_<date> per presentation/guru-build.qmd. A part in <angle brackets> could not be derived, so the name is incomplete by construction.",
    "status": "clear = a protocol rule applies unambiguously | check = a decision was made that a PI/data manager should confirm | unclear = the protocol does not cover this file, or the current name is malformed. `notes` says why.",
    "notes": "the previous review's free-text notes first, then the generated reasons for this proposal and its status, joined with '; '",
    "pi": "PI(s) from the wiki scrape, '|'-separated",
    "wiki_path": "where the file sits on the data wiki, from the scrape",
    "subject": "proposed <subject> (previous review's correction where available)",
    "content": "proposed <content> (previous review's correction where available)",
    "wave": "proposed <wave>: data type + reporter + time, with sub-sample and collection specifiers",
    "date": "last-update date, YYYYMMDD",
    "qu_section": "full questionnaire section/item spec from the old source value; item ranges are dropped from <wave>",
    "prev_proposal": "the intermediate proposal from Report_DatawikiFiles_corrected.xlsx, for traceability",
    "review_match": "how this row was matched to the previous review: exact / normalised name / subject+content / new file",
    "wiki_source": "SOURCE annotation from the report (independent evidence for the wave)",
    "wiki_tag": "TAG annotation from the report",
    "wiki_sheet": "report sheet(s) the file appears on",
    "n_variables": "number of variable rows for this file in the report",
    "time_points": "time points noted in the previous review",
}
readme = pd.DataFrame({"field": list(README), "meaning": list(README.values())})

with pd.ExcelWriter(OUT, engine="openpyxl") as w:
    out.to_excel(w, sheet_name="File names", index=False)
    vocab.to_excel(w, sheet_name="Wave vocabulary", index=False)
    dropped.to_excel(w, sheet_name="Dropped files", index=False)
    abbr.to_excel(w, sheet_name="Abbreviations", index=False)
    readme.to_excel(w, sheet_name="README", index=False)

print(f"wrote {OUT}")
print()
print(f"rows: {len(out)}  (report {len(report_names)}, wiki {len(wiki_names)})")
print()
print("wiki_mismatch:")
print(out["wiki_mismatch"].fillna("(agree)").value_counts().to_string())
print()
print("status:")
print(out["status"].value_counts().to_string())
print()
print("complete proposals:", (~out["file_name_proposed"].str.contains("<")).sum())
print("file_name_old filled:", (out["file_name_old"] != "").sum())
print("dropped from previous review:", len(dropped))
