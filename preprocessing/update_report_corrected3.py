#!/usr/bin/env python3
"""Update the data-wiki file-name report to the decisions in documentation/guru-build.qmd.

Reads  preprocessing/Report_DatawikiFiles_corrected2.xlsx
Writes preprocessing/Report_DatawikiFiles_corrected3.xlsx

* renames waves to the protocol's current decisions (13yr vs 14yr, MRI, COVID, ...)
* rebuilds file_name_proposed from <subject>_<content>_<wave>_<date>
* clears only note fragments the updated protocol has resolved; PI questions stay
* merges the Abbreviations sheet with GuRu-RAG/measures/abbreviations.json

Run:  python3 preprocessing/update_report_corrected3.py
"""
import pandas as pd, re, json, collections
SRC = "/Users/Serena/Desktop/GuRu/GuRu/preprocessing/Report_DatawikiFiles_corrected2.xlsx"
OUT = "/Users/Serena/Desktop/GuRu/GuRu/preprocessing/Report_DatawikiFiles_corrected3.xlsx"
xl = pd.ExcelFile(SRC)
sheets = {s: pd.read_excel(SRC, sheet_name=s) for s in xl.sheet_names}
fn = sheets["File names"].copy()
log = []

# ---------- 1. wave remapping ----------
# whole-wave renames (prefix match, preserving any -SECTION suffix)
WAVE_MAP = {
    "qum14yr":  "qum13yr1",    # GR1093 13.48
    "qum14yr1": "qum13yr1",    # GR1093 13.48
    "qum14yr2": "qum13yr2",    # GR1094 13.58
    "quc14yr1": "quc13yr1",    # GR1095 13.52
    "quc14yr2": "quc13yr2",    # GR1096 13.71 (documented exception)
    "vic14yr":  "vic13yr",     # F13 visit 13.54
    "vim14yr":  "vim13yr",
    "vip14yr":  "vip13yr",
    "subMRI-vic14yr": "vic14yr",   # F13 MRI 13.82, MRI now in <content>
    "subMRI-vic10yr": "vic10yr",   # F9  MRI 9.93, MRI now in <content>
    "subMRI-vic06yr": "subMRI-vic08yr",  # MRI5 7.96
    "subMRI-vic18yr": "vic19yr",   # F17 MRI 18.67
    "qut07yr":  "qut06yr",     # TRF 6.27
    "subApp-rec17yr": "subApp-rec18yr",  # App17 18.56
    "quc18yr3": "quc20yr",     # GR1222 20.32
    "exc11yr":  "exc12yr",     # CITO 11.88
    "vih06yr":  "subPsych-vih07yr",      # SCQ/DISC home visit 6.79
}
def remap(w):
    if not isinstance(w, str): return w, None
    m = re.match(r"^(.*?)(-[A-Z][A-Za-z0-9,\-]*)?$", w)
    base, sec = (m.group(1), m.group(2) or "") if m else (w, "")
    if base in WAVE_MAP: return WAVE_MAP[base] + sec, base
    return w, None
newwave, changed = [], []
for w in fn["wave"]:
    nw, old = remap(w)
    newwave.append(nw)
    changed.append(old)
fn["wave"] = newwave
for old, new in collections.Counter(
        (o, n) for o, n, c in zip(sheets["File names"]["wave"], newwave, changed) if c).items():
    pass
nch = sum(1 for a, b in zip(sheets["File names"]["wave"], newwave) if a != b)
log.append(f"wave renamed on {nch} rows via {len(WAVE_MAP)} base-wave rules")

