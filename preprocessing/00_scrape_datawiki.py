# /// script
# requires-python = ">=3.13"
# dependencies = [
#     "beautifulsoup4==4.13.4",
#     "marimo>=0.26.0",
#     "pandas==3.1.1",
#     "requests==2.32.5",
# ]
# ///

import marimo

__generated_with = "0.26.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo

    import requests
    from bs4 import BeautifulSoup
    import re
    from dataclasses import dataclass, field, asdict
    from typing import Optional, ClassVar
    import pandas as pd

    from pathlib import Path
    from datetime import date, datetime

    return (
        BeautifulSoup,
        ClassVar,
        Optional,
        Path,
        asdict,
        dataclass,
        date,
        datetime,
        pd,
        re,
        requests,
    )


@app.cell
def _(Path, date):
    # ── Constants ────────────────────────────────────────────────────────────────

    ASSETS = Path(__file__).parent.parent / "assets"

    # The one output: data files only, pi / other_notes cleaned.
    # Rewritten on every run; the inspection flags stay in this notebook.
    OUTPUT_FILE = ASSETS / f"datawiki_scrape_{date.today():%Y%m%d}.csv"

    BASE_URL = "https://epi-wiki.erasmusmc.nl"
    WIKI_URL = f"{BASE_URL}/wiki/genrwiki/index.php?title=DataWiki_Generation_R"
    DOWNLOAD_PREFIX = "https://p-epi-wiki.erasmusmc.nl/wiki/data"
    SHAREPOINT_PREFIX = "https://erasmusmc.sharepoint.com"

    DM_REQUEST_VARIANTS = [
        "available on request from datamanagement",
        "available by request from datamanagement",
    ]

    VALID_COHORTS = [
        "Generation R", # "Generation R Next",
    ]

    OTHER_VALID_H2 = [
        "Biomarker", "Microbiome", "Omics",
         # "Syntaxes", "History", "Navigatiemenu", # These should not be scraped
    ]

    SKIP_PATTERNS = [
        # READMEs and Data dictionaries 
        r"^readme",
        r"^datadictionary",
        r"data[ _-]?dictionary", # Any data dictionary mentions (?)
        r"protocol",
        r"variable catalogue",
        r"background info dataset",

        # Specific issues (all lowercase!)
        r"parents oracle study cq", # Link is broken but this should be a pdf... so QC info i guess?
        r"for using 1000genome",
        r"content:", # the contents of a zip file ... 
        r"\.rdata\b",
        r"\.csv\b",


        # Deprecated or preliminary data files 
        r"please do not use this version",  
        r"^\s*preliminary data\s*$",

        # Cross ref patterns - avoid parsing files multiple times (?) 
        r"^see also\b",
        r"^go to\b",
    ]

    CROSS_REF_PATTERNS = []
    return (
        BASE_URL,
        CROSS_REF_PATTERNS,
        DM_REQUEST_VARIANTS,
        DOWNLOAD_PREFIX,
        OTHER_VALID_H2,
        OUTPUT_FILE,
        SHAREPOINT_PREFIX,
        SKIP_PATTERNS,
        VALID_COHORTS,
        WIKI_URL,
    )


@app.cell(hide_code=True)
def _(mo):
    mo.md(
        r"""
        ## 1. Records in

        Straight off the wiki - needs network access to the Erasmus MC wiki, and
        VPN if you are off site. `fetch_main_page` asserts on the response, so a
        login redirect fails loudly rather than returning an empty scrape.
        """
    )
    return


