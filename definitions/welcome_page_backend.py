"""Welcome-page timeline: one rounded pill per protocol <wave>.

Data: assets/welcome_timeline.csv, built by preprocessing/build_timeline.py.

The pills are drawn as horizontal `go.Bar` traces rather than shapes, because plotly
shapes emit no hover or click events and this plot has to be clickable. Bar corner
radius (plotly >= 5.19) gives the rounded-pill look.

Pill geometry:
  * width  = the inter-quartile range of the wave's age variable, so the pill shows
             where the middle half of the cohort actually was measured
  * widened to MIN_PILL_SPAN when the IQR is too narrow to click
  * where no age variable was found (`age_known == False`) the pill is a flat one year
    around the age the wave code implies, and is drawn **without an outline** so it is
    never read as a measured span. The legend calls these "age not found".

Wave names are drawn as layout annotations, not as bar `text`: the range slider at the
bottom renders a miniature of every trace, text included, which made it unreadable.
Annotations live in the layout, so they appear in the main plot only.
"""
from __future__ import annotations

import re
import textwrap
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

HERE = Path(__file__).resolve().parent.parent
TIMELINE_CSV = HERE / "assets" / "welcome_timeline.csv"

# ---------------------------------------------------------------------------
# palette - anchored on the three subject colours already used across the app
# (definitions/terms_and_styles.py: mother / father / child dark shades)
# ---------------------------------------------------------------------------
SUBJECT_COLORS: dict[str, str] = {
    "Child": "#F5C242",            # child-darkshade
    "Mother": "#A32219",           # mother-darkshade
    "Partner": "#5B9F84",          # father-darkshade
    "Teacher": "#7B5EA7",
    "Family": "#2c3c94",           # genr-blue
}
SUBJECT_ORDER = list(SUBJECT_COLORS)

# what a pill is labelled with: the kind of data in plain words, plus the wave's time
# element ("Quest 24mo", "Visit 06yr"). The full protocol code (qum13yr1,
# subFocus-nsc14mo, ...) is in the hover and in the detail panel instead.
#
# The time element is taken from the wave code rather than recomputed from med_age: the
# code already encodes the median age under the protocol's 0.6 rounding rule, so reading
# it off the name is what keeps the pill and the hover from disagreeing.
TIME_ELEMENT = re.compile(
    r"^(?:sub[A-Za-z0-9]+-)?[a-z]{2,3}(Intake|Birth|Preg|\d{2}(?:wg|mo|yr))\d*$")
TYPE_LABEL = {
    "Questionnaire": "Quest",
    "Interview": "Interview",
    "Visit": "Visit",                   # reporter 'h' overrides this to "Home visit"
    "Blood": "Blood",
    "Urine": "Urine",
    "Saliva": "Saliva",
    "NasalSwab": "Nasal swab",
    "Hair": "Hair",
    "Faeces": "Faeces",
    "Sperm": "Sperm",
    "ExternalRecord": "Record",
    "Recording": "Recording",
    "ZipCode": "Zip code",
    "Genotype": "Genotype",             # not plotted - carries no time element
}

# pills are coloured by the wave's <reporter> letter and nothing else
REPORTER_LABEL = {
    "mother": "Mother",     # m
    "partner": "Partner",   # p
    "child": "Child",       # c
    "teacher": "Teacher",   # t
    "home": "Family",       # h - a home visit, so not attributable to one reporter
}

# top to bottom on the y axis
DATA_GROUPS = ["Questionnaires & interviews", "Centre visits", "Home visits",
               "Biological samples & molecular data", "Records"]

PERIODS = [
    {"name": "Pregnancy", "start": -0.80, "end": 0.0},
    {"name": "Infancy", "start": 0.0, "end": 1.5},
    {"name": "Preschool", "start": 1.5, "end": 4.0},
    {"name": "Childhood", "start": 4.0, "end": 11.0},
    {"name": "Adolescence", "start": 11.0, "end": 18.0},
    {"name": "Young adulthood", "start": 18.0, "end": 23.0},
]
BAND_FILL = "rgba(132,168,204,0.16)"   # one colour for every period band
BAND_GAP = 0.07                        # years of white space between bands