# per-file overrides (wiki name -> wave)
FILE_WAVE = {
 "Child_Peers_2011-2012Y_20250718": "exc08yr",          # school study, 7.67y  (was zch06yr!)
 "Child_SCQ_HomeVisit05Y_20250804": "subPsych-vih07yr",
 "Child_Response_Homevisit5Y_20250722": "subPsych-vih07yr",
 "Child_DISC-IV_6Y_20250718": "subPsych-vih07yr",
 "Child_TeacherReportBullying_2008-2012Y_20250718": "qut06yr",
 "CHILDMETABOLOMICS_5_28082024 (Nightingale)": "blc06yr",
 "CHILDMETABOLOMICS_9_28082024 (Nightingale)": "blc10yr",
 # --- COVID: these had inherited the F13 questionnaire wave
 "CHILD_CovidQuestionnaire1_27122021":   "subCOVID-quc16yr",
 "CHILD_CovidQuestionnaire2_15122021":   "subCOVID-quc17yr1",
 "CHILD_CovidQuestionnaireFU1_15122021": "subCOVID-quc17yr2",
 "CHILD_CovidQuestionnaireFU2_15122021": "subCOVID-quc17yr3",
 # --- microbiome (qmd 5-8 and 9-12 blocks)
 "Child_NasopharyngealBacterialCarriage_Swab05Y_20250821": "nsc06yr",
 "CHILDmicrobiomeFaeces9_07102021":     "fec10yr",
 "MICRIOBIOME9CHILD_selection_28092020": "nsc10yr",
 "filtered_FV_ps.Robject":              "sac10yr",
 # --- DNAm release 4 selection files: one per draw
 "Child_DNAmRelease4SelectionFile_Birth_20260424": "blcBirth",
 "Child_DNAmRelease4SelectionFile_5y_20260424":    "blc06yr",
 "Child_DNAmRelease4SelectionFile_9y_20260424":    "blc10yr",
 "Child_DNAmRelease4SelectionFile_13y_20260424":   "blc13yr",
 "Child_DNAmRelease4SelectionFile_17y_20260424":   "blc18yr",
 "Child_DNAmRelease4SelectionFile_Birth_inclBridges_20260424": "blcBirth",
 "Child_DNAmRelease4SelectionFile_5y_inclBridges_20260424":    "blc06yr",
 "Child_DNAmRelease4SelectionFile_9y_inclBridges_20260424":    "blc10yr",
 "Child_DNAmRelease4SelectionFile_ALL_20260424":   "bl.Birth-18yr",
 "Zip_Celtypes_Child_450kmethRelease3_20251014":   "bl.Birth-10yr",
 "CHILDIMMUNOtruecounsts0-6y_14012015":            "bl.06mo-06yr",
 # The early-life-stress score is built from questionnaires, so it is a qu. collection
 # and not multi-source. Its "Additional_info" companion (wiki items 001902/001903, same
 # page and PI) had its wave guessed as qum10yr from the scraped period; both take the
 # same wave. Confirmed by PI.
 "Child_ELSScore_0-10Y_20250805":                  "qu.Birth-10yr",
 "Child_ELSScore_0-10Y_Additional_info":           "qu.Birth-10yr",
 # same construct, and its twin Child_EarlyLifeStress_Pregnancy is already qu.Preg
 "Child_EarlyLifeStress_Postnatal_20250919":       "qu.Birth-10yr",
}
# notes that a corrected wave has made obsolete (cleared per file, not globally)
WAVE_NOTE = {
 "Child_ELSScore_0-10Y_Additional_info":
     "wave taken from its sibling Child_ELSScore_0-10Y_20250805 (same wiki page, "
     "adjacent wiki item): a questionnaire-derived score spanning birth to 10 years, "
     "not a 10-year maternal questionnaire",
}
PLATFORM = {"Tagman":"subTaqMan","GSA":"subGSA","GWAv3":"subGWAv3","GWAv4":"subGWAv4"}
for i, r in fn.iterrows():
    wiki = str(r["file_name_current_wiki"])
    if "DISC-IV" in str(r["file_name_proposed"]):
        fn.at[i, "wave"] = "subPsych-vih07yr"; continue
    if wiki in FILE_WAVE:
        fn.at[i, "wave"] = FILE_WAVE[wiki]; log.append(f"  override {wiki} -> {FILE_WAVE[wiki]}")
    else:
        for tag, new in PLATFORM.items():
            if re.search(rf"_{tag}_", wiki):
                fn.at[i, "wave"] = new; break
log.append(f"genotyping waves set on {fn['wave'].astype(str).str.startswith('sub').sum()} sub* rows")

