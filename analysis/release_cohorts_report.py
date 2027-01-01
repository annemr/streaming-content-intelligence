"""Write docs/analysis/release-cohorts-results.md from the saved release-cohort outputs. Every
table is generated from a file in docs/analysis/release-cohorts/results/, so no number is copied
by hand. The conclusion is appended verbatim from docs/analysis/release-cohorts/conclusion.md.

    uv run python -m analysis.release_cohorts_report
"""

from __future__ import annotations

from analysis.release_cohorts import OUT_DIR, ROOT
from analysis.staying_power_figures import _val, read_tsv
from analysis.staying_power_report import table

DOC = ROOT / "docs" / "analysis" / "release-cohorts-results.md"
CONCLUSION = ROOT / "docs" / "analysis" / "release-cohorts" / "conclusion.md"
PREDICTIONS = "docs/analysis/release-cohorts-predictions.md"
R = "docs/analysis/release-cohorts/results"
Q = "docs/analysis/release-cohorts/queries"
LABEL = {"new_release": "new release", "catalog": "catalog"}


def saved(name: str) -> list[dict]:
    cols, rows = read_tsv(OUT_DIR / f"{name}.txt")
    return [dict(zip(cols, map(_val, r), strict=True)) for r in rows]


def header(name: str, prefix: str) -> str:
    for ln in (OUT_DIR / f"{name}.txt").read_text(encoding="utf-8").splitlines():
        if ln.startswith(f"# {prefix}"):
            return ln[2:]
    raise ValueError(f"no '{prefix}' header in {name}")


def n(v) -> str:
    return f"{v:,}"


def pct(v) -> str:
    return f"{100 * v:.1f}%"


def classification_fix(pop: list[dict]) -> str:
    """Old against new group counts for the later-season classification fix."""
    old = {r["list"]: r for r in saved("d01_population_before_fix")}
    keys = [("later_season", "Later TV season"), ("new_release", "New release"),
            ("catalog_titles", "Catalog"), ("usable", "Usable")]  # fmt: skip
    rows = [[r["list"], *(f"{n(old[r['list']][k])} → {n(r[k])}" for k, _ in keys)] for r in pop]
    moved = sum(r["later_season"] - old[r["list"]]["later_season"] for r in pop)
    return (
        "## Classification fix: later TV seasons\n\n"
        "The first version of this analysis counted a TV run as a later season only when its "
        'Netflix season title ended in ": Season N". Netflix also names later seasons '
        '"Part N", "Volume N", "Chapter N", or the show title followed by a number, so those '
        "runs were split into new releases and catalog titles as if they were first seasons. "
        f"The rule above fixes that: {moved} TV runs move to later seasons. Old against new "
        f"(source: `{R}/d01_population_before_fix.txt` against `{R}/d01_population.txt`):\n\n"
        + table(["List", *(label for _, label in keys)], rows)
        + "\n"
    )


def _sens_table(rows: list[dict], key: str, lists: list[str]) -> str:
    by = {(r[key], r["list"], r["cohort"]): r for r in rows}
    groups = list(dict.fromkeys(r[key] for r in rows))

    def cell(k, field, fmt):
        r = by.get(k)
        return "none" if r is None else fmt(r[field])

    def rho(v):
        return "n/a" if v is None else f"{v:.3f}"

    return table(
        ["", "List", "Runs, new / catalog", "ρ new release", "ρ catalog",
         "Mean weeks, new / catalog", "One week only, new / catalog"],
        [
            [
                grp,
                lst,
                f"{cell((grp, lst, 'new_release'), 'n', n)} / "
                f"{cell((grp, lst, 'catalog'), 'n', n)}",
                cell((grp, lst, "new_release"), "spearman_rho", rho),
                cell((grp, lst, "catalog"), "spearman_rho", rho),
                f"{cell((grp, lst, 'new_release'), 'weeks_mean', lambda v: f'{v:.2f}')} / "
                f"{cell((grp, lst, 'catalog'), 'weeks_mean', lambda v: f'{v:.2f}')}",
                f"{cell((grp, lst, 'new_release'), 'share_one_week', pct)} / "
                f"{cell((grp, lst, 'catalog'), 'share_one_week', pct)}",
            ]
            for grp in groups
            for lst in lists
        ],
    )  # fmt: skip