AXIS_MIN, AXIS_MAX = -1.15, 23.0
# age 0 reads as "Birth"; the axis is repeated along the top of the plot
TICKVALS = [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22]
TICKTEXT = ["Birth"] + [str(v) for v in TICKVALS[1:]]

LANE_H = 1.0            # vertical distance between lanes within a group
GROUP_GAP = 0.8         # extra space between data groups
LABEL_PAD = 0.12        # years of clearance between two pills sharing a lane
LABEL_SIZE = 13         # wave-name annotations, drawn bold
# data-group names are wrapped to this many characters so the left margin can be
# narrow; 14 is the floor, set by the unbreakable word "Questionnaires"
GROUP_LABEL_WIDTH = 14
# A label is centred on its pill and can be much wider than it, so lanes are packed on
# whichever is wider - the pill or its label. That is what pushes a crowded stretch onto
# extra lanes ("jitters" the y positions) instead of letting the names collide.
# ~0.27 years per character at LABEL_SIZE bold, for a ~670px plot over ~24 years.
LABEL_CHAR_Y = 0.27


def _wrap(text: str, width: int = GROUP_LABEL_WIDTH) -> str:
    """Wrap a data-group name over several lines so the left margin can be narrow."""
    return "<br>".join(textwrap.wrap(text, width=width)) or text


def _hex_to_rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


def load_timeline(path: Path | str = TIMELINE_CSV) -> pd.DataFrame:
    """Read welcome_timeline.csv and lay the waves out in lanes."""
    df = pd.read_csv(path)
    df["sub_study"] = df["sub_study"].fillna("")
    # colour key: the wave's reporter letter, nothing else
    df["information_about"] = (df["reporter"].map(REPORTER_LABEL)
                               .fillna("Child").astype(str))
    # plain-words pill label; a visit done at home is a "Home visit"
    kind = df["data_type"].map(TYPE_LABEL).fillna(df["data_type"]).astype(str)
    kind[(df["data_type"] == "Visit") & (df["reporter"] == "home")] = "Home visit"
    when = df["name"].str.extract(TIME_ELEMENT, expand=False).fillna("")
    df["label"] = (kind + " " + when).str.strip()
    df["is_subsample"] = df["sub_study"] != ""
    df["has_files"] = df["file_count"] > 0

    # the genotyping platform waves carry no time element at all and are left off the
    # timeline entirely - there is no honest position for them on an age axis.
    df = df[df["pill_start"].notna()].copy()
    df["no_time"] = False

    return _assign_lanes(df)


def _assign_lanes(df: pd.DataFrame) -> pd.DataFrame:
    """Greedy interval packing: within a data group, overlapping pills get own lanes.

    Packing uses the wider of the pill and its centred label, so names never collide.
    """
    # the span each wave needs for itself: its pill, or its label if that is wider
    centre = (df["pill_start"] + df["pill_end"]) / 2
    half = pd.concat([(df["pill_end"] - df["pill_start"]) / 2,
                      df["label"].str.len() * LABEL_CHAR_Y / 2], axis=1).max(axis=1)
    df["slot_start"], df["slot_end"] = centre - half, centre + half
    # greedy packing needs the rows in order of the key it packs on
    df = df.sort_values(["data_group", "slot_start", "name"]).reset_index(drop=True)

    lane = pd.Series(0, index=df.index, dtype=int)
    for group in DATA_GROUPS:
        rows = df.index[df.data_group == group]
        lane_ends: list[float] = []
        for i in rows:
            start, end = df.at[i, "slot_start"], df.at[i, "slot_end"]
            for ln, last_end in enumerate(lane_ends):
                if start >= last_end + LABEL_PAD:
                    lane[i] = ln
                    lane_ends[ln] = end
                    break
            else:
                lane[i] = len(lane_ends)
                lane_ends.append(end)
    df["lane"] = lane

    # stack the groups top-to-bottom into one continuous y coordinate
    y0, bands, ticks = 0.0, [], []
    for group in DATA_GROUPS:
        m = df.data_group == group
        n_lanes = int(df.loc[m, "lane"].max()) + 1 if m.any() else 1
        df.loc[m, "y"] = y0 + df.loc[m, "lane"] * LANE_H
        bands.append((group, y0 - LANE_H / 2, y0 + (n_lanes - 0.5) * LANE_H))
        ticks.append((group, y0 + (n_lanes - 1) * LANE_H / 2))
        y0 += n_lanes * LANE_H + GROUP_GAP

    df.attrs["bands"] = bands
    df.attrs["ticks"] = ticks
    df.attrs["y_max"] = y0
    return df