# ---------- 1b. <content> for the files that still had none ----------
# MRI is no longer a sub-study prefix, so the modality/organ has to live in <content>.
# The modality is a *suffix* (BrainMRI, HeartMRI), with a -Section suffix after it for a
# narrower slice of the same scan (BrainMRI-DTI). MRI_SUFFIX below flips the two
# MRI-prefixed terms the sheet already had (MRILungs, MRIKneeMorphology) to match.
CONTENT = {
 # --- MRI4/MRI5 pilot (subMRI-vic08yr); these rows had no <subject> either
 "MRI4MEDICATIONUSE_03032014":                  "MedicationUse",
 "MRI5DONATING_08012014":                       "Donation",
 "MRI5HANDEDNESS_21082013":                     "Handedness",
 "MRI5NormalSinus_16112020":                    "BrainMRI-IncidentalFindings",
 "MRI5respons_14082013":                        "Response",
 "MRIDOGTASK_RUN1_28102013":                    "BrainMRI-DogTask",
 "MRIDOGTASK_RUN2_22072014":                    "BrainMRI-DogTask",
 "MRINEPSYincldomains_03042015":                "NEPSY",
 "wisc_tscores_03052021":                       "WISC-V",
 # --- Focus@9 imaging (vic10yr)
 "CHILDMRI9_IFpinealgland_26092019":            "BrainMRI-IncidentalFindings",
 "CHILDMRI9_exclusionlistbrain_10052017":       "BrainMRI-Exclusions",
 "CHILDMRI9_pinealis_cerebellar_tonsils_03062021": "BrainMRI-IncidentalFindings",
 "CHILDMRIABDOMEN-gonads_23112016":             "AbdomenMRI-Gonads",
 "CHILDMRIABDOMEN9_23112016":                   "AbdomenMRI",
 "CHILDMRICARDIO9inclZ_14122016":               "HeartMRI",
 "CHILDMRICARDIO_standardizedbsa_12102018":     "HeartMRI",
 "CHILDMRIFATMASS9_14122016":                   "FatMassMRI",
 "CHILD_Edingburgh HandednessF9_30102020":      "Handedness",
 "MRI9RESPONS_02062022":                        "Response",
 "f5_f9_DTI_atpx_RLM-Distribution_26Jan2017b_labels": "BrainMRI-DTI",
 # --- Focus@13 imaging (vic14yr)
 "CHILDMRI13_GR1098_B5_Pain_24032021.sav":      "Pain",
 "CHILDMRI13_KneeScoring_07022023":             "KneeMorphologyMRI",
 "CHILDMRI13fatmass_25042022":                  "FatMassMRI",
 "CHILDMRI13respons_08072021":                  "Response",
 "ChildMRIBrainif_F13_10122020.sav":            "BrainMRI-IncidentalFindings",
 # --- Focus@17 imaging (vic19yr)
 "CHILDMRI17_GR1206_B5_Pain_28112024":          "Pain",
 # --- parent MRI study (subject Family)
 "DTI_data_20220728":                           "BrainMRI-DTI",
 "MRIparent_CMB_infarcten_31052021":            "BrainMRI-IncidentalFindings",
 "MRIparent_Cognition_fulldata_20210720":       "Cognition",
 "MRIparent_Cognition_limited_20210720":        "Cognition",
 "MRIparent_MRIcore_data_20220728":             "BrainMRI",
 "MRIparent_WMH_01072021":                      "BrainMRI-WhiteMatterHyperintensities",
 "MRIparent_Weight_Jumping_Plate_Complete_01072021": "JumpingPlate",
 "MRIparent_form_19082021":                     "General",
 "MRIparent_interview_19082021":                "General",
 "parentmri_freesurfer_v6_05Apr2022_aparc_stats_pull30Apr2021":  "BrainMRI-FreeSurfer",
 "parentmri_freesurfer_v6_05Apr2022_aseg_stats_pull30Apr2021":   "BrainMRI-FreeSurfer",
 "parentmri_freesurfer_v6_05Apr2022_lobes_stats_pull30Apr2021":  "BrainMRI-FreeSurfer",
 "parentmri_freesurfer_v6_05Apr2022_tbv_stats_pull30Apr2021":    "BrainMRI-FreeSurfer",
 "parentmri_freesurfer_v6_05Apr2022_wmparc_stats_pull30Apr2021": "BrainMRI-FreeSurfer",
 # --- omics / molecular
 "CHILDIMMUNOtruecounsts0-6y_14012015":         "CellCountsImmunology",
 "CHILDMETABOLOMICS_5_28082024 (Nightingale)":  "Metabolomics",
 "CHILDMETABOLOMICS_9_28082024 (Nightingale)":  "Metabolomics",
 "CHILDmicrobiomeFaeces9_07102021":             "Microbiome",
 "MICRIOBIOME9CHILD_selection_28092020":        "Microbiome-Selection",
 "filtered_FV_ps.Robject":                      "Microbiome",
 "Child_DNAmRelease4SelectionFile_Birth_inclBridges_20260424": "DNAmRelease4SelectionFile",
 "Child_DNAmRelease4SelectionFile_5y_inclBridges_20260424":    "DNAmRelease4SelectionFile",
 "Child_DNAmRelease4SelectionFile_9y_inclBridges_20260424":    "DNAmRelease4SelectionFile",
 "GENRNXT_Child_DNAmRelease4SelectionFile_Birth_20260424":     "DNAmRelease4SelectionFile",
 "Zip_Celtypes_Child_450kmethRelease3_20251014": "DNAm450K-CellTypes-Release3",
 # --- questionnaires
 "Child_ELSScore_0-10Y_Additional_info":        "ELSScore",
 "CHILD_CovidQuestionnaire1_27122021":          "Covid19",
 "CHILD_CovidQuestionnaire2_15122021":          "Covid19",
 "CHILD_CovidQuestionnaireFU1_15122021":        "Covid19",
 "CHILD_CovidQuestionnaireFU2_15122021":        "Covid19",
}
# the MRI4/MRI5 and wisc rows carry no <subject>; they are all child measures
CONTENT_SUBJECT = {k: "Child" for k in (
 "MRI4MEDICATIONUSE_03032014", "MRI5DONATING_08012014", "MRI5HANDEDNESS_21082013",
 "MRI5NormalSinus_16112020", "MRI5respons_14082013", "MRIDOGTASK_RUN1_28102013",
 "MRIDOGTASK_RUN2_22072014", "MRINEPSYincldomains_03042015", "wisc_tscores_03052021")}
