import marimo

__generated_with = "0.14.17"
app = marimo.App(width="columns")


@app.cell(column=0, hide_code=True)
def _(mo):
    mo.md(
        r"""
        # Data wiki file names

        Explore the Generation R data-wiki file list and check it against the
        **file name protocol** (`presentation/guru-build.qmd`):

        ```
        <subject>_<content>_<wave>_<date>
        ```

        Inputs

        | file | role |
        |---|---|
        | `Report_DatawikiFiles_Wiki_271126.xlsx` | authoritative **current** file list (downloaded 27-11-2026) |
        | `Report_DatawikiFiles_corrected2.xlsx` | the review: one row per file, `file_name_current_report` / `file_name_current_wiki` -> `file_name_proposed` + `status` |
        | `Report_DatawikiFiles_corrected.xlsx` | the previous review (subject/content corrections, notes) |

        `Report_DatawikiFiles_corrected2.xlsx` is **generated**, not hand-edited:
        the mapping lives in `build_corrected2.py`. Edit the mapping tables there
        (`GR_WAVE`, `WAVE_MAP`, `CONTENT_OVERRIDE`) and re-run, rather than
        patching the spreadsheet.
        """
    )
    return


@app.cell(hide_code=True)
def _():
    import marimo as mo
    import re
    from datetime import datetime

    import pandas as pd
    from pyprojroot.here import here

    proj_dir = str(here())
    prep_dir = f"{proj_dir}/preprocessing"
    return datetime, mo, pd, prep_dir, re


@app.cell
def _(pd, prep_dir):
    # ---- current file list (the wiki report) -----------------------------
    WIKI_SHEETS = ["Child&Family", "Coredata", "Parents", "Omics"]

    _xls = pd.read_excel(
        f"{prep_dir}/Report_DatawikiFiles_Wiki_271126.xlsx",
        sheet_name=None,
        engine="openpyxl",
    )
    for _s, _d in _xls.items():
        print(f"{_s}: {_d.shape[0]:>6} rows  {list(_d.columns)}")

    # Long format: one row per variable
    wiki = pd.concat(
        [_xls[s].assign(wiki_sheet=s) for s in WIKI_SHEETS], ignore_index=True
    )
    wiki["DATAFILE"] = wiki["DATAFILE"].astype(str).str.strip()

    Abbreviations = _xls["Abbreviations"].rename(columns={"Abbrevation": "Abbreviation"})
    UpdateOct2025 = _xls["UpdateFilesDatawikiOktober2025"]
    return Abbreviations, UpdateOct2025, wiki


@app.cell
def _(pd, prep_dir):
    # ---- the review ------------------------------------------------------
    review = pd.read_excel(
        f"{prep_dir}/Report_DatawikiFiles_corrected2.xlsx",
        sheet_name="File names",
        engine="openpyxl",
    ).fillna("")

    wave_vocab = pd.read_excel(
        f"{prep_dir}/Report_DatawikiFiles_corrected2.xlsx",
        sheet_name="Wave vocabulary",
        engine="openpyxl",
    )
    dropped = pd.read_excel(
        f"{prep_dir}/Report_DatawikiFiles_corrected2.xlsx",
        sheet_name="Dropped files",
        engine="openpyxl",
    )
    prev_review = pd.read_excel(
        f"{prep_dir}/Report_DatawikiFiles_corrected.xlsx",
        sheet_name="File names",
        engine="openpyxl",
    )
    return dropped, prev_review, review, wave_vocab


@app.cell(hide_code=True)
def _(mo, review):
    mo.md(
        f"""
        ### Status overview

        **{len(review)}** current files.

        | status | n | meaning |
        |---|---|---|
        | `clear`   | {(review.status == 'clear').sum()}   | a protocol rule applies unambiguously |
        | `check`   | {(review.status == 'check').sum()}   | a decision was made that a PI / data manager should confirm |
        | `unclear` | {(review.status == 'unclear').sum()} | the protocol does not cover this file, or the current name is malformed |
        """
    )
    return