def sensitivity(lists: list[str]) -> str:
    """The Sensitivity section: the new-release boundary moved (d05), and the split by when the
    run first charted (d06)."""
    return (
        "## Sensitivity\n\n"
        "Report only. Both tables cover the runs D compares (new releases and catalog titles).\n\n"
        "**The new-release boundary.** New release: the first charted week is in the IMDb start "
        "year only (catalog: 1 or more years after); in the start year or the year after (the "
        "main rule, as above); or up to 2 years after (catalog: 3 or more). "
        f"Source: `{Q}/d05_sensitivity_definition.sql`.\n\n"
        + _sens_table(saved("d05_sensitivity_definition"), "new_release_rule", lists)
        + "\n\n**When the run first charted.** Before the week ending 2023-06-18, when the lists "
        "were ranked by hours, or from it, when they were ranked by views; a run that started "
        "before the switch and charted past it counts as before. Main rule. "
        f"Source: `{Q}/d06_sensitivity_period.sql`.\n\n"
        + _sens_table(saved("d06_sensitivity_period"), "first_charted", lists)
        + "\n"
    )


def main() -> int:
    pop = saved("d01_population")
    tot = {k: sum(r[k] for r in pop) for k in pop[0] if k != "list"}
    d2 = {(r["list"], r["cohort"]): r for r in saved("d02_weeks_by_cohort")}
    d3 = {(r["list"], r["cohort"]): r for r in saved("d03_spearman")}
    bins = saved("d04_bins")
    lists = [r["list"] for r in pop]
    s = ["# New releases against catalog titles: results\n"]
    s.append(
        "**Summary.**\n"
        "- **Question:** does a run's first charted week predict its weeks charted as well for "
        "catalog titles as for new releases?\n"
        f"- **Runs:** {n(tot['usable'])} of {n(tot['included'])} included runs are usable: "
        f"{n(tot['new_release'])} new releases and {n(tot['catalog_titles'])} catalog titles.\n"
        "- **Method:** the staying-power runs, split by the year of the first charted week "
        "against the IMDb start year. Aggregates only; no per-title IMDb value is saved.\n"
        "- **Pinned:** every query reads only `iceberg.analysis_pinned`, a one-time copy of the "
        "inputs and title matches with an Iceberg tag on every table (`analysis/pinned.py`).\n"
        f"- **Predictions:** written before any query, in `{PREDICTIONS}`.\n"
        "- **Status:** computed results, then the conclusion in the last section.\n"
    )
    s.append(f"{header('d01_population', 'data: ')}; {header('d01_population', 'run: ')}.\n")
    s.append("## Groups\n")
    s.append(
        "The runs are the staying-power analysis's included runs (not cut off by the start or "
        "end of the data; a name that covers two works is two runs). A run's first charted "
        "week is "
        "its first week in the global Top 10, which may come long after the title's release. "
        "Each run gets one group, in this order:\n\n"
        "1. **Unmatched:** the title has no IMDb match, or its match has no start year. A "
        "later work of a name has no start year: the match is by title and belongs to the "
        "first work.\n"
        "2. **Later TV season:** a TV run whose Netflix season title, after the show title (the "
        "whole season title when it does not start with the show title), "
        'holds "Season N", "Part N", "Volume N" or "Chapter N" with N of 2 or more, or is the '
        'show title followed by a number of 2 or more (as in "Stranger Things 4"). A number '
        'that is part of the show title itself (as in "The 100") does not count, and '
        '"Part 1", "Volume 1" and the like stay first seasons. IMDb\'s start year is the year '
        "the series began, so it says nothing about when a later season was new.\n"
        "3. **Before start:** the first charted week is in a year before the IMDb start year.\n"
        "4. **New release:** the first charted week is in the IMDb start year or the year "
        "after.\n"
        "5. **Catalog:** 2 or more years after the IMDb start year.\n\n"
        "Films, and TV runs that are not later seasons, go through steps 3 to 5. Only new "
        "releases and catalog titles are compared.\n"
    )
    s.append(f"Source: `{Q}/d01_population.sql`.\n")
    s.append(
        table(
            [
                "List",
                "Runs",
                "Unmatched",
                "Later TV season",
                "Before start",
                "New release",
                "Catalog",
                "Usable",
            ],  # fmt: skip
            [
                [
                    r["list"],
                    n(r["included"]),
                    n(r["unmatched_runs"]),
                    n(r["later_season"]),
                    n(r["before_start"]),
                    n(r["new_release"]),
                    n(r["catalog_titles"]),
                    n(r["usable"]),
                ]  # fmt: skip
                for r in pop
            ]
            + [
                [
                    "**All**",
                    n(tot["included"]),
                    n(tot["unmatched_runs"]),
                    n(tot["later_season"]),
                    n(tot["before_start"]),
                    n(tot["new_release"]),
                    n(tot["catalog_titles"]),
                    n(tot["usable"]),
                ]  # fmt: skip
            ],
        )
        + "\n"
    )
    s.append(classification_fix(pop))
    s.append("## First charted week against weeks charted\n")
    s.append(
        "Spearman ρ between hours in the first charted week and weeks charted, per list and "
        f"group (average ranks for ties). Source: `{Q}/d03_spearman.sql`.\n"
    )
    s.append(
        table(
            ["List", "Group", "Runs", "Spearman ρ"],
            [
                [lst, LABEL[c], n(d3[(lst, c)]["n"]), f"{d3[(lst, c)]['spearman_rho']:.3f}"]
                for lst in lists
                for c in ("new_release", "catalog")
            ],
        )
        + "\n"
    )
    s.append("## Weeks charted\n")
    s.append(
        "Weeks charted per list and group. Quartiles by linear interpolation. "
        f"Source: `{Q}/d02_weeks_by_cohort.sql`.\n"
    )
    s.append(
        table(
            ["List", "Group", "Runs", "Mean weeks", "Q1", "Median", "Q3", "One week only"],
            [
                [
                    lst,
                    LABEL[c],
                    n(r["n"]),
                    f"{r['weeks_mean']:.2f}",
                    f"{r['weeks_q1']:g}",
                    f"{r['weeks_median']:g}",
                    f"{r['weeks_q3']:g}",
                    pct(r["share_one_week"]),
                ]  # fmt: skip
                for lst in lists
                for c in ("new_release", "catalog")
                for r in [d2[(lst, c)]]
            ],
        )
        + "\n"
    )
    s.append("## Weeks charted by quintile of first-charted-week hours\n")
    s.append(
        "Within each list and group, runs are split into fifths by hours in the first charted "
        "week (tied hours share a fifth); median weeks charted per fifth, with the quartiles. "
        f"Source: `{Q}/d04_bins.sql`.\n"
    )
    s.append(
        table(
            ["List", "Group", "Fifth", "Runs", "Median weeks", "Q1 to Q3", "One week only"],
            [
                [
                    r["list"],
                    LABEL[r["cohort"]],
                    r["bin"],
                    n(r["n"]),
                    f"{r['weeks_median']:g}",
                    f"{r['weeks_q1']:g} to {r['weeks_q3']:g}",
                    pct(r["share_one_week"]),
                ]  # fmt: skip
                for lst in lists
                for c in ("new_release", "catalog")
                for r in bins
                if r["list"] == lst and r["cohort"] == c
            ],
        )
        + "\n"
    )
    s.append(sensitivity(lists))
    s.append("## Conclusion: new releases against catalog titles\n")
    if CONCLUSION.exists():
        s.append(CONCLUSION.read_text(encoding="utf-8"))
    else:
        s.append("Not written yet.\n")
    DOC.write_text("\n".join(s), encoding="utf-8")
    print(f"wrote {DOC.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