# content terms inferred from the file name alone - flag for the PI to confirm
CONTENT_UNSURE = {
 "MRI5DONATING_08012014": "content 'Donation' inferred from the file name; confirm what MRI5DONATING holds",
 "MRI5NormalSinus_16112020": "content read as a brain incidental finding (dural venous sinus); confirm it is not cardiac sinus rhythm",
 "MRIparent_form_19082021": "content 'General' is a placeholder; confirm what the parent-MRI form covers",
 "MRIparent_interview_19082021": "content 'General' is a placeholder; confirm what the parent-MRI interview covers",
}
n_cont = n_subj = 0
for i, r in fn.iterrows():
    wiki = str(r["file_name_current_wiki"])
    if wiki in CONTENT and pd.isna(r["content"]):
        fn.at[i, "content"] = CONTENT[wiki]; n_cont += 1
    if wiki in CONTENT_SUBJECT and pd.isna(r["subject"]):
        fn.at[i, "subject"] = CONTENT_SUBJECT[wiki]; n_subj += 1
log.append(f"<content> assigned on {n_cont} rows ({n_subj} also got <subject>); "
           f"{int(fn['content'].isna().sum())} rows still without a content term")

def mri_suffix(c):
    """MRIBrain-DTI -> BrainMRI-DTI; MRILungs -> LungsMRI. No-op on everything else."""
    if not isinstance(c, str):
        return c
    head, dash, tail = c.partition("-")
    m = re.fullmatch(r"MRI([A-Za-z0-9.&]+)", head)
    return f"{m.group(1)}MRI{dash}{tail}" if m else c
flipped = {c: mri_suffix(c) for c in fn["content"].dropna().unique()
           if mri_suffix(c) != c}