@app.cell
def _(mo, review):
    status_filter = mo.ui.multiselect(
        options=["clear", "check", "unclear"],
        value=["check", "unclear"],
        label="status",
    )
    subject_filter = mo.ui.multiselect(
        options=sorted(review.subject.unique()),
        value=sorted(review.subject.unique()),
        label="subject",
    )
    mo.hstack([status_filter, subject_filter], justify="start")
    return status_filter, subject_filter


@app.cell
def _(review, status_filter, subject_filter):
    selection = review[
        review.status.isin(status_filter.value)
        & review.subject.isin(subject_filter.value)
    ]
    selection[
        ["file_name_current_report", "file_name_current_wiki", "file_name_proposed", "status", "notes"]
    ]
    return (selection,)


@app.cell(column=1, hide_code=True)
def _(mo):
    mo.md(
        r"""
        ### Does the proposal obey the protocol grammar?

        The protocol defines `<wave>` as

        ```
        [sub<Name>-] <datatype><reporter> <time> [-<section|subset>]
        [sub<Name>-] <tag>.               <time> [-<section|subset>]      # collection
        ```

        * `<datatype>`: `qu vi in ex re zc` + biosamples `bl ur sa ns ha fe sp`
        * `<reporter>`: `m` main caregiver, `p` partner, `c` child, `t` teacher, `h` home
        * `<time>`: 2 digits + `wg` / `mo` / `yr`, or the anchors `Intake` `Birth` `Preg`,
          optionally a range `a-b`, optionally a trailing count (`qumIntake1`)
        * collections join with `.` - generic `ms.` or a specific tag (`GGD.`)

        A placeholder (`<wave>`, `<content>`, `<date>`) means that part could not be
        derived; those rows always carry status `unclear`.
        """
    )
    return


@app.cell
def _(re):
    DATATYPES = ["qu", "vi", "in", "ex", "re", "zc",
                 "bl", "ur", "sa", "ns", "ha", "fe", "sp"]
    REPORTERS = list("mpcth")
    UNIT = r"(?:wg|mo|yr)"
    ANCHOR = r"(?:Intake|Birth|Preg)"
    # a single time point, or a range whose first endpoint may omit the unit
    TIME = (
        rf"(?:{ANCHOR}|\d{{2}}{UNIT}"
        rf"|(?:{ANCHOR}|\d{{2}}{UNIT}?)-(?:{ANCHOR}|\d{{2}}{UNIT}))"
    )
    WAVE_RE = re.compile(
        r"^(?:sub[A-Z][A-Za-z0-9]*-)?"                     # sub-sample / sub-study
        rf"(?:(?:{'|'.join(DATATYPES)})[{''.join(REPORTERS)}]"  # datatype + reporter
        r"|(?:[A-Za-z]{2,5})\.)"                           # or collection tag + '.'
        rf"{TIME}\d?"                                      # time (+ optional count)
        r"(?:-[A-Z][A-Za-z0-9]*)?$"                        # section / subset tag
    )
    SUBJECTS_OK = {"Child", "Mother", "Partner", "Family", "Fetal"}
    return SUBJECTS_OK, WAVE_RE


