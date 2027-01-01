"""Staying-power figures as plain SVG (standard library only, no new dependency).

Inputs: the saved query outputs in docs/analysis/staying-power/results/ and, for the one per-run
scatter
(Netflix fields only, at most 5 labels), data/staying-power/runs.tsv.
Output: docs/analysis/staying-power/figures/*.svg.

    uv run python -m analysis.staying_power_figures
Numbers only: titles state what is plotted, never what it means.
"""

from __future__ import annotations

import math
import sys
from html import escape
from pathlib import Path

from analysis.staying_power import OUT_DIR, ROOT, read_tsv
from analysis.staying_power_check import METRICS, _val, load_runs

FIG_DIR = ROOT / "docs" / "analysis" / "staying-power" / "figures"
LISTS = ["Films (English)", "Films (Non-English)", "TV (English)", "TV (Non-English)"]

# Reference palette (dataviz skill, references/palette.md): light surface, text inks, blue.
# LIGHT draws the published figures. DARK draws the dashboard's copies (--dashboard): no
# background box, so they sit on Streamlit's dark background (#171614, theme.backgroundColor
# default for base "dark" in Streamlit 1.67.0), lighter inks and blues, and no source line (the
# page gives a plain caption instead). The diverging poles keep white cell text at 4.5:1 or more.
LIGHT = {
    "SURFACE": "#ffffff", "BOX": "#ffffff", "INK": "#191919", "INK2": "#666666",
    "GRID": "#e3e3e3", "BLUE": "#257de0", "BLUE_DARK": "#1757ac", "RED": "#ec4647",
    "MID": "#efefef", "DIV_POS": "#1757ac", "DIV_NEG": "#ec4647", "STRONG_INK": "#ffffff",
    "SOURCES": True,
}  # fmt: skip
DARK = {
    "SURFACE": "#171614", "BOX": None, "INK": "#fafafa", "INK2": "#b4b2ad",
    "GRID": "#3a3935", "BLUE": "#3b7fd4", "BLUE_DARK": "#9cc6f7", "RED": "#f06b6b",
    "MID": "#3a3935", "DIV_POS": "#2f6fc4", "DIV_NEG": "#c94545", "STRONG_INK": "#ffffff",
    "SOURCES": False,
}  # fmt: skip
SURFACE = BOX = INK = INK2 = GRID = BLUE = BLUE_DARK = RED = MID = DIV_POS = DIV_NEG = ""
STRONG_INK = ""
SOURCES = True


def use(theme: dict) -> None:
    globals().update(theme)


use(LIGHT)
FONT = "font-family='system-ui, -apple-system, Segoe UI, sans-serif'"

METRIC_LABEL = {
    "week_one_hours": "First-charted-week hours",
    "weeks_charted": "Weeks charted",
    "half_life_weeks": "Half-life",
    "peak_hours": "Peak hours",
    "total_hours": "Total hours",
    "country_reach": "Country reach",
    "week_one_views": "First-charted-week views",
}


def saved(name: str) -> list[dict]:
    cols, rows = read_tsv(OUT_DIR / f"{name}.txt")
    return [dict(zip(cols, map(_val, r), strict=True)) for r in rows]


def text(x, y, s, size=12, fill=None, anchor="start", weight="normal", extra=""):
    fill = INK if fill is None else fill
    return (
        f"<text x='{x:.1f}' y='{y:.1f}' font-size='{size}' fill='{fill}' "
        f"text-anchor='{anchor}' font-weight='{weight}' {FONT} {extra}>{escape(str(s))}</text>"
    )


def line(x1, y1, x2, y2, stroke=None, extra=""):
    stroke = GRID if stroke is None else stroke
    return (
        f"<line x1='{x1:.1f}' y1='{y1:.1f}' x2='{x2:.1f}' y2='{y2:.1f}' stroke='{stroke}' {extra}/>"
    )


def svg(w, h, body, title, desc):
    return (
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}' "
        f"viewBox='0 0 {w} {h}' role='img'>\n<title>{escape(title)}</title>\n"
        f"<desc>{escape(desc)}</desc>\n"
        + (f"<rect width='{w}' height='{h}' fill='{BOX}'/>\n" if BOX else "")
        + "\n".join(body)
        + "\n</svg>\n"
    )