# the pill shows the plain-words label, so the hover leads with the protocol code
HOVER = (
    "<b>%{customdata[0]}</b><br>"
    "%{customdata[1]} · %{customdata[2]}<br>"
    "Median age (IQR): %{customdata[3]}<br>"
    "Range: %{customdata[6]}<br>"
    "%{customdata[4]} · %{customdata[5]}"
    "<extra></extra>"
)


def _fmt_age(med, q1, q3, no_time: bool) -> str:
    if no_time or pd.isna(med):
        return "no age recorded"
    if pd.isna(q1) or pd.isna(q3):
        return f"~{med:.1f} years — age not found"
    return f"{med:.1f} years ({q1:.1f}–{q3:.1f})"


def _fmt_range(lo, hi, no_time: bool) -> str:
    if no_time or pd.isna(lo) or pd.isna(hi):
        return "—"
    return f"{lo:.1f} – {hi:.1f} years" if hi > lo else f"{lo:.1f} years"


def make_timeline(df: pd.DataFrame | None = None) -> go.Figure:
    """Build the welcome-page timeline figure."""
    if df is None:
        df = load_timeline()

    fig = go.Figure()
    y_max = df.attrs["y_max"]

    # --- period bands, behind everything ----------------------------------
    # Drawn as a vertical bar trace rather than with add_vrect: a shape would not show
    # up in the range slider at the bottom, and a trace does. Added first so the pills
    # (later bar traces) render on top of it.
    band_bottom, band_top = -LANE_H, y_max - GROUP_GAP + LANE_H / 2
    fig.add_trace(go.Bar(
        name="periods",
        orientation="v",
        x=[(p["start"] + p["end"]) / 2 for p in PERIODS],
        width=[p["end"] - p["start"] - 2 * BAND_GAP for p in PERIODS],
        base=band_bottom,
        y=[band_top - band_bottom] * len(PERIODS),
        marker=dict(color=BAND_FILL, line=dict(width=0)),
        hoverinfo="skip", showlegend=False,
    ))
    for p in PERIODS:                       # tag centred over its own band
        fig.add_annotation(
            x=(p["start"] + p["end"]) / 2, y=1.0,
            xref="x", yref="paper", yanchor="bottom", xanchor="center",
            yshift=20,                      # clear of the top copy of the age axis
            text=p["name"], showarrow=False,
            font=dict(size=11, color="rgba(44,60,148,0.70)"),
        )
    # plotly only renders an overlaying axis that a trace is bound to
    fig.add_trace(go.Scatter(
        x=[AXIS_MIN], y=[band_bottom], xaxis="x2",
        mode="markers", marker=dict(opacity=0),
        hoverinfo="skip", showlegend=False,
    ))
    fig.add_vline(x=0, line=dict(color="rgba(44,60,148,0.35)", width=1, dash="dot"))

    # --- one bar trace per 'Information about' category --------------------
    for subject in SUBJECT_ORDER:
        sub = df[df.information_about == subject]
        if sub.empty:
            continue
        color = SUBJECT_COLORS[subject]
        custom = [
            [r.name_, r.label, subject,
             _fmt_age(r.med_age, r.q1_age, r.q3_age, r.no_time),
             f"{r.file_count} file{'s' if r.file_count != 1 else ''}",
             r.sub_study if r.is_subsample else "full cohort",
             _fmt_range(r.min_age, r.max_age, r.no_time)]
            for r in sub.rename(columns={"name": "name_"}).itertuples()
        ]
        fig.add_trace(go.Bar(
            name=subject,
            orientation="h",
            base=sub.pill_start,
            x=sub.pill_end - sub.pill_start,
            y=sub.y,
            width=0.68,
            cliponaxis=False,
            marker=dict(
                color=[_hex_to_rgba(color, 0.45 if hf else 0.10) for hf in sub.has_files],
                cornerradius="48%",
                line=dict(
                    # no outline at all where the age could not be established
                    width=[1.1 if k else 0 for k in sub.age_known],
                    color=color,
                ),
                pattern=dict(
                    shape=["/" if s else "" for s in sub.is_subsample],
                    solidity=0.25, size=5, fgcolor=color,
                ),
            ),
            customdata=custom,
            hovertemplate=HOVER,
            hoverlabel=dict(bgcolor="#1f2937", font=dict(color="white", size=12)),
        ))

    # --- pill labels, as annotations so the range slider stays clean -------
    for r in df.itertuples():
        fig.add_annotation(
            x=(r.pill_start + r.pill_end) / 2, y=r.y,
            text=f"<b>{r.label}</b>", showarrow=False,
            xanchor="center", yanchor="middle",
            font=dict(size=LABEL_SIZE, color="#1b1b1b"),
            captureevents=False,
        )

    # --- group separators + labels -----------------------------------------
    for _, lo, hi in df.attrs["bands"]:
        fig.add_hline(y=hi + GROUP_GAP / 2,
                      line=dict(color="rgba(0,0,0,0.08)", width=1))

    tick_names, tick_pos = zip(*[(_wrap(n), y) for n, y in df.attrs["ticks"]])

    fig.update_layout(
        barmode="overlay",
        bargap=0,
        plot_bgcolor="white",
        paper_bgcolor="white",
        height=max(620, int(y_max * 27)),
        margin=dict(l=96, r=16, t=62, b=56),
        dragmode="zoom",
        clickmode="event",
        hovermode="closest",
        showlegend=False,   # the welcome page renders its own HTML legend strip
        xaxis=dict(
            title=dict(text="<b>Age of child (years)</b>", font=dict(size=13)),
            range=[AXIS_MIN, AXIS_MAX],
            fixedrange=False,
            zeroline=False,
            showgrid=True, gridcolor="rgba(0,0,0,0.05)",
            tickmode="array",
            tickvals=TICKVALS, ticktext=TICKTEXT,
            rangeslider=dict(visible=True, thickness=0.07,
                             bgcolor="rgba(132,168,204,0.12)"),
        ),
        # the plot is tall, so the same scale is repeated along the top
        xaxis2=dict(
            overlaying="x", side="top", matches="x", anchor="y",
            range=[AXIS_MIN, AXIS_MAX],
            showgrid=False, zeroline=False,
            tickmode="array",
            tickvals=TICKVALS, ticktext=TICKTEXT,
        ),
        yaxis=dict(
            autorange="reversed",
            fixedrange=True,
            showgrid=False, zeroline=False,
            tickmode="array",
            tickvals=list(tick_pos), ticktext=list(tick_names),
            tickfont=dict(size=11, color="#4b5563"),
        ),
    )
    return fig