@app.cell
def _(SUBJECTS_OK, WAVE_RE, datetime, pd, review):
    def check_proposal(name):
        """Return a list of protocol violations for one proposed file name."""
        problems = []
        if "<" in name:
            problems.append("incomplete: " + ", ".join(
                p for p in ["<subject>", "<content>", "<wave>", "<date>"] if p in name))
            return problems

        parts = name.split("_")
        if len(parts) != 4:
            problems.append(f"{len(parts)} parts, expected 4")
            return problems

        subject, content, wave, date = parts
        if subject not in SUBJECTS_OK:
            problems.append(f"<subject> '{subject}' not in {sorted(SUBJECTS_OK)}")
        if not content:
            problems.append("<content> empty")
        if not WAVE_RE.match(wave):
            problems.append(f"<wave> '{wave}' does not match the protocol grammar")
        try:
            datetime.strptime(date, "%Y%m%d")
        except ValueError:
            problems.append(f"<date> '{date}' is not YYYYMMDD")
        return problems

    grammar = review[["file_name_current_report", "file_name_proposed", "status"]].copy()
    grammar["problems"] = grammar.file_name_proposed.map(
        lambda n: "; ".join(check_proposal(n))
    )
    grammar["ok"] = grammar.problems == ""

    print(f"pass:  {grammar.ok.sum():>4}")
    print(f"fail:  {(~grammar.ok).sum():>4}")
    print()
    print(pd.crosstab(grammar.status, grammar.ok).to_string())
    return (grammar,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(
        r"""
        Every grammar failure should be a row the review already marked `unclear`.
        Anything failing while marked `clear` or `check` is a **bug in the mapping
        tables** - fix `build_corrected2.py` and regenerate.
        """
    )
    return


@app.cell
def _(grammar):
    # Grammar failures that the review did NOT already flag as unclear
    grammar[(~grammar.ok) & (grammar.status != "unclear")][
        ["file_name_current_report", "file_name_proposed", "status", "problems"]
    ]
    return


@app.cell
def _(grammar):
    grammar[~grammar.ok][["file_name_current_report", "file_name_proposed", "problems"]]
    return


@app.cell(column=2, hide_code=True)
def _(mo):
    mo.md(
        r"""
        ### `<wave>` vocabulary

        How the old source values were translated, and which translations are
        actually exercised by the current file list.
        """
    )
    return


@app.cell
def _(mo, wave_vocab):
    mo.ui.tabs(
        {
            "used": wave_vocab[wave_vocab.used],
            "unused (kept for history)": wave_vocab[~wave_vocab.used],
            "needs a protocol decision": wave_vocab[wave_vocab.status == "unclear"],
        }
    )
    return


@app.cell
def _(review):
    # Proposed waves, most common first: the controlled vocabulary in practice
    review.wave.replace("", "(unresolved)").value_counts()
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(
        r"""
        #### Waves grouped by data type + sub-sample

        Useful for spotting a wave that was spelled two ways (`vic06yr` vs `vich06yr`)
        or a time scale used outside its range (`mo` beyond 4 years).
        """
    )
    return


@app.cell
def _(pd, review):
    _w = review.loc[review.wave != "", "wave"]
    wave_parts = pd.DataFrame(
        {
            "wave": _w,
            "subsample": _w.str.extract(r"^(sub[A-Za-z0-9]+)-")[0].fillna("-"),
            "stem": _w.str.replace(r"^sub[A-Za-z0-9]+-", "", regex=True),
        }
    )
    wave_parts["prefix"] = wave_parts.stem.str[:3]
    wave_parts["scale"] = (
        wave_parts.stem.str.extract(r"(wg|mo|yr)\d?$")[0].fillna("-")
    )
    wave_parts.groupby(["subsample", "prefix", "scale"]).size().sort_values(ascending=False)
    return (wave_parts,)


@app.cell
def _(wave_parts):
    wave_parts.drop_duplicates("wave").sort_values(["subsample", "stem"])
    return


@app.cell(column=3, hide_code=True)
def _(mo):
    mo.md(
        r"""
        ### `<subject>` and `<content>`

        `<subject>` is a closed list: `Child`, `Mother`, `Partner`, `Family`, `[Fetal]`.
        Anything else in the *current* names had to be remapped.
        """
    )
    return


@app.cell
def _(pd, review, wiki):
    _cur_subject = (
        pd.Series(sorted(wiki.DATAFILE.unique())).str.split("_").str[0]
        .value_counts().rename("current")
    )
    _new_subject = review.subject.value_counts().rename("proposed")
    pd.concat([_cur_subject, _new_subject], axis=1).fillna(0).astype(int)
    return


@app.cell
def _(pd, review):
    # Rows whose <subject> is not the one the current file name carries
    _named = review.file_name_current_report.replace("", pd.NA).fillna(
        review.file_name_current_wiki)
    review[(review.subject != "") & (review.subject != _named.str.split("_").str[0])][
        ["file_name_current_report", "file_name_current_wiki", "subject",
         "file_name_proposed", "status"]
    ]
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(
        r"""
        #### `<content>` still holding a questionnaire section code

        The protocol wants an *informative* content label from the controlled
        vocabulary; a bare `B02-04` is not one.
        """
    )
    return


@app.cell
def _(review):
    review[review.content.str.match(r"^[A-Z]\d*([-,]\d+)*$")][
        ["file_name_current_report", "file_name_proposed", "wiki_tag", "notes"]
    ]
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""#### Does `<content>` resolve against the abbreviation reference?""")
    return


@app.cell
def _(Abbreviations, review):
    def match_abbreviations(content):
        hits = [
            f"{a} = {d}"
            for a, d in zip(Abbreviations.Abbreviation, Abbreviations.Definition)
            if isinstance(a, str) and len(a) > 1 and a in content
        ]
        return " | ".join(hits)

    content_abbr = review[["content", "file_name_current_report", "file_name_proposed"]].copy()
    content_abbr["abbreviations"] = content_abbr.content.map(match_abbreviations)
    # Short all-caps content with no definition: most likely a missing abbreviation entry
    content_abbr[
        (content_abbr.abbreviations == "")
        & content_abbr.content.str.contains(r"[A-Z]{3,}")
    ].drop_duplicates("content")
    return


@app.cell(column=4, hide_code=True)
def _(mo):
    mo.md(
        r"""
        ### Collisions, splits and files that disappeared

        A proposed name must identify exactly one file. Collisions are usually
        *intended* merges carried over from the previous review ("ok to combine?"),
        but every one of them needs a PI decision before the rename happens.
        """
    )
    return


@app.cell
def _(review):
    _complete = review[~review.file_name_proposed.str.contains("<")]
    collisions = _complete[
        _complete.file_name_proposed.duplicated(keep=False)
    ].sort_values("file_name_proposed")
    collisions[["file_name_proposed", "file_name_current_report", "status", "notes"]]
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(
        r"""
        #### Old <-> current pairing

        One historical file can feed several current files (a *split*) and one
        current file can absorb several historical files (a *merge*).
        """
    )
    return


@app.cell
def _(mo, wiki):
    _pairs = (
        wiki[["DATAFILE", "HISTORIC_DATAFILE"]]
        .dropna()
        .drop_duplicates()
    )
    _pairs = _pairs[~_pairs.HISTORIC_DATAFILE.isin(["-", "nan"])]
    _split = _pairs[_pairs.HISTORIC_DATAFILE.duplicated(keep=False)]
    _merge = _pairs[_pairs.DATAFILE.duplicated(keep=False)]
    mo.ui.tabs(
        {
            f"one historic -> many current ({_split.HISTORIC_DATAFILE.nunique()})":
                _split.sort_values("HISTORIC_DATAFILE"),
            f"many historic -> one current ({_merge.DATAFILE.nunique()})":
                _merge.sort_values("DATAFILE"),
        }
    )
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(
        r"""
        #### Files in the previous review but no longer in the wiki report

        Either renamed beyond recognition by the normalised / subject+content
        matching, or genuinely withdrawn. Worth confirming.
        """
    )
    return


@app.cell
def _(dropped):
    dropped
    return


@app.cell
def _(mo, review, wiki):
    # How each row was matched back to the previous review
    mo.vstack([
        mo.md(f"**Matching to the previous review** - {wiki.DATAFILE.nunique()} current files"),
        review.review_match.value_counts().to_frame("n"),
    ])
    return


@app.cell
def _(review):
    review[review.review_match != "exact"][
        ["file_name_current_report", "file_name_proposed", "review_match", "prev_proposal", "status"]
    ]
    return


@app.cell(column=5, hide_code=True)
def _(mo):
    mo.md(
        r"""
        ### Cross-check: wiki scrape vs. wiki report

        Two independent lists of what is on the data wiki:

        * `file_name_current_wiki` - the scraped shop pages
        * `file_name_current_report` - `DATAFILE` in the report Excel

        `wiki_mismatch` says how they disagree. Neither list is automatically
        right: `only_in_wiki` is mostly the MRI and microbiome domains the report
        leaves out, `only_in_excel` is mostly GenR NEXT plus report rows that
        duplicate one wiki file under two date stamps.
        """
    )
    return


@app.cell
def _(mo, review):
    _m = review.wiki_mismatch.fillna("(agree)")
    mo.vstack([
        mo.md(f"**{len(review)}** rows: {(_m == '(agree)').sum()} agree, "
              f"{(_m != '(agree)').sum()} disagree"),
        _m.value_counts().to_frame("n"),
    ])
    return


@app.cell
def _(mo, review):
    mismatch_kind = mo.ui.dropdown(
        options=sorted(review.wiki_mismatch.dropna().unique()),
        value="typo",
        label="wiki_mismatch",
    )
    mismatch_kind
    return (mismatch_kind,)


@app.cell
def _(mismatch_kind, review):
    review[review.wiki_mismatch == mismatch_kind.value][
        ["file_name_current_wiki", "file_name_current_report", "file_name_proposed",
         "status", "notes", "wiki_path"]
    ]
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(
        r"""
        A `typo` pairing is a **candidate, not a conclusion**: two names are paired
        only when they collide once zero-padding is ignored *and* the remaining
        difference is in letters only. `Release2` vs `Release3` scores ~0.98 on
        string similarity but is a different file, so a digit difference always
        disqualifies a pair. Matching is greedy and 1:1, so one wiki file is never
        claimed by two report rows.
        """
    )
    return


@app.cell(column=6, hide_code=True)
def _(mo):
    mo.md(
        r"""
        ### Look up a single file

        Type any fragment of a file name (current, historical or proposed) to see
        the review row, the variables it holds, and the wiki's own `SOURCE` / `TAG`
        annotations - the independent evidence for the wave.
        """
    )
    return


@app.cell
def _(mo):
    search = mo.ui.text(placeholder="e.g. FFQ, GR1203, subFocus, Cordblood", full_width=True)
    search
    return (search,)


@app.cell
def _(mo, review, search, wiki):
    _q = search.value.strip()
    if not _q:
        _out = mo.md("*type something above*")
    else:
        _rows = review[
            review.file_name_current_report.str.contains(_q, case=False, regex=False)
            | review.file_name_proposed.str.contains(_q, case=False, regex=False)
            | review.file_name_old.str.contains(_q, case=False, regex=False)
        ]
        _vars = wiki[
            wiki.DATAFILE.isin(_rows.file_name_current_report)
        ][["DATAFILE", "VARIABLE_NAME", "HISTORIC_VARIABLE_NAME", "DEFINITION",
           "SOURCE", "TAG", "wiki_sheet"]]
        _out = mo.ui.tabs(
            {
                f"review ({len(_rows)})": _rows[
                    ["file_name_current_report", "file_name_current_wiki",
                     "file_name_proposed", "status", "notes", "wiki_mismatch",
                     "wiki_source", "wiki_tag", "n_variables"]
                ],
                f"variables ({len(_vars)})": _vars,
            }
        )
    _out
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""### Reference tables""")
    return


@app.cell
def _(Abbreviations, UpdateOct2025, mo, prev_review, wave_vocab):
    mo.ui.tabs(
        {
            "Abbreviations": Abbreviations,
            "Wave vocabulary": wave_vocab,
            "Previous review": prev_review,
            "Wiki update Oct 2025": UpdateOct2025,
        }
    )
    return


if __name__ == "__main__":
    app.run()