def millions(v: float) -> str:
    return f"{v / 1e6:.1f}M" if v < 1e8 else f"{v / 1e6:.0f}M"


# --- Figure 1: per-run scatter --------------------------------------------------------------
def fig_scatter() -> str:
    runs = [r for r in load_runs() if not r["censored"] and not r["merged_work"]]
    # Label rule (plan): the 5 included runs with the most weeks charted; ties by first-charted-week
    # hours (descending), then title.
    labelled = sorted(
        runs, key=lambda r: (-r["weeks_charted"], -r["week_one_hours"], r["show_title"])
    )
    labelled = {(r["title_key"], r["season_key"]) for r in labelled[:5]}
    xs = [math.log10(r["week_one_hours"]) for r in runs]
    x0, x1 = math.floor(min(xs) * 2) / 2, math.ceil(max(xs) * 2) / 2
    y1 = max(r["weeks_charted"] for r in runs)
    pw, ph, ml, mt, gap = 400, 260, 56, 84, 50
    W, H = ml + 2 * pw + gap + 20, mt + 2 * ph + gap + 50
    body = [
        text(
            ml, 26, "First-charted-week hours vs weeks charted, one dot per run", 16, weight="600"
        ),
        text(
            ml,
            46,
            "Included runs (not censored, not merged-work titles). "
            "First-charted-week hours, log scale. Dots 35% opaque: darker = overlap.",
            12,
            INK2,
        ),
    ]
    for i, lst in enumerate(LISTS):
        ox = ml + (i % 2) * (pw + gap)
        oy = mt + (i // 2) * (ph + gap)

        def px(v, ox=ox):
            return ox + (math.log10(v) - x0) / (x1 - x0) * pw

        def py(v, oy=oy):
            return oy + ph - v / y1 * ph

        sub = [r for r in runs if r["list"] == lst]
        body.append(text(ox, oy - 8, f"{lst}  (n = {len(sub)})", 13, weight="600"))
        for k in range(0, y1 + 1, 5):
            body.append(line(ox, py(k), ox + pw, py(k)))
            body.append(text(ox - 6, py(k) + 4, k, 10, INK2, "end"))
        e = math.ceil(x0)
        while e <= x1:
            body.append(line(px(10**e), oy, px(10**e), oy + ph))
            body.append(text(px(10**e), oy + ph + 14, millions(10**e), 10, INK2, "middle"))
            e += 1
        # One styled group, bare circles: keeps the file under the 500 KB commit-hook limit
        # (per-dot tooltips made it 602 KB). Per-run values are in data/staying-power/runs.tsv.
        body.append(f"<g fill='{BLUE}' fill-opacity='0.35'>")
        for r in sub:
            body.append(
                f"<circle cx='{px(r['week_one_hours']):.1f}' "
                f"cy='{py(r['weeks_charted']):.1f}' r='3'/>"
            )
        body.append("</g>")
        used: list[float] = []  # label baselines already placed in this panel
        marked = [r for r in sub if (r["title_key"], r["season_key"]) in labelled]
        for r in sorted(marked, key=lambda r: -r["weeks_charted"]):
            cx, cy = px(r["week_one_hours"]), py(r["weeks_charted"])
            body.append(
                f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='5' fill='none' "
                f"stroke='{INK}' stroke-width='1.5'/>"
            )
            anchor = "end" if cx > ox + pw * 0.6 else "start"
            dx = -8 if anchor == "end" else 8
            ly = cy + 4
            while any(abs(ly - u) < 13 for u in used):
                ly += 13  # stack labels that would overlap, downwards
            used.append(ly)
            if ly != cy + 4:
                body.append(line(cx + dx / 2, cy, cx + dx, ly - 4, INK2))
            body.append(
                text(
                    cx + dx,
                    ly,
                    f"{r['show_title']} ({r['weeks_charted']})",
                    11,
                    INK,
                    anchor,
                )
            )
        body.append(
            text(
                ox + pw / 2,
                oy + ph + 30,
                "First-charted-week hours (log scale)",
                11,
                INK2,
                "middle",
            )
        )
        body.append(
            text(
                ox - 40,
                oy + ph / 2,
                "Weeks charted",
                11,
                INK2,
                "middle",
                extra=f"transform='rotate(-90 {ox - 40} {oy + ph / 2})'",
            )
        )
    if SOURCES:
        body.append(
            text(
                ml,
                H - 10,
                "Labels: the 5 included runs with the most weeks charted (ties: more "
                "first-charted-week hours, then title), weeks in brackets. "
                "Source: data/staying-power/runs.tsv.",
                10,
                INK2,
            )
        )
    return svg(
        W,
        H,
        body,
        "Figure 1: first-charted-week hours vs weeks charted",
        "Scatter per Netflix list of every included run.",
    )


# --- Figure 2: binned medians ---------------------------------------------------------------
def fig_bins() -> str:
    rows = saved("q05_q1_bins")
    pw, ph, ml, mt, gap = 400, 200, 56, 70, 60
    W, H = ml + 2 * pw + gap + 20, mt + 2 * ph + gap + 70
    y1 = max(r["weeks_q3"] for r in rows) + 1
    body = [
        text(ml, 26, "Weeks charted by quintile of first-charted-week hours", 16, weight="600"),
        text(
            ml,
            46,
            "Dot: median weeks charted. Bar: 25th to 75th percentile. "
            "Bin 1 = lowest first-charted-week hours. Included runs.",
            12,
            INK2,
        ),
    ]
    for i, lst in enumerate(LISTS):
        ox = ml + (i % 2) * (pw + gap)
        oy = mt + (i // 2) * (ph + gap)
        sub = [r for r in rows if r["list"] == lst]
        body.append(text(ox, oy - 8, lst, 13, weight="600"))

        def py(v, oy=oy):
            return oy + ph - v / y1 * ph

        for k in range(0, int(y1) + 1):
            body.append(line(ox, py(k), ox + pw, py(k)))
            body.append(text(ox - 6, py(k) + 4, k, 10, INK2, "end"))
        for r in sub:
            cx = ox + (r["bin"] - 0.5) / 5 * pw
            tip = (
                f"Bin {r['bin']}: {millions(r['week_one_hours_min'])} to "
                f"{millions(r['week_one_hours_max'])} first-charted-week hours, n = {r['n']}; "
                f"weeks charted 25th {r['weeks_q1']:g}, median {r['weeks_median']:g}, "
                f"75th {r['weeks_q3']:g}"
            )
            body.append(f"<g><title>{escape(tip)}</title>")
            body.append(
                f"<line x1='{cx:.1f}' x2='{cx:.1f}' y1='{py(r['weeks_q1']):.1f}' "
                f"y2='{py(r['weeks_q3']):.1f}' stroke='{BLUE}' stroke-width='6' "
                f"stroke-linecap='round' stroke-opacity='0.45'/>"
            )
            body.append(
                f"<circle cx='{cx:.1f}' cy='{py(r['weeks_median']):.1f}' r='5' "
                f"fill='{BLUE_DARK}' stroke='{SURFACE}' stroke-width='2'/></g>"
            )
            body.append(text(cx, oy + ph + 14, f"Bin {r['bin']}", 10, INK2, "middle"))
            body.append(
                text(
                    cx,
                    oy + ph + 27,
                    f"{millions(r['week_one_hours_min'])}–{millions(r['week_one_hours_max'])}",
                    9,
                    INK2,
                    "middle",
                )
            )
        body.append(
            text(
                ox - 40,
                oy + ph / 2,
                "Weeks charted",
                11,
                INK2,
                "middle",
                extra=f"transform='rotate(-90 {ox - 40} {oy + ph / 2})'",
            )
        )
    if SOURCES:
        body.append(
            text(
                ml,
                H - 10,
                "Source: docs/analysis/staying-power/results/q05_q1_bins.txt "
                "(bin = quintile of first-charted-week hours by competition rank).",
                10,
                INK2,
            )
        )
    return svg(
        W,
        H,
        body,
        "Figure 2: weeks charted by quintile of first-charted-week hours",
        "Median and interquartile range of weeks charted per quintile, per list.",
    )


# --- Figure 3: Spearman matrix --------------------------------------------------------------
def diverging(r: float) -> str:
    def mix(a, b, t):
        ca = [int(a[i : i + 2], 16) for i in (1, 3, 5)]
        cb = [int(b[i : i + 2], 16) for i in (1, 3, 5)]
        return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(ca, cb, strict=True))

    return mix(MID, DIV_POS, r) if r >= 0 else mix(MID, DIV_NEG, -r)


def fig_matrix() -> str:
    rows = saved("q06_metric_pairs")
    cell, ml, mt, gap, lab = 46, 40, 80, 70, 110
    n = len(METRICS)
    pw = lab + n * cell
    W, H = ml + 2 * pw + gap, mt + 2 * (n * cell + 40) + gap + 60
    body = [
        text(ml, 26, "Spearman rank correlation between metrics, per list", 16, weight="600"),
        text(
            ml,
            46,
            "Over the included runs that have both values. Blue = positive, "
            "red = negative, gray = near 0. Number in each cell = rho.",
            12,
            INK2,
        ),
    ]
    for i, lst in enumerate(LISTS):
        ox = ml + (i % 2) * (pw + gap)
        oy = mt + (i // 2) * (n * cell + 40 + gap)
        body.append(text(ox, oy - 8, lst, 13, weight="600"))
        sub = {(r["metric_a"], r["metric_b"]): r for r in rows if r["list"] == lst}
        for a in range(n):
            body.append(
                text(
                    ox + lab - 6,
                    oy + a * cell + cell / 2 + 4,
                    METRIC_LABEL[METRICS[a]],
                    10,
                    INK2,
                    "end",
                )
            )
            for b in range(a):
                r = sub.get((METRICS[b], METRICS[a]))
                x, y = ox + lab + b * cell, oy + a * cell
                if r is None:
                    continue
                rho = r["spearman_rho"]
                fill = diverging(rho)
                ink = STRONG_INK if abs(rho) > 0.55 else INK
                tip = (
                    f"{METRIC_LABEL[METRICS[b]]} vs {METRIC_LABEL[METRICS[a]]}: rho "
                    f"{rho:.3f}, n = {r['n']}"
                )
                body.append(
                    f"<g><title>{escape(tip)}</title><rect x='{x + 1}' y='{y + 1}' "
                    f"width='{cell - 2}' height='{cell - 2}' rx='3' fill='{fill}'/>"
                )
                body.append(
                    text(x + cell / 2, y + cell / 2 + 4, f"{rho:.2f}", 11, ink, "middle") + "</g>"
                )
        for b in range(n - 1):
            x = ox + lab + b * cell + cell / 2
            y = oy + n * cell + 8
            body.append(
                text(
                    x,
                    y,
                    METRIC_LABEL[METRICS[b]],
                    10,
                    INK2,
                    "end",
                    extra=f"transform='rotate(-40 {x} {y})'",
                )
            )
    if SOURCES:
        body.append(
            text(
                ml,
                H - 10,
                "Source: docs/analysis/staying-power/results/q06_metric_pairs.txt. "
                "Half-life: runs with status reached or dropout. First-charted-week views: from "
                "2023-06-18.",
                10,
                INK2,
            )
        )
    return svg(
        W,
        H,
        body,
        "Figure 3: Spearman correlation between metrics",
        "Lower-triangle correlation matrix of seven metrics, per Netflix list.",
    )


# --- Figure 4: weeks charted per list -------------------------------------------------------
def fig_weeks_by_list() -> str:
    rows = {r["list"]: r for r in saved("q10_weeks_by_list")}
    ml, mt, rowh, pw = 170, 70, 46, 520
    W, H = ml + pw + 40, mt + len(LISTS) * rowh + 70
    x1 = 5

    def px(v):
        return ml + v / x1 * pw

    body = [
        text(20, 26, "Weeks charted per list", 16, weight="600"),
        text(
            20,
            46,
            "Bar: interquartile range. Tick: median. Diamond: mean. Included runs.",
            12,
            INK2,
        ),
    ]
    for k in range(0, x1 + 1):
        body.append(
            f"<line x1='{px(k):.1f}' x2='{px(k):.1f}' y1='{mt - 6}' "
            f"y2='{mt + len(LISTS) * rowh}' stroke='{GRID}'/>"
        )
        body.append(text(px(k), mt + len(LISTS) * rowh + 16, k, 10, INK2, "middle"))
    for i, lst in enumerate(LISTS):
        r = rows[lst]
        cy = mt + i * rowh + rowh / 2
        tip = (
            f"{lst}: n = {r['n']}, mean {r['weeks_mean']:.2f}, 25th {r['weeks_q1']:g}, "
            f"median {r['weeks_median']:g}, 75th {r['weeks_q3']:g}"
        )
        body.append(text(ml - 10, cy + 4, f"{lst}", 12, INK, "end"))
        body.append(f"<g><title>{escape(tip)}</title>")
        body.append(
            f"<rect x='{px(r['weeks_q1']):.1f}' y='{cy - 9}' "
            f"width='{max(px(r['weeks_q3']) - px(r['weeks_q1']), 2):.1f}' height='18' "
            f"rx='4' fill='{BLUE}' fill-opacity='0.45'/>"
        )
        body.append(
            f"<line x1='{px(r['weeks_median']):.1f}' x2='{px(r['weeks_median']):.1f}' "
            f"y1='{cy - 12}' y2='{cy + 12}' stroke='{BLUE_DARK}' stroke-width='3'/>"
        )
        m = px(r["weeks_mean"])
        body.append(
            f"<path d='M{m:.1f} {cy - 6} L{m + 6:.1f} {cy} L{m:.1f} {cy + 6} "
            f"L{m - 6:.1f} {cy} Z' fill='{INK}' stroke='{SURFACE}' stroke-width='1.5'/></g>"
        )
        body.append(
            text(
                px(r["weeks_q3"]) + 14,
                cy + 4,
                f"mean {r['weeks_mean']:.2f}, n = {r['n']}",
                10,
                INK2,
            )
        )
    body.append(text(ml + pw / 2, mt + len(LISTS) * rowh + 34, "Weeks charted", 11, INK2, "middle"))
    if SOURCES:
        body.append(
            text(
                20,
                H - 10,
                "Source: docs/analysis/staying-power/results/q10_weeks_by_list.txt.",
                10,
                INK2,
            )
        )
    return svg(
        W,
        H,
        body,
        "Figure 4: weeks charted per list",
        "Interquartile range, median and mean of weeks charted for the four lists.",
    )


DASHBOARD = [
    ("fig2_weeks_by_quintile.svg", "fig_bins"),
    ("fig3_spearman_matrix.svg", "fig_matrix"),
    ("fig4_weeks_by_list.svg", "fig_weeks_by_list"),
]


def dashboard(out: Path) -> None:
    """The dashboard's dark copies of figures 2 to 4, from the saved outputs only (figure 1 needs
    the per-run export and is not on the dashboard)."""
    out.mkdir(parents=True, exist_ok=True)
    use(DARK)
    try:
        for name, make in DASHBOARD:
            (out / name).write_text(globals()[make](), encoding="utf-8")
            print(f"wrote {name}")
    finally:
        use(LIGHT)


def main() -> int:
    if sys.argv[1:2] == ["--dashboard"]:
        dashboard(Path(sys.argv[2]) if len(sys.argv) > 2 else FIG_DIR / "dashboard")
        return 0
    if sys.argv[1:2] == ["--light-to"]:
        # Light figures 2 to 4 to another folder, to compare with the published ones.
        out = Path(sys.argv[2])
        out.mkdir(parents=True, exist_ok=True)
        for name, make in DASHBOARD:
            (out / name).write_text(globals()[make](), encoding="utf-8")
        return 0
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    for name, make in [
        ("fig1_scatter_week_one_vs_weeks.svg", fig_scatter),
        ("fig2_weeks_by_quintile.svg", fig_bins),
        ("fig3_spearman_matrix.svg", fig_matrix),
        ("fig4_weeks_by_list.svg", fig_weeks_by_list),
    ]:
        (FIG_DIR / name).write_text(make(), encoding="utf-8")
        print(f"wrote {(FIG_DIR / name).relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