def wave_detail(df: pd.DataFrame, wave: str) -> dict | None:
    """Everything the side panel needs for one wave."""
    row = df[df.name == wave]
    if row.empty:
        return None
    r = row.iloc[0]
    files = [f for f in str(r.files).split("; ") if f]
    # <subject>_<content>_<wave>_<date> -> the content term, e.g. BrainMRI.
    # Files whose <content> is still a placeholder are grouped under one label.
    contents: dict[str, int] = {}
    for f in files:
        parts = f.split("_")
        content = parts[1] if len(parts) > 2 else f
        if content.startswith("<"):
            content = "(content not yet assigned)"
        contents[content] = contents.get(content, 0) + 1

    return {
        "name": str(r["name"]),
        "label": str(r.label),
        "data_group": str(r.data_group),
        "information_about": str(r.information_about),
        "period_block": str(r.period_block or ""),
        "cohort": f"{r.sub_study} sub-study" if r.is_subsample else "Full cohort",
        "age": _fmt_age(r.med_age, r.q1_age, r.q3_age, r.no_time),
        "age_range": _fmt_range(r.min_age, r.max_age, r.no_time),
        "age_source": str(r.age_source),
        "age_variables": str(r.age_variables or "—"),
        "in_protocol": bool(r.in_protocol),
        "file_count": int(r.file_count),
        "files": sorted(files),
        "contents": sorted(contents.items(), key=lambda kv: (-kv[1], kv[0])),
    }
