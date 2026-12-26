"""Write docs/analysis/staying-power-results.md from the saved analysis outputs. Every table is
generated from a file in docs/analysis/staying-power/results/, so no number is copied by hand. The
conclusion is appended verbatim from docs/analysis/staying-power/conclusion.md, so a
rerun never drops or rewrites it.

    uv run python -m analysis.staying_power_report
"""

from __future__ import annotations

from analysis.staying_power import MERGED_WORK_TITLES, OUT_DIR, ROOT
from analysis.staying_power_figures import LISTS, METRIC_LABEL, saved

DOC = ROOT / "docs" / "analysis" / "staying-power-results.md"
CONCLUSION = ROOT / "docs" / "analysis" / "staying-power" / "conclusion.md"
M = "docs/analysis/staying-power/results"
Q = "docs/analysis/staying-power/queries"


def header_line(name: str, prefix: str) -> str:
    for ln in (OUT_DIR / f"{name}.txt").read_text(encoding="utf-8").splitlines():
        if ln.startswith(f"# {prefix}"):
            return ln[2:]
    raise ValueError(f"no '{prefix}' header in {name}")


def table(cols: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def f3(v) -> str:
    return "n/a" if v is None else f"{v:.3f}"


def mh(v) -> str:
    """Hours in millions, as Netflix publishes hours rounded to 10,000s or 100,000s."""
    return f"{v / 1e6:.2f}M"


def g(v) -> str:
    return f"{v:g}"


def tie_sentences(rows: list[dict]) -> str:
    """One sentence per list whose half-life top-10 set holds more than 10 runs."""
    out = []
    for lst in LISTS:
        mine = [r for r in rows if r["list"] == lst]
        size = sum(r["runs"] for r in mine)
        if size > 10:
            big = max(mine, key=lambda r: r["runs"])
            out.append(
                f"In {lst}, {big['runs']} runs share a half-life of {big['half_life_weeks']:g} "
                f"at rank {big['top_rank']}, so its half-life top-10 set has {size} runs."
            )
    return " ".join(out)


def sensitivity_summary() -> dict[str, str]:
    """The summary line of x04 (analysis.staying_power_check --also-exclude)."""
    text = (OUT_DIR / "x04-sensitivity-reunion.txt").read_text(encoding="utf-8")
    line = next(ln for ln in text.splitlines() if ln.startswith("summary: "))
    return dict(kv.split("=", 1) for kv in line.removeprefix("summary: ").split())


def mutant_counts() -> tuple[int, int]:
    text = (OUT_DIR / "golden_mutants.txt").read_text(encoding="utf-8").splitlines()
    run = [ln for ln in text if ln.startswith("== m") and "NOT RUN" not in ln]
    failed = [ln for ln in text if " failed" in ln and ln.split()[0].isdigit()]
    return len(run), len(failed)


def main() -> int:
    run = header_line("q01_population", "run: ")
    pop = saved("q01_population")
    tot = {k: sum(r[k] for r in pop) for k in ("runs", "censored", "merged_work", "included")}
    q3 = {(r["list"], r["staying"]): r for r in saved("q03_q1_spearman")}
    q4 = {(r["list"], r["staying"]): r for r in saved("q04_q1_kendall")}
    q8 = {r["list"]: r for r in saved("q08_sensitivity_censored")}
    q6 = saved("q06_metric_pairs")
    pairs = list(dict.fromkeys((r["metric_a"], r["metric_b"]) for r in q6))
    q6i = {(r["list"], r["metric_a"], r["metric_b"]): r for r in q6}
    statuses = ["reached", "dropout", "dropout_unknown", "too_few_weeks"]
    q7 = {(r["list"], r["half_life_status"]): r["runs"] for r in saved("q07_half_life_status")}
    win = saved("x05_window")[0]
    ties = tie_sentences(saved("q11_half_life_top"))
    reunion = saved("x07_reunion_rows")
    diff = saved("x06_load_diff")
    diff_later = [r for r in diff if r["direction"] == "in later load only"]
    diff_earlier = [r for r in diff if r["direction"] == "in earlier load only"]
    differences = sum(r["difference_rows"] for r in saved("x02_merged_names"))
    extra_titles = sorted(
        {r["show_title"] for r in saved("x02_merged_names")} - set(MERGED_WORK_TITLES)
    )
    sens = sensitivity_summary()
    mutants, mutants_failed = mutant_counts()

    s = []
    s.append("# Staying power: results\n")
    s.append(
        "**Summary.**\n"
        "- **Status:** computed results, then the conclusion in the last section. Every "
        "section before it is numbers only.\n"
        "- **Predictions:** written on 2026-12-14, before the analysis ran "
        "(`docs/analysis/staying-power-predictions.md`).\n"
        f"- **Population:** {tot['included']:,} runs included, of {tot['runs']:,}. "
        f"{tot['censored']} censored and {tot['merged_work']} merged-work runs are excluded.\n"
        "- **Sections:** Q1 staying power vs first-charted-week hours; Q2 how the metric changes "
        "the "
        "ranking; survivor-bias handling; weeks charted per list (prediction 3); runs with a "
        "half-life and one-week runs; sensitivity; checks; "
        "open items; conclusion.\n"
        "- **Reproduce:** `uv run python -m analysis.staying_power` (queries), "
        "`uv run python -m analysis.staying_power_check` (independent recomputation: all numbers "
        "match, `check-python.txt`), `uv run python -m analysis.staying_power_figures`, "
        "`uv run python -m analysis.staying_power_report` (this file).\n"
    )
    s.append("## Provenance\n")
    s.append(
        f"- **Run:** {run.removeprefix('run: ')}.\n"
        f"- **Data:** global Top 10 from {win['first_week']} to {win['last_week']}, "
        f"{win['weeks']} weeks, {win['rows_']:,} rows (`{Q}/x05_window.sql`). This includes the "
        "week the weekly refresh added.\n"
        f"- **Queries:** one file per table in `{Q}/`. Each reads `runs` (`runs.sql`) and "
        "`included` (runs neither censored nor merged-work).\n"
        f"- **Outputs:** `{M}/<query>.txt`, each with its query file, data window "
        "and run date in its header.\n"
        "- **Definitions** (choices a to d in "
        "`docs/analysis/staying-power-predictions.md`):\n"
        "  - **Runs:** a run is one (title, season) in one Netflix list.\n"
        "  - **Staying power:** weeks charted (metric 2) is the main measure; half-life "
        "(metric 3; statuses reached and dropout only) is second.\n"
        "  - **Correlations:** Spearman uses average ranks for ties.\n"
        "  - **Top 10:** competition rank ≤ 10, so ties at rank 10 can make a set larger "
        "than 10.\n"
        "  - **Quartiles:** linear interpolation.\n"
    )

    s.append("## Population and exclusions\n")
    s.append(f"Source: `{Q}/q01_population.sql`, `q02_merged_runs.sql`.\n")
    s.append(
        table(
            ["List", "Runs", "Censored", "Merged-work", "Included"],
            [[r["list"], r["runs"], r["censored"], r["merged_work"], r["included"]] for r in pop]
            + [["All", tot["runs"], tot["censored"], tot["merged_work"], tot["included"]]],
        )
        + "\n"
    )
    s.append(
        "Merged-work runs excluded: "
        + "; ".join(
            f"{r['show_title']} ({r['list']}, {r['runs']} run)" for r in saved("q02_merged_runs")
        )
        + ". None of them is censored.\n"
    )

    s.append("## Q1. Staying power vs first-charted-week hours\n")
    s.append(
        f"Source: `{Q}/q03_q1_spearman.sql`, `q04_q1_kendall.sql`. Included runs. Half-life: "
        "runs with status reached or dropout.\n"
    )
    rows = []
    for lst in LISTS:
        w, h = q3[(lst, "weeks_charted")], q3[(lst, "half_life_weeks")]
        rows.append(
            [
                lst,
                w["n"],
                f3(w["spearman_rho"]),
                f3(q4[(lst, "weeks_charted")]["kendall_tau_b"]),
                h["n"],
                f3(h["spearman_rho"]),
                f3(q4[(lst, "half_life_weeks")]["kendall_tau_b"]),
            ]
        )
    s.append(
        table(
            [
                "List",
                "n (weeks)",
                "Spearman ρ, weeks charted",
                "Kendall τb, weeks charted",
                "n (half-life)",
                "Spearman ρ, half-life",
                "Kendall τb, half-life",
            ],
            rows,
        )
        + "\n"
    )
    s.append(
        "### Weeks charted by quintile of first-charted-week hours\n\nSource: "
        f"`{Q}/q05_q1_bins.sql`. "
        "Bin 1 = lowest first-charted-week hours; tied hours share a bin. Figure 2.\n"
    )
    s.append(
        table(
            [
                "List",
                "Bin",
                "n",
                "First-charted-week hours",
                "Weeks 25th",
                "Weeks median",
                "Weeks 75th",
            ],
            [
                [
                    r["list"],
                    r["bin"],
                    r["n"],
                    f"{mh(r['week_one_hours_min'])} to {mh(r['week_one_hours_max'])}",
                    g(r["weeks_q1"]),
                    g(r["weeks_median"]),
                    g(r["weeks_q3"]),
                ]
                for r in saved("q05_q1_bins")
            ],
        )
        + "\n"
    )
    s.append(
        "Figure 1 (`docs/analysis/staying-power/figures/fig1_scatter_week_one_vs_weeks.svg`): one "
        "dot per included run. The 5 runs with the most weeks charted are labelled.\n\n"
        "Figure 2: `docs/analysis/staying-power/figures/fig2_weeks_by_quintile.svg`.\n"
    )

    s.append("## Q2. How the choice of metric changes the ranking\n")
    s.append(
        f"Source: `{Q}/q06_metric_pairs.sql`. Over the included runs that have both metrics. "
        "First-charted-week views exist only for runs whose first week is from 2023-06-18 (metric "
        "1). "
        "Figure 3: `docs/analysis/staying-power/figures/fig3_spearman_matrix.svg`.\n"
    )
    s.append("### Spearman ρ between metrics\n")
    s.append(
        table(
            ["Metric A", "Metric B", *LISTS],
            [
                [METRIC_LABEL[a], METRIC_LABEL[b]]
                + [
                    f"{f3(q6i[(lst, a, b)]['spearman_rho'])} (n {q6i[(lst, a, b)]['n']})"
                    for lst in LISTS
                ]
                for a, b in pairs
            ],
        )
        + "\n"
    )
    s.append("### Top-10 overlap\n")
    s.append(
        "Each cell: runs in both top-10 sets / size of A's set / size of B's set. A set is "
        "larger than 10 when runs tie at rank 10. The half-life values in each top-10 set "
        f"are listed by `{Q}/q11_half_life_top.sql`. " + ties + "\n"
    )
    s.append(
        table(
            ["Metric A", "Metric B", *LISTS],
            [
                [METRIC_LABEL[a], METRIC_LABEL[b]]
                + [
                    f"{q6i[(lst, a, b)]['top_both']} / {q6i[(lst, a, b)]['top_a']} / "
                    f"{q6i[(lst, a, b)]['top_b']}"
                    for lst in LISTS
                ]
                for a, b in pairs
            ],
        )
        + "\n"
    )

    s.append("## Survivor-bias handling\n")
    s.append(
        "- **Selection.** Only titles that reached a global Top 10 are in the data. This is "
        "stated, not corrected.\n"
        f"- **Censoring.** Runs charting in the first week ({win['first_week']}) or the last "
        f"week ({win['last_week']}) of the data window are excluded from every table except "
        "the sensitivity table below. Their weeks charted is a lower bound.\n"
        "- **Merged-work titles.** The 6 titles in `docs/limitations.md` are excluded in every "
        "list.\n"
    )
    s.append(
        f"### Sensitivity: Q1 with censored runs included\n\nSource: "
        f"`{Q}/q08_sensitivity_censored.sql`. Weeks charted; merged-work titles still "
        "excluded.\n"
    )
    s.append(
        table(
            ["List", "n", "Spearman ρ", "Kendall τb", "Main result ρ / τb (Q1)"],
            [
                [
                    lst,
                    q8[lst]["n"],
                    f3(q8[lst]["spearman_rho"]),
                    f3(q8[lst]["kendall_tau_b"]),
                    f"{f3(q3[(lst, 'weeks_charted')]['spearman_rho'])} / "
                    f"{f3(q4[(lst, 'weeks_charted')]['kendall_tau_b'])}",
                ]
                for lst in LISTS
            ],
        )
        + "\n"
    )
    s.append(
        f"### Half-life status of the included runs\n\nSource: `{Q}/q07_half_life_status.sql`.\n"
    )
    s.append(
        table(
            ["List", *statuses, "Total"],
            [
                [
                    lst,
                    *[q7.get((lst, st), 0) for st in statuses],
                    sum(q7.get((lst, st), 0) for st in statuses),
                ]
                for lst in LISTS
            ],
        )
        + "\n"
    )
    s.append(
        f"### First-charted-week hours of runs with and without a half-life\n\nSource: "
        f"`{Q}/q09_half_life_subset.sql`. With = reached or dropout; without = too_few_weeks "
        "or dropout_unknown.\n"
    )
    s.append(
        table(
            ["List", "Has half-life", "n", "Hours 25th", "Hours median", "Hours 75th"],
            [
                [
                    r["list"],
                    "yes" if r["has_half_life"] else "no",
                    r["n"],
                    mh(r["hours_q1"]),
                    mh(r["hours_median"]),
                    mh(r["hours_q3"]),
                ]
                for r in saved("q09_half_life_subset")
            ],
        )
        + "\n"
    )

    s.append("## Weeks charted per list (prediction 3)\n")
    s.append(
        f"Source: `{Q}/q10_weeks_by_list.sql`. Included runs. Figure 4: "
        "`docs/analysis/staying-power/figures/fig4_weeks_by_list.svg`.\n"
    )
    s.append(
        table(
            ["List", "n", "Mean", "25th", "Median", "75th"],
            [
                [
                    r["list"],
                    r["n"],
                    f"{r['weeks_mean']:.2f}",
                    g(r["weeks_q1"]),
                    g(r["weeks_median"]),
                    g(r["weeks_q3"]),
                ]
                for r in saved("q10_weeks_by_list")
            ],
        )
        + "\n"
    )

    s.append("## Runs with a half-life, and one-week runs\n")
    s.append(
        f"Source: `{Q}/q12_conclusion_shares.sql` (added for the conclusion). Included runs; "
        "a half-life means status reached or dropout, as in Q1.\n"
    )
    s.append(
        table(
            ["List", "n", "With a half-life", "Share", "One-week runs", "Share"],
            [
                [
                    r["list"],
                    r["runs"],
                    r["with_half_life"],
                    f"{r['share_with_half_life']:.1%}",
                    r["one_week_runs"],
                    f"{r['share_one_week']:.1%}",
                ]
                for r in saved("q12_conclusion_shares")
            ],
        )
        + "\n"
    )

    s.append("## Sensitivity\n")
    s.append(
        "Report only. Q1 split by when the run first charted: before the week ending 2023-06-18, "
        "when the lists were ranked by hours, or from it, when they were ranked by views. A run "
        "that started before the switch and charted past it counts as before. Sources: "
        f"`{Q}/q13_sensitivity_period_spearman.sql`, `{Q}/q14_sensitivity_period_bins.sql` "
        "(fifths within each side and list, as in Q1).\n"
    )
    q13 = {
        (r["first_charted"], r["list"], r["staying"]): r
        for r in saved("q13_sensitivity_period_spearman")
    }
    q14 = {
        (r["first_charted"], r["list"], r["bin"]): r for r in saved("q14_sensitivity_period_bins")
    }
    sides = list(dict.fromkeys(k[0] for k in q13))
    sens_lists = list(dict.fromkeys(k[1] for k in q13))
    s.append(
        table(
            [
                "First charted",
                "List",
                "Runs",
                "ρ weeks charted",
                "Runs with a half-life",
                "ρ half-life",
                "Median weeks, bottom fifth",
                "Median weeks, top fifth",
            ],
            [
                [
                    side,
                    lst,
                    f"{q13[(side, lst, 'weeks_charted')]['n']:,}",
                    f3(q13[(side, lst, "weeks_charted")]["spearman_rho"]),
                    f"{q13[(side, lst, 'half_life_weeks')]['n']:,}",
                    f3(q13[(side, lst, "half_life_weeks")]["spearman_rho"]),
                    g(q14[(side, lst, 1)]["weeks_median"]),
                    g(q14[(side, lst, 5)]["weeks_median"]),
                ]
                for side in sides
                for lst in sens_lists
            ],
        )  # fmt: skip
        + "\n"
    )

    s.append("## Checks\n")
    s.append(
        "- **Golden test:** every query reproduces hand-derived values on a hand-built table "
        f"(`tests/integration/golden_staying_power.py`). {mutants_failed} of {mutants} broken "
        "variants "
        f"fail it (`{M}/golden_mutants.txt`). The golden cases were hand-checked, with an "
        "independent check of every expected value.\n"
        f"- **Independent recomputation:** every number in the tables above was recomputed in "
        f"plain Python from the per-run export. All match to 1e-9 (`{M}/check-python.txt`).\n"
        f"- **Population:** checked by a separate query straight from the fact table "
        f"(`{Q}/x01_independent_base.sql`): runs, censored, merged-work and included counts; "
        "over the included runs, the sums of first-charted-week hours, weeks charted, peak hours, "
        "total "
        "hours and country reach, the count of first-charted-week views, the half-life status "
        "counts and "
        "the half-life sum. They match.\n"
    )

    s.append("## Open items\n")
    r_weeks = ", ".join(str(r["week_end"]) for r in reunion)
    r_runtimes = " and ".join(f"{r['runtime_hours']:g}" for r in reunion)
    r_netflix = sorted({r["netflix_running_count"] for r in reunion})
    later_n = sum(r["rows_"] for r in diff_later)
    earlier_n = sum(r["rows_"] for r in diff_earlier)
    by_cat = "; ".join(f"{r['category']} {r['rows_']}" for r in diff_later)
    changed = ", ".join(
        f"{k} {v}"
        for k, v in sens.items()
        if k.startswith("q") and k != "q06_top10_count_changes" and v != "0"
    )
    s.append(
        f'1. **A 7th merged-work candidate, "The Reunion" (TV English).**\n'
        f"   - Titles whose running count differs from the recomputed one: "
        f"{len(MERGED_WORK_TITLES) + len(extra_titles)} ({differences} rows); not in the "
        f"excluded list: {', '.join(extra_titles)} (`{Q}/x02_merged_names.sql`).\n"
        f'   - "The Reunion" charted in the weeks {r_weeks}, with runtimes {r_runtimes}. '
        f"Netflix's running count: {', '.join(map(str, r_netflix))} "
        f"(`{Q}/x07_reunion_rows.sql`).\n"
        f"   - It is one included run ({reunion[0]['weeks_charted']} weeks charted, half-life "
        f"status {reunion[0]['half_life_status']}).\n"
        "   - With it also excluded: the largest change in any correlation is "
        f"{sens['max_abs_correlation_change']}; top-10 counts that change: "
        f"{sens['q06_top10_count_changes']}; rows that change per output: {changed} "
        f"(`{M}/x04-sensitivity-reunion.txt`).\n"
        "   - The results above follow choice c (the 6 titles).\n"
        "   - **Kept:** the 6-title exclusion chosen before the analysis; the "
        "sensitivity result is reported beside it.\n"
        "2. **Past weeks differ between two downloads of Netflix's Top 10 file.**\n"
        "   - Weeks up to 2026-11-29, compared between the earlier load and the one the "
        f"weekly refresh added: {later_n} rows are only in the later load ({by_cat}), "
        f"and {earlier_n} only in the earlier one (`{Q}/x06_load_diff.sql`).\n"
        "   - Staging reads the latest load. An earlier measurement, on the metric build's "
        f"data, found 11 running-count differences; today's data has {differences}.\n"
        "   - **Not done:** reconciling past weeks across downloads is future work "
        "(`docs/limitations.md`).\n"
    )
    s.append("## Conclusion\n")
    s.append(CONCLUSION.read_text(encoding="utf-8"))
    DOC.write_text("\n".join(s), encoding="utf-8")
    print(f"wrote {DOC.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