fn["content"] = fn["content"].map(mri_suffix)
log.append(f"MRI content terms flipped to suffix form ({len(flipped)}): "
           + ", ".join(f"{a}->{b}" for a, b in sorted(flipped.items())))

# rebuild file_name_proposed from parts wherever wave is known
orig_wave = sheets["File names"]["wave"].copy()   # before any renaming, for 'build'

def build(r):
    subj, cont, wave, date = r["subject"], r["content"], r["wave"], r["date"]
    if not isinstance(wave, str):
        return r["file_name_proposed"]
    if pd.isna(subj) or pd.isna(cont):
        # <content> not assigned yet: keep the placeholder name, but still swap in the
        # new wave so file_name_proposed never contradicts the wave column
        old, prop = orig_wave.get(r.name), str(r["file_name_proposed"])
        if isinstance(old, str) and old and old != wave and old in prop:
            return prop.replace(old, wave)
        return r["file_name_proposed"]
    d = "" if pd.isna(date) else str(int(date))
    return f"{subj}_{cont}_{wave}_{d}".rstrip("_")
old_prop = fn["file_name_proposed"].copy()
fn["file_name_proposed"] = fn.apply(build, axis=1)
log.append(f"file_name_proposed rebuilt on {(old_prop != fn['file_name_proposed']).sum()} rows")

# ---------- 2. clear resolved note fragments ----------
RESOLVED = [
 r"17-22y block is \[TODO\](?: in the protocol)?",
 r"protocol example uses subApp-rec17yr, but the median-age rule would give 18yr",
 r"(?:TaqMan candidate-gene genotyping|Global Screening Array genotyping|GWA release v[34])\s*:?\s*a platform(?:/release)?, not a wave\.?(?: The protocol has no platform slot[^;]*)?",
 r"a platform(?:/release)?, not a wave - see Tagman",
 r"nominal 17y visit -> median 18y",
 r"nominal 5y visit, median child age ~6y",
 r"protocol queries whether the 6-year assessment had a home-visit component",
 r"GR120[34] = Quest17y[^;]*",
 r"protocol has no tag for these yet -> placeholder quc18yr3",
 r"the assay belongs in <content>[^;]*",
 r"DNAm assay belongs in <content>",
 # every file now carries a <content> term
 r"<content> must be assigned by hand - the old name does not carry it",
 # this one wave was corrected from the guess to its sibling's wave; see WAVE_NOTE
 r"<wave> 'qum10yr' guessed from the scraped period[^;]*",
]
cleared = collections.Counter()
def clean(note):
    if not isinstance(note, str): return note
    parts = [p.strip() for p in note.split(";")]
    keep = []
    for p in parts:
        hit = next((pat for pat in RESOLVED if re.fullmatch(pat, p, flags=re.I)), None)
        if hit: cleared[hit] += 1
        else: keep.append(p)
    return "; ".join(keep) if keep else pd.NA
before = fn["notes"].notna().sum()
fn["notes"] = fn["notes"].map(clean)
after = fn["notes"].notna().sum()
log.append(f"notes: {before} -> {after} non-empty ({before-after} rows emptied)")
for pat, c in cleared.most_common(): log.append(f"    cleared {c:>3}x  {pat[:70]}")

CONFLICT = "the protocol's collections table maps this to a '-14yr' span, but the F13 blood/visit is 13.5y -> blc13yr/vic13yr; confirm 13 vs 14"
mask = fn["wave"].astype(str).str.contains(r"\.(?:\d{2}|Birth)-1[48]yr", regex=True, na=False)
fn.loc[mask, "notes"] = fn.loc[mask, "notes"].fillna("").astype(str).str.strip("; ").apply(
    lambda n: (n + "; " if n else "") + CONFLICT)
log.append(f"flagged the 13-vs-14yr collection-span conflict on {int(mask.sum())} rows")

# note the <content> terms that were inferred rather than documented, and why a
# guessed <wave> was overridden
for i, r in fn.iterrows():
    wiki = str(r["file_name_current_wiki"])
    for q in (CONTENT_UNSURE.get(wiki), WAVE_NOTE.get(wiki)):
        if not q:
            continue
        cur = fn.at[i, "notes"]          # re-read: a file may take both notes
        n = "" if pd.isna(cur) else str(cur).strip("; ")
        fn.at[i, "notes"] = (n + "; " if n else "") + q