@app.cell
def _(DataRecord, GenRWikiScraper):
    raw = DataRecord.to_dataframe(GenRWikiScraper().scrape())

    print(f"scraped {len(raw)} records")
    raw
    return (raw,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(
        r"""
        ## 2. The rules

        Everything you are likely to need to edit lives in the next cell.

        **`record_type`** — not everything linked on a wiki shop page is a
        dataset. Three kinds of entry are documentation *about* data:

        | record_type | what it is |
        |---|---|
        | `qc_document`   | quality-control document (`QC_...`, `Quality Control Document ...`) |
        | `syntax_script` | SPSS/R syntax or cleaning script (`syntax ...`, `script_...`) |
        | `documentation` | codebook, cleaning log, filtering overview |
        | `no_file_name`  | the wiki paragraph names no file at all |

        Every row is written out; `record_type` is there to filter on. Patterns
        are **anchored to the start of the name** on purpose: `Child_Response_*`,
        `MRI9RESPONS_*`, `*selection*`, `*exclusionlist*`, `Zip_*` and
        `filtered_FV_ps.Robject` are all real datasets that a looser pattern
        would mislabel.

        Two things to know when editing the patterns:

        * `\b` does **not** fire before `_` (underscore is a word character), so
          anchors use explicit `[\s_]` classes.
        * For a one-off that no sensible pattern should carry, put the exact file
          name in `RECORD_TYPE_OVERRIDES` instead of bending a regex.

        **`pi`** holds names of people only, joined by `|`.

        * `NOISE` (`General`) is dropped outright, from `pi` and `other_notes` alike.
        * `PI_NOT_A_PERSON` (`TNO`, "available upon request…") moves to `other_notes`.
        * `PI_CANONICAL` fixes spellings, reported in `pi_flags` so they can be
          audited rather than trusted.

        A `no_file_name` row keeps its `wiki_path`, which already describes it -
        nothing is copied into `other_notes`.
        """
    )
    return


@app.cell
def _(re):
    # ── Which records are not data ───────────────────────────────────────────
    NOT_DATA_RULES = [
        ("qc_document", re.compile(
            r"^\s*QC[\s_\-]"                    # QC_..., QC ..., QC-document_...
            r"|^\s*QC[Dd]ocument"               # QCdocument_...
            r"|^\s*Quality\s+Control[\s_]"      # Quality Control Document ...
            r"|(?<![A-Za-z])QC[_\s]Document"    # ..._QC_Document_...
        )),
        ("syntax_script", re.compile(
            r"^\s*(syntax|script)[\s_]", re.I,
        )),
        ("documentation", re.compile(
            r"^\s*Cleaning[\s_]"                # cleaning logs
            r"|explanation"                     # "... categorization explanation"
            r"|^\s*Ranges en codes[\s_]"        # value-range codebooks
            r"|^\d{6}_OVERVIEW_",               # 202408_OVERVIEW_FILTERING_...
            re.I,
        )),
    ]

    # Exact file names that the patterns get wrong, in either direction.
    RECORD_TYPE_OVERRIDES: dict[str, str] = {
        # "Some_File_20250101": "documentation",
        # "QC_Actually_Data_20250101": "data",
    }

    # ── File-name structure (flagging only, nothing is renamed) ──────────────
    EXT = re.compile(r"\.(sav|txt|csv|xlsx|xls|dta|rdata|robject|zip|pdf|docx?)\s*$", re.I)
    PARENS = re.compile(r"\([^)]*\)")
    DATE8 = re.compile(r"(?<!\d)(\d{8})(?!\d)")
    DATE_OTHER = re.compile(r"\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{1,2}[A-Za-z]{3}\d{4}")

    NAME_CHECKS = [
        ("leading/trailing whitespace", lambda n: n != n.strip()),
        ("trailing underscore", lambda n: n.rstrip().endswith("_")),
        ("file extension in the name", lambda n: bool(EXT.search(n))),
        ("parenthetical comment in the name", lambda n: bool(PARENS.search(n))),
        ("contains spaces", lambda n: " " in n.strip()),
        ("name repeated twice",
         lambda n: len(n.split()) == 2 and n.split()[0] == n.split()[1]),
    ]

    # ── pi / other_notes ─────────────────────────────────────────────────────
    PI_SPLIT = re.compile(r"\s*(?:,|/|;|&|\||\band\b)\s*", re.I)

    # One phrasing for the three the wiki uses ("on" / "upon" / "by request")
    DM_NOTE = "available on request from datamanagement"

    # Carries no information - dropped from pi and from other_notes alike
    NOISE = {"general"}

    # Values that turn up in the pi column but are not a person - kept, but
    # moved to other_notes
    PI_NOT_A_PERSON = {
        "tno": "TNO",
        "available upon request from datamanagement": DM_NOTE,
        "available on request from datamanagement": DM_NOTE,
        "available by request from datamanagement": DM_NOTE,
    }

    # Wiki typos, corrected towards the dominant spelling in the same column
    PI_CANONICAL = {
        "manon hilligers": "Manon Hillegers",        # 5x vs 98x "Hillegers"
        "liesbeth duyts": "Liesbeth Duijts",         # 3x vs 24x "Duijts"
        "luba pardo cortes'": "Luba Pardo Cortes",   # stray apostrophe
        "sita bierma - zeinstra": "Sita Bierma-Zeinstra",
    }
    return (
        DATE8,
        DATE_OTHER,
        DM_NOTE,
        EXT,
        NAME_CHECKS,
        NOISE,
        NOT_DATA_RULES,
        PARENS,
        PI_CANONICAL,
        PI_NOT_A_PERSON,
        PI_SPLIT,
        RECORD_TYPE_OVERRIDES,
    )


@app.cell
def _(
    DATE8,
    DATE_OTHER,
    DM_NOTE,
    EXT,
    NAME_CHECKS,
    NOT_DATA_RULES,
    PARENS,
    PI_CANONICAL,
    PI_NOT_A_PERSON,
    PI_SPLIT,
    RECORD_TYPE_OVERRIDES,
    datetime,
    pd,
    raw,
    re,
):
    def classify(name) -> str:
        """record_type for one file name."""
        if not name or pd.isna(name):
            return "no_file_name"
        name = str(name)
        if name in RECORD_TYPE_OVERRIDES:
            return RECORD_TYPE_OVERRIDES[name]
        for record_type, pattern in NOT_DATA_RULES:
            if pattern.search(name):
                return record_type
        return "data"

    def _is_date(text: str, fmt: str) -> bool:
        try:
            datetime.strptime(text, fmt)
            return True
        except ValueError:
            return False

    def check_name(name) -> tuple[list[str], str]:
        """Return (problems, the YYYYMMDD date if one could be read)."""
        if not name or pd.isna(name):
            return ["no file name"], ""

        name = str(name)
        problems = [label for label, failed in NAME_CHECKS if failed(name)]
        stem = EXT.sub("", PARENS.sub("", name)).strip()

        match = DATE8.search(stem)
        if not match:
            problems.append("non-ISO date (not YYYYMMDD)" if DATE_OTHER.search(stem)
                            else "no YYYYMMDD date")
            return problems, ""

        file_date = match.group(1)
        if not _is_date(file_date, "%Y%m%d"):
            # The legacy wiki convention was DDMMYYYY - say so, rather than
            # just calling the date invalid.
            problems.append(
                f"date {file_date} is DDMMYYYY (legacy), not YYYYMMDD"
                if _is_date(file_date, "%d%m%Y")
                else f"date {file_date} is not a valid date in any known format"
            )
            return problems, ""

        if not stem.rstrip("_ ").endswith(file_date):
            problems.append("date is not the last element")
        if (n_parts := len(stem.split("_"))) != 4:
            problems.append(f"{n_parts} underscore-separated parts, expected 4")
        return problems, file_date

    def clean_pi(value) -> tuple[str, list[str], list[str]]:
        """Return (names joined by ' | ', notes to move out, flags)."""
        if not value or pd.isna(value):
            return "", [], []
        people, moved, flags = [], [], []
        for token in PI_SPLIT.split(str(value)):
            token = token.strip().strip(".,;:'\"")
            if not token:
                continue
            key = token.lower()
            if key in NOISE:
                flags.append(f"dropped from pi: {token!r}")
            elif key in PI_NOT_A_PERSON:
                moved.append(PI_NOT_A_PERSON[key])
                flags.append(f"moved out of pi: {PI_NOT_A_PERSON[key]!r}")
            else:
                if key in PI_CANONICAL:
                    flags.append(f"corrected spelling: {token!r} -> {PI_CANONICAL[key]!r}")
                    token = PI_CANONICAL[key]
                if token not in people:
                    people.append(token)
        return " | ".join(people), moved, flags

    def _trim(text: str) -> str:
        """Drop trailing separators, but keep a quote that closes an opening one.

        "Request from DM '"        -> one apostrophe, unbalanced -> strip
        "Available at '\\\\x\\y'"  -> two apostrophes, balanced  -> keep
        """
        text = text.strip().rstrip(";, \t")
        if text and text[-1] in "'\"" and text.count(text[-1]) % 2 == 1:
            text = text[:-1].rstrip(";, ")
        return text

    def clean_notes(value, moved) -> str:
        notes = []
        if value and not pd.isna(value):
            # "Request from DM" is the parser's own label - say what it means
            text = re.sub(r"^Request from DM\b[\s;'\"]*", DM_NOTE,
                          _trim(re.sub(r"\s+", " ", str(value))))
            if text:
                notes.append(text)
        notes += [note for note in moved if note not in notes]
        return "; ".join(note for note in notes if note.lower() not in NOISE)

    def analyse(row) -> dict:
        """Cleaned pi / other_notes plus the inspection flags, for one record."""
        problems, file_date = check_name(row.file_name)
        pi, moved, pi_flags = clean_pi(row.pi)
        return {
            "pi": pi,
            "other_notes": clean_notes(row.other_notes, moved),
            "record_type": classify(row.file_name),
            # NA when the name is fine, so the column reads as "problems only"
            "name_problems": "; ".join(problems) or None,
            "name_ok": not problems,
            "file_date": file_date,
            "pi_flags": "; ".join(pi_flags),
        }

    flagged = raw.assign(
        **pd.DataFrame([analyse(r) for r in raw.itertuples()], index=raw.index)
    )
    flagged
    return (flagged,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(
        r"""
        ## 3. Inspect

        These flags exist only here - they are not written to the CSV. Use them to
        decide what still needs cleaning, then extend the rules above.
        """
    )
    return


@app.cell
def _(flagged, mo):
    _data = flagged.record_type == "data"
    mo.vstack([
        mo.md(
            f"**{_data.sum()}** of **{len(flagged)}** rows are datasets; the rest "
            f"are documentation about data. **{(~flagged.name_ok & _data).sum()}** "
            f"of the datasets have a structural problem in their name."
        ),
        flagged.record_type.value_counts().to_frame("n"),
    ])
    return


@app.cell
def _(flagged, mo):
    mo.ui.tabs({
        "not data": flagged[flagged.record_type != "data"][
            ["file_name", "record_type", "wiki_path", "other_notes"]
        ],
        "data, but name is off": flagged[
            (flagged.record_type == "data") & ~flagged.name_ok
        ][["file_name", "name_problems", "data_type", "wiki_path"]],
        "pi changed": flagged[flagged.pi_flags != ""][
            ["file_name", "pi", "pi_flags", "other_notes"]
        ],
        "pi after cleaning": flagged.loc[flagged.pi != "", "pi"]
            .value_counts().to_frame("n"),
        "other_notes after cleaning": flagged.loc[flagged.other_notes != "", "other_notes"]
            .value_counts().to_frame("n"),
    })
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(
        r"""
        ## 4. Records out

        `datawiki_scrape_<today>.csv` - **every** scraped row, with the original
        columns, a cleaned `pi` / `other_notes`, and two columns to filter on:

        * `record_type` - `data`, or why the row is not a dataset
        * `name_problems` - empty when the name is fine, otherwise what is wrong

        Rewritten on every run. The remaining flags (`name_ok`, `file_date`,
        `pi_flags`) stay in this notebook.
        """
    )
    return


@app.cell
def _(DataRecord, OUTPUT_FILE, flagged):
    output = flagged[[*DataRecord.COLUMNS, "record_type", "name_problems"]]
    output.to_csv(OUTPUT_FILE, index=False)

    print(f"{len(output)} rows -> {OUTPUT_FILE}")
    output
    return (output,)


@app.cell
def _(ClassVar, Optional, asdict, dataclass, pd):
    # ── Data model ───────────────────────────────────────────────────────────────

    @dataclass
    class DataRecord:
        file_name:   str
        cohort:      str
        period:      str
        data_type:   str
        wiki_path:   str = "" 
        file_url:    Optional[str] = None
        pi:          str = ""
        other_notes: str = ""

        def append_note(self, text: str) -> None:
            # TODO: make more flexible - not only ; 
            sep = "; " if self.other_notes else ""
            self.other_notes += sep + text

        def __str__(self) -> str:
            fields = [
                ("File",          self.file_name),
                ("URL",           self.file_url or ""),
                ("PI",            self.pi),
                ("Notes",         self.other_notes),
                ("Cohort",        self.cohort),
                ("Period",        self.period),
                ("DataType",      self.data_type),
                ("DataWiki path", self.wiki_path),
            ]
            col_width = max(len(label) for label, _ in fields)
            return "\n".join(f"{label:<{col_width}}  {value}" for label, value in fields)

        # Column order for tabular output
        COLUMNS: ClassVar[list[str]] = [
            "file_name", "cohort", "period", "data_type",
            "wiki_path", "file_url", "pi", "other_notes",
        ]

        @staticmethod
        def to_dataframe(records: list["DataRecord"]) -> pd.DataFrame:
            return pd.DataFrame([asdict(r) for r in records], columns=DataRecord.COLUMNS)

    return (DataRecord,)


@app.cell
def _(
    BASE_URL,
    BeautifulSoup,
    CROSS_REF_PATTERNS,
    DM_REQUEST_VARIANTS,
    DOWNLOAD_PREFIX,
    DataRecord,
    OTHER_VALID_H2,
    Optional,
    SHAREPOINT_PREFIX,
    SKIP_PATTERNS,
    VALID_COHORTS,
    WIKI_URL,
    re,
    requests,
):
    # ── Paragraph classifier ─────────────────────────────────────────────────────

    class ParagraphClassifier:
        """Classifies a BeautifulSoup <p> element into a processing category."""

        @staticmethod
        def _text(p) -> str:
            return p.get_text(separator=" ", strip=True)

        @staticmethod
        def _lower(p) -> str:
            return ParagraphClassifier._text(p).lower()

        @staticmethod
        def is_empty(p) -> bool:
            return not ParagraphClassifier._text(p)

        @staticmethod
        def is_skip(p) -> bool:
            lower = ParagraphClassifier._lower(p)
            return any(re.search(pat, lower) for pat in SKIP_PATTERNS)

        @staticmethod
        def is_sharepoint(p) -> bool:
            return bool(p.find("a", href=lambda x: x and x.startswith(SHAREPOINT_PREFIX)))

        @staticmethod
        def is_subheading(p) -> bool:
            """Bold <p> with no download link act as a section label on nested pages."""
            has_bold = bool(p.find("b"))
            has_download = bool(p.find("a", href=lambda x: x and x.startswith(DOWNLOAD_PREFIX)))
            return has_bold and not has_download

        @staticmethod
        def is_cross_ref(p) -> bool:
            lower = ParagraphClassifier._lower(p)
            return any(re.search(pat, lower) for pat in CROSS_REF_PATTERNS)

        @staticmethod
        def is_direct_download(p) -> bool:
            return bool(p.find("a", href=lambda x: x and x.startswith(DOWNLOAD_PREFIX)))

        @staticmethod
        def is_dm_request(p) -> bool:
            lower = ParagraphClassifier._lower(p)
            return any(v in lower for v in DM_REQUEST_VARIANTS)

        @staticmethod
        def is_pi_only(p) -> bool:
            return bool(re.search(r"\bPI:\s*\w", ParagraphClassifier._text(p), re.IGNORECASE))

        @staticmethod
        def is_local_path(p) -> bool:
            return bool(re.search(r"\\\\[\w\-.]", ParagraphClassifier._text(p)))
            # return bool(re.search(r"available in ['\"]?\\\\", ParagraphClassifier._text(p), re.IGNORECASE))


    # ── Paragraph parser ─────────────────────────────────────────────────────────

    class ParagraphParser:
        """Extracts structured fields from a classified <p> element."""

        @staticmethod
        def _text(p) -> str:
            return p.get_text(separator=" ", strip=True)

        @staticmethod
        def _extract_pi(text: str) -> str:
            m = re.search(r"\bPI:\s*([^\n~;]+)", text, re.IGNORECASE)
            return m.group(1).strip().rstrip(".,") if m else ""

        @staticmethod
        def _strip_pi(text: str) -> str:
            return re.sub(r",?\s*\bPI:\s*[^\n~;]+", "", text,
                          flags=re.IGNORECASE).strip().strip(".,: ")

        @staticmethod
        def _split_basket(raw: str) -> tuple[str, str]:
            """Split on 'Add this file to your basket' everything after is either PIs or other notes"""
            try:
                name, notes = raw.split("Add this file to your basket")
            except ValueError:
                name, notes = raw, ""
            return name.strip(), notes.strip()

        @staticmethod
        def _find_dm_trigger(lower_text: str) -> tuple[int, str]:
            for variant in DM_REQUEST_VARIANTS:
                idx = lower_text.find(variant)
                if idx != -1:
                    return idx, variant
            return -1, ""


        def parse_direct_download(self, p) -> tuple[str, str, str, Optional[str]]:
            """Returns (file_name, pi, other_notes, url)."""
            raw = self._text(p)

            url = p.find("a", href=lambda x: x and x.startswith(DOWNLOAD_PREFIX))["href"]

            # TMP: catch incorrect urls?
            # "https://epi-wiki.erasmusmc.nl/wiki/data"
            # ... only one, ask dm to fix it 

            name, notes = self._split_basket(raw)

            pi = self._extract_pi(notes)
            notes = self._strip_pi(notes)

            return name, pi, notes, url

        def parse_dm_request(self, p) -> tuple[str, str, str]:
            """Returns (file_name, pi, other_notes)."""
            raw = self._text(p)
            idx, trigger = self._find_dm_trigger(raw.lower())

            # Extract PI from wherever it appears
            pre = raw[:idx]
            post = raw[idx + len(trigger):]

            pi = (self._extract_pi(pre) or self._extract_pi(post))

            name  = self._strip_pi(pre)
            notes = self._strip_pi(post)

            # Fallback: grab filename from <b> or <a> if still empty
            # if not name:
            #     tag  = p.find("b") or p.find("a")
            #     name = tag.get_text(strip=True) if tag else ""
            notes = f'Request from DM {notes}'

            return name, pi, notes

        def parse_pi_only(self, p) -> tuple[str, str]:
            """Returns (file_name, pi). Notes are empty for PI-only paragraphs."""
            raw = self._text(p)
            match = re.search(r"\bPI:\s*", raw, re.IGNORECASE)
            name = raw[:match.start()].strip().rstrip(",. ")
            return name, self._extract_pi(raw)

        def parse_local_path(self, p) -> tuple[str, str, str]:
            """Returns (file_name, pi, other_notes) for paragraphs containing a UNC network path."""
            raw = self._text(p)

            quotes = "'\"\u2018\u2019\u201c\u201d"

            # Find where the UNC path starts
            # Match an optionally-quoted local path
            path_match = re.search(rf"[{quotes}]?(\\\\[^{quotes}]+?)[{quotes}]?(?=\s|$)", raw)
            if not path_match:
                return raw, "", ""

            path = path_match.group(1).strip()

            pre = raw[:path_match.start()] # everything before the (optional) opening quote
            suffix = raw[path_match.end():].strip() # trailing text, e.g. "(due to filesize)"

            # Remove the lead-in phrase ("available in", "available at", "use file", etc.)
            pre = re.sub(rf",?\s*(available in|available at|use file)\s*[{quotes}]?\s*$",
                     "", pre, flags=re.IGNORECASE).strip()

            # Extract PI from pre if present, then strip it to get the filename
            pi = self._extract_pi(pre) or self._extract_pi(suffix)
            name = self._strip_pi(pre).rstrip(f",. {quotes}(")

            suffix_clean = self._strip_pi(suffix)
    
            # Clean up the note: keep full path including closing ) if present
            other_notes = f"Available at '{path}' {suffix_clean}"
    
            return name, pi, other_notes


    # ── Page scraper ─────────────────────────────────────────────────────────────

    class NestedPageScraper:
        """Scrapes a single nested wiki page and returns a list of DataRecords."""

        def __init__(self, session: requests.Session):
            self.session    = session
            self.classifier = ParagraphClassifier()
            self.parser     = ParagraphParser()


        def scrape(self, page_url: str, context: dict) -> list[DataRecord]:
            response = self.session.get(f"{BASE_URL}/{page_url}", timeout=30)
            soup = BeautifulSoup(response.content, "html.parser")

            records: list[DataRecord] = []
            last_record: Optional[DataRecord] = None

            # Path segments fixed from the main page: cohort > period > link_label
            base_path = context["wiki_path"] # already built by GenRWikiScraper
            current_label = "" # updated by bold <p> subheadings

            def current_path() -> str:
                return " > ".join(s for s in [base_path, current_label] if s)

            for element in soup.find_all(["p"]):

                p = element
                clf = self.classifier

                if clf.is_empty(p) or clf.is_skip(p) or clf.is_sharepoint(p):
                    continue

                # Bold subheadings are added to the path - they are metadata labels 
                if clf.is_subheading(p):
                    current_label = p.get_text(strip=True)
                    continue

                if clf.is_cross_ref(p):
                    if last_record is not None:
                        last_record.append_note(p.get_text(separator=" ", strip=True))
                    continue

                local_context = {
                    **context,
                    # "data_type": current_label or context["data_type"],
                    "wiki_path": current_path(),
                }
                record = self._parse_paragraph(p, local_context)

                if record is not None:
                    records.append(record)
                    last_record = record
                else:
                    print(f"Problem: ~{p.get_text(separator=' ', strip=True)}~")
                    print(f"  wiki_path: {current_path()}")
                    print("-" * 50)

            return records

        def _parse_paragraph(self, p, context: dict) -> Optional[DataRecord]:
            clf = self.classifier
            par = self.parser

            if clf.is_direct_download(p):
                name, pi, notes, url = par.parse_direct_download(p)
                return DataRecord(**context, 
                                  file_name=name, file_url=url, pi=pi, other_notes=notes)

            if clf.is_dm_request(p):
                name, pi, notes = par.parse_dm_request(p)
                return DataRecord(**context, 
                                  file_name=name, pi=pi, other_notes=notes)
    
            if clf.is_local_path(p):
                name, pi, notes = par.parse_local_path(p)
                return DataRecord(**context, file_name=name, pi=pi, other_notes=notes)
    
            if clf.is_pi_only(p):
                name, pi = par.parse_pi_only(p)
                return DataRecord(**context, file_name=name, pi=pi)


            return None


    # ── Main wiki scraper ─────────────────────────────────────────────────────────

    class GenRWikiScraper:
        """
        Top-level scraper. 
        Parses the Generation R data wiki and returns all discovered DataRecords.
        """

        def __init__(self):
            self.session        = requests.Session()
            self.nested_scraper = NestedPageScraper(self.session)
            self.parser         = ParagraphParser()
            self.records:  list[DataRecord] = []

        def fetch_main_page(self) -> BeautifulSoup:
            response = self.session.get(WIKI_URL, timeout=30)
            assert response.status_code == 200, f"Request failed: {response.status_code}"
            assert "DataWiki" in response.text or "Generation R" in response.text, \
                "Got redirected to login or wrong page — check network/authentication"
            return BeautifulSoup(response.content, "html.parser")

        def scrape(self) -> list[DataRecord]:
            soup  = self.fetch_main_page()
            links = soup.find_all("a", href=lambda x: x and x.startswith(
                ("/wiki/genrwiki/index.php", DOWNLOAD_PREFIX)))

            for link in links:
                self._process_link(link)

            return self.records

        def _build_context(self, link) -> Optional[dict]:
            """
            Extract cohort/period/data_type from headings placed above each link or file name.
            Pre-build wiki_path as: cohort > period > data_type (main page information)
            For nested pages, the NestedPageScraper appends > link_label > bold_subheading.
            """
            h2 = link.find_previous("h2")
            cohort = h2.get_text(strip=True) if h2 else ""

            # ── Special sections: Biomarker / Microbiome / Omics ─────────────────
            if cohort in OTHER_VALID_H2:

                link_text = link.get_text(strip=True)   # e.g. "Generation R Child Biomarker"

                if "Next" in link_text:
                    return None  # not yet handled

                # cohort is "Generation R", data_type comes from the h2 section label
                wiki_path = cohort  # e.g. "Biomarker" — nested scraper will append > link_label

                return {"cohort": "Generation R", "period": "",
                        "data_type": cohort,  # "Biomarker" / "Microbiome" / "Omics"
                        "wiki_path": wiki_path}

            elif cohort not in VALID_COHORTS:
                return None   # Generation R Next etc. not yet handled

            h3 = link.find_previous("h3")
            period = h3.get_text(strip=True) if h3 else ""

            # data_type = nearest preceding bold <p> on the main page
            data_type = ""
            for candidate in link.find_all_previous(["p", "h3"]):
                # Stop if we've hit the h3 boundary
                if candidate.name == "h3":
                    break
                if ParagraphClassifier.is_subheading(candidate):
                    data_type = candidate.get_text(strip=True)
                    break

            wiki_path = " > ".join(s for s in [cohort, period, data_type] if s)

            return {"cohort": cohort, "period": period,
                    "data_type": data_type, "wiki_path": wiki_path}

        def _process_link(self, link) -> None:
            page_url = link["href"]
            context  = self._build_context(link)
            if context is None:
                return

            # ── Direct download on the main page ──────────────────────────────

            if page_url.startswith(DOWNLOAD_PREFIX):
                    parent_text = link.find_parent("p").get_text() if link.find_parent("p") else ""
                    name, notes = ParagraphParser()._split_basket(parent_text)
                    record = DataRecord(
                        **context,
                        file_name = name,
                        file_url = page_url,
                        pi = self.parser._extract_pi(notes),
                        other_notes= self.parser._strip_pi(notes),
                    )
                    self.records.append(record)


            # ── Nested page ───────────────────────────────────────────────────
            # Append the link label to the path before handing off to the nested scraper
            else:
                link_label = link.get_text(strip=True)
                nested_context = {
                    **context,
                    "wiki_path": " > ".join(s for s in [context["wiki_path"], link_label] if s),
                }
                self.records.extend(self.nested_scraper.scrape(page_url, nested_context))

    return (GenRWikiScraper,)


if __name__ == "__main__":
    app.run()