log.append(f"flagged {len(CONTENT_UNSURE)} inferred <content> terms and "
           f"{len(WAVE_NOTE)} overridden <wave> guesses")
sheets["File names"] = fn

# ---------- 3. Abbreviations: merge existing + abbreviations.json ----------
AJ = "/Users/Serena/Desktop/GuRu/GuRu-RAG/measures/abbreviations.json"
js = json.load(open(AJ))
ab = sheets["Abbreviations"].copy()
ab.columns = [c.strip() for c in ab.columns]
rows = {}
for _, r in ab.iterrows():
    k = str(r["Abbreviation"]).strip()
    if k and k.lower() != "nan":
        rows[k] = {"Abbreviation": k,
                   "Definition": None if pd.isna(r["Definition"]) else str(r["Definition"]).strip(),
                   "Reference": None if pd.isna(r.get("Reference")) else str(r.get("Reference")).strip(),
                   "source": "report"}
for k, v in js.items():
    k = k.strip()
    if k in rows:
        if not rows[k]["Definition"]: rows[k]["Definition"] = v
        rows[k]["source"] = "report + abbreviations.json"
    else:
        rows[k] = {"Abbreviation": k, "Definition": v, "Reference": None,
                   "source": "abbreviations.json"}

# which abbreviations actually occur in the workbook?
hay = " ".join(
    fn[c].astype(str).str.cat(sep=" ") for c in
    ["file_name_proposed", "content", "wave", "file_name_current_wiki", "notes"])
def used(a):
    # token match: letters/digits/±-/. abbreviation bounded by non-alphanumerics
    return re.search(rf"(?<![A-Za-z0-9]){re.escape(a)}(?![A-Za-z0-9])", hay) is not None
for k, v in rows.items(): v["used_in_file"] = used(k)

abb = pd.DataFrame(sorted(rows.values(), key=lambda d: d["Abbreviation"].upper()))
abb = abb[["Abbreviation", "Definition", "Reference", "source", "used_in_file"]]
abb["needs_definition"] = abb["Definition"].isna() | (abb["Definition"].astype(str).str.strip() == "")
sheets["Abbreviations"] = abb
log.append(f"Abbreviations: {len(ab)} report + {len(js)} json -> {len(abb)} merged "
           f"({int(abb['used_in_file'].sum())} used in file, "
           f"{int(abb['needs_definition'].sum())} without a definition)")

# ---------- 4. Wave vocabulary: apply the same renames ----------
wv = sheets["Wave vocabulary"].copy()
nw = [remap(w)[0] for w in wv["proposed_wave"]]
nchv = sum(1 for a, b in zip(wv["proposed_wave"], nw) if a != b)
wv["proposed_wave"] = nw
wv["used"] = wv["proposed_wave"].isin(set(fn["wave"].dropna().astype(str)))
sheets["Wave vocabulary"] = wv
log.append(f"Wave vocabulary: {nchv} proposed_wave values renamed; "
           f"'used' recomputed ({int(wv['used'].sum())} True)")

# ---------- 5. README additions ----------
rm = sheets["README"].copy()
extra = pd.DataFrame({"field": ["source", "used_in_file", "needs_definition"],
  "meaning": ["Abbreviations sheet: where the entry came from - the previous report sheet, "
              "GuRu-RAG/measures/abbreviations.json, or both.",
              "Abbreviations sheet: TRUE when the abbreviation occurs in file_name_proposed, "
              "content, wave, file_name_current_wiki or notes on the 'File names' sheet.",
              "Abbreviations sheet: TRUE when no definition is available yet - needs filling in."]})
sheets["README"] = pd.concat([rm, extra], ignore_index=True)

with pd.ExcelWriter(OUT, engine="openpyxl") as w:
    for s in ["File names", "Abbreviations", "Wave vocabulary", "Dropped files", "README"]:
        sheets[s].to_excel(w, sheet_name=s, index=False)
print("\n".join(log))
print(f"\nWROTE {OUT}")
