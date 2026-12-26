"""Staying-power independent check: recompute every saved analysis number in plain Python.

It reads the per-run export (data/staying-power/runs.tsv, written by analysis.staying_power), not
the SQL
results. It recomputes each query's output with the standard library (statistics.quantiles
'inclusive' = linear interpolation; its own average ranks, Pearson and Kendall tau-b), then
compares with docs/analysis/staying-power/results/<query>.txt to 1e-9 (relative for large values).
    uv run python -m analysis.staying_power_check \
        > docs/analysis/staying-power/results/check-python.txt
Exit 1 on any difference.
"""

from __future__ import annotations

import math
import statistics
import sys
from collections import defaultdict
from datetime import UTC, datetime
from itertools import combinations

from analysis.staying_power import EXPORT, MERGED_WORK_TITLES, OUT_DIR, QUERIES, read_tsv

METRICS = [
    "week_one_hours",
    "weeks_charted",
    "half_life_weeks",
    "peak_hours",
    "total_hours",
    "country_reach",
    "week_one_views",
]
HAS_HALF_LIFE = ("reached", "dropout")
# Positions of correlation columns (Spearman ρ, Kendall τb) in each output row.
CORR_COLUMNS = {
    "q03_q1_spearman": (3,),
    "q04_q1_kendall": (3,),
    "q06_metric_pairs": (4,),
    "q08_sensitivity_censored": (2, 3),
}


def _val(s: str):
    if s == "NULL":
        return None
    if s in ("True", "False"):
        return s == "True"
    try:
        return int(s)
    except ValueError:
        try:
            return float(s)
        except ValueError:
            return s


def load_runs() -> list[dict]:
    cols, rows = read_tsv(EXPORT)
    text_cols = {
        "list",
        "title_key",
        "season_key",
        "show_title",
        "language_group",
        "content_type",
        "half_life_status",
    }  # a title such as "1899" stays text
    return [
        {
            c: (None if v == "NULL" else v) if c in text_cols else _val(v)
            for c, v in zip(cols, r, strict=True)
        }
        for r in rows
    ]


def avg_ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def pearson(a: list[float], b: list[float]) -> float | None:
    n = len(a)
    if n < 2:
        return None
    ma, mb = sum(a) / n, sum(b) / n
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b, strict=True))
    saa = sum((x - ma) ** 2 for x in a)
    sbb = sum((y - mb) ** 2 for y in b)
    if saa == 0 or sbb == 0:
        return None
    return sab / math.sqrt(saa * sbb)


def spearman(x: list[float], y: list[float]) -> float | None:
    return pearson(avg_ranks(x), avg_ranks(y))


def kendall_tau_b(x: list[float], y: list[float]) -> float | None:
    s = n0 = tx = ty = 0
    for i, j in combinations(range(len(x)), 2):
        n0 += 1
        dx, dy = x[i] - x[j], y[i] - y[j]
        s += ((dx > 0) - (dx < 0)) * ((dy > 0) - (dy < 0))
        tx += dx == 0
        ty += dy == 0
    if n0 == 0:
        return None
    return s / math.sqrt((n0 - tx) * (n0 - ty))


def quartiles(v: list[float]) -> tuple[float, float, float]:
    v = sorted(v)
    if len(v) == 1:
        return (float(v[0]),) * 3
    q = statistics.quantiles(v, n=4, method="inclusive")
    return q[0], q[1], q[2]


def competition_rank_desc(values: list[float]) -> list[int]:
    return [1 + sum(1 for w in values if w > v) for v in values]


def by_list(rows: list[dict]) -> dict[str, list[dict]]:
    out = defaultdict(list)
    for r in rows:
        out[r["list"]].append(r)
    return dict(sorted(out.items()))


def q1_correlations(included: list[dict]) -> tuple[list[tuple], list[tuple]]:
    """q03 and q04 rows: per list, week-one hours against each staying-power measure."""
    q3, q4 = [], []
    for lst, rs in by_list(included).items():
        for staying in ("half_life_weeks", "weeks_charted"):
            sub = [
                r
                for r in rs
                if r["week_one_hours"] is not None
                and r[staying] is not None
                and (staying != "half_life_weeks" or r["half_life_status"] in HAS_HALF_LIFE)
            ]
            if not sub:
                continue
            x = [r["week_one_hours"] for r in sub]
            y = [r[staying] for r in sub]
            q3.append((lst, staying, len(sub), spearman(x, y)))
            if len(sub) >= 2:
                q4.append((lst, staying, len(sub), kendall_tau_b(x, y)))
    return q3, q4


def q1_bins(included: list[dict]) -> list[tuple]:
    """q05 rows: per list, quintile bins by week-one hours (competition rank, ascending)."""
    q5 = []
    for lst, rs in by_list(included).items():
        rs = [r for r in rs if r["week_one_hours"] is not None]
        n = len(rs)
        bins = defaultdict(list)
        for r in rs:
            rank_asc = 1 + sum(1 for o in rs if o["week_one_hours"] < r["week_one_hours"])
            bins[math.floor(5 * (rank_asc - 1) / n) + 1].append(r)
        for b, members in sorted(bins.items()):
            hrs = [m["week_one_hours"] for m in members]
            q5.append(
                (lst, b, len(members), min(hrs), max(hrs))
                + quartiles([m["weeks_charted"] for m in members])
            )
    return q5


# The week ending 2023-06-18: the first list ranked by views. ISO dates compare as text.
SWITCH = "2023-06-18"


def first_charted(r: dict) -> str:
    return "before 2023-06-18" if str(r["first_week_charted"]) < SWITCH else "from 2023-06-18"


def compute(runs: list[dict]) -> dict[str, list[tuple]]:
    included = [r for r in runs if not r["censored"] and not r["merged_work"]]
    res: dict[str, list[tuple]] = {}

    res["q01_population"] = [
        (
            lst,
            len(rs),
            sum(r["censored"] for r in rs),
            sum(r["merged_work"] for r in rs),
            sum(r["censored"] and r["merged_work"] for r in rs),
            sum(not r["censored"] and not r["merged_work"] for r in rs),
        )
        for lst, rs in by_list(runs).items()
    ]

    merged = defaultdict(lambda: [0, 0])
    for r in runs:
        if r["merged_work"]:
            merged[(r["show_title"], r["list"])][0] += 1
            merged[(r["show_title"], r["list"])][1] += r["censored"]
    res["q02_merged_runs"] = [(t, lst, n, c) for (t, lst), (n, c) in sorted(merged.items())]

    res["q03_q1_spearman"], res["q04_q1_kendall"] = q1_correlations(included)
    res["q05_q1_bins"] = q1_bins(included)

    # q13, q14: q03 (Spearman only) and q05 (median only) within each side of the switch.
    res["q13_sensitivity_period_spearman"], res["q14_sensitivity_period_bins"] = [], []
    for side in ("before 2023-06-18", "from 2023-06-18"):
        part = [r for r in included if first_charted(r) == side]
        res["q13_sensitivity_period_spearman"] += [(side, *r) for r in q1_correlations(part)[0]]
        res["q14_sensitivity_period_bins"] += [(side, *r[:5], r[6]) for r in q1_bins(part)]

    q6 = []
    for lst, rs in by_list(included).items():
        for ia, ib in combinations(range(len(METRICS)), 2):
            ma, mb = METRICS[ia], METRICS[ib]

            def value(r, m):
                if m == "half_life_weeks" and r["half_life_status"] not in HAS_HALF_LIFE:
                    return None
                return r[m]

            sub = [(value(r, ma), value(r, mb)) for r in rs]
            sub = [(a, b) for a, b in sub if a is not None and b is not None]
            if not sub:
                continue
            a = [float(p[0]) for p in sub]
            b = [float(p[1]) for p in sub]
            ra, rb = competition_rank_desc(a), competition_rank_desc(b)
            q6.append(
                (
                    lst,
                    ma,
                    mb,
                    len(sub),
                    spearman(a, b),
                    sum(r <= 10 for r in ra),
                    sum(r <= 10 for r in rb),
                    sum(x <= 10 and y <= 10 for x, y in zip(ra, rb, strict=True)),
                )
            )
    res["q06_metric_pairs"] = q6

    counts = defaultdict(int)
    for r in included:
        counts[(r["list"], r["half_life_status"])] += 1
    res["q07_half_life_status"] = [(lst, s, n) for (lst, s), n in sorted(counts.items())]

    q8 = []
    for lst, rs in by_list([r for r in runs if not r["merged_work"]]).items():
        rs = [r for r in rs if r["week_one_hours"] is not None]
        x = [r["week_one_hours"] for r in rs]
        y = [r["weeks_charted"] for r in rs]
        q8.append((lst, len(rs), spearman(x, y), kendall_tau_b(x, y)))
    res["q08_sensitivity_censored"] = q8

    q9 = []
    for lst, rs in by_list(included).items():
        for has in (False, True):
            hrs = [
                r["week_one_hours"]
                for r in rs
                if r["week_one_hours"] is not None
                and (r["half_life_status"] in HAS_HALF_LIFE) == has
            ]
            if hrs:
                q9.append((lst, has, len(hrs)) + quartiles(hrs))
    res["q09_half_life_subset"] = q9

    res["q10_weeks_by_list"] = [
        (lst, len(rs), statistics.fmean(w := [r["weeks_charted"] for r in rs])) + quartiles(w)
        for lst, rs in by_list(included).items()
    ]

    q11 = []
    for lst, rs in by_list(included).items():
        vals = [r["half_life_weeks"] for r in rs if r["half_life_status"] in HAS_HALF_LIFE]
        for v in sorted(set(vals), reverse=True):
            rank = 1 + sum(1 for w in vals if w > v)
            if rank <= 10:
                q11.append((lst, v, vals.count(v), rank))
    res["q11_half_life_top"] = q11

    res["q12_conclusion_shares"] = []
    for lst, rs in by_list(included).items():
        hl = sum(r["half_life_status"] in HAS_HALF_LIFE for r in rs)
        one = sum(r["weeks_charted"] == 1 for r in rs)
        res["q12_conclusion_shares"].append((lst, len(rs), hl, hl / len(rs), one, one / len(rs)))
    return res


def same(a, e) -> bool:
    if isinstance(e, float) or isinstance(a, float):
        if a is None or e is None:
            return a is e
        return math.isclose(float(a), float(e), rel_tol=1e-9, abs_tol=1e-9)
    return a == e


def check_independent(runs: list[dict]) -> bool:
    """x01: population counts, and sums over the included runs of every runs.sql column the
    analysis uses, from a separate query on the fact tables. x02: the titles whose running
    count differs, against the 6 merged-work titles (reported, not a failure;
    an open item)."""
    cols, rows = read_tsv(OUT_DIR / "x01_independent_base.txt")
    saved = [tuple(map(_val, r)) for r in rows]
    mine = []
    for lst, rs in by_list(runs).items():
        inc = [r for r in rs if not r["censored"] and not r["merged_work"]]
        mine.append(
            (
                lst,
                len(rs),
                sum(r["censored"] for r in rs),
                sum(r["merged_work"] for r in rs),
                len(inc),
                sum(r["week_one_hours"] for r in inc),
                sum(r["weeks_charted"] for r in inc),
                sum(r["peak_hours"] for r in inc),
                sum(r["total_hours"] for r in inc),
                sum(r["country_reach"] for r in inc),
                sum(r["week_one_views"] is not None for r in inc),
                *[
                    sum(r["half_life_status"] == st for r in inc)
                    for st in ("reached", "dropout", "dropout_unknown", "too_few_weeks")
                ],
                sum(r["half_life_weeks"] for r in inc if r["half_life_status"] in HAS_HALF_LIFE),
            )
        )
    ok = len(saved) == len(mine) and all(
        all(same(a, e) for a, e in zip(sv, mn, strict=True))
        for sv, mn in zip(saved, mine, strict=True)
    )
    print(f"x01_independent_base: {'MATCH' if ok else 'DIFFERENT'}")
    if not ok:
        print(f"  saved {saved}\n  check {mine}")
    cols, rows = read_tsv(OUT_DIR / "x02_merged_names.txt")
    names = sorted({r[0] for r in rows})
    # A finding to review, not a computation error: it does not fail the check.
    extra = sorted(set(names) - set(MERGED_WORK_TITLES))
    missing = sorted(set(MERGED_WORK_TITLES) - set(names))
    print(
        f"x02_merged_names: {names}; not in the excluded list: {extra}; "
        f"listed but without a difference: {missing} (FINDING, reported, not a failure)"
    )
    return ok


def sensitivity(title: str) -> int:
    """Every analysis output again with one more title treated as merged work, for the lists it
    is in. Prints only the rows that differ from the main result."""
    runs = load_runs()
    lists = sorted({r["list"] for r in runs if r["show_title"] == title})
    if not lists:
        print(f"no run of {title!r}")
        return 1
    base = compute(runs)
    alt = compute([r | {"merged_work": r["merged_work"] or r["show_title"] == title} for r in runs])
    print(f"Sensitivity: {title!r} also excluded as merged work; lists {lists}.")
    print("Rows that change (main result first, then with the extra exclusion):")
    changed_rows: dict[str, int] = {}
    max_corr, top_changes = 0.0, 0
    for name in QUERIES:
        main_rows = [r for r in base[name] if title in r or any(x in r for x in lists)]
        alt_rows = [r for r in alt[name] if title in r or any(x in r for x in lists)]
        changed = [(m, a) for m, a in zip(main_rows, alt_rows, strict=False) if m != a]
        print(f"== {name}: {len(changed)} of {len(main_rows)} rows change")
        for m, a in changed:
            print(f"  main {m}\n  alt  {a}")
        if len(main_rows) != len(alt_rows):
            print(f"  row count {len(main_rows)} -> {len(alt_rows)}")
        changed_rows[name] = len(changed) + abs(len(main_rows) - len(alt_rows))
        for m, a in changed:
            for i in CORR_COLUMNS.get(name, ()):
                if m[i] is not None and a[i] is not None:
                    max_corr = max(max_corr, abs(m[i] - a[i]))
            if name == "q06_metric_pairs" and m[5:] != a[5:]:
                top_changes += 1
    print(
        "summary: "
        + f"max_abs_correlation_change={max_corr:.4f} q06_top10_count_changes={top_changes} "
        + " ".join(f"{k}={v}" for k, v in changed_rows.items())
    )
    return 0


def provenance(args: list[str]) -> None:
    """The uniform result header: the check as the query, the export's data window, run date."""
    data = next(
        (ln[2:] for ln in EXPORT.read_text().splitlines() if ln.startswith("# data: ")), "data: ?"
    )
    print(f"# query: analysis/staying_power_check.py {' '.join(args)}".rstrip())
    print(f"# {data}")
    print(f"# run: {datetime.now(UTC).strftime('%Y-%m-%d')}")


def main() -> int:
    provenance(sys.argv[1:])
    if sys.argv[1:2] == ["--also-exclude"]:
        return sensitivity(sys.argv[2])
    runs = load_runs()
    names = sorted({r["show_title"] for r in runs if r["merged_work"]})
    print(f"runs exported: {len(runs)}; merged-work titles flagged: {names}")
    bad = sorted(set(names) - set(MERGED_WORK_TITLES))
    missing = sorted(set(MERGED_WORK_TITLES) - set(names))
    ok = not bad and not missing
    print(f"merged-work names outside the list: {bad}; listed names never flagged: {missing}")
    mine = compute(runs)
    for name in QUERIES:
        cols, rows = read_tsv(OUT_DIR / f"{name}.txt")
        saved = [tuple(map(_val, r)) for r in rows]
        diffs = [
            (s, m)
            for s, m in zip(saved, mine[name], strict=False)
            if not all(same(a, e) for a, e in zip(s, m, strict=True))
        ]
        if len(saved) != len(mine[name]):
            diffs.append((f"{len(saved)} rows saved", f"{len(mine[name])} rows recomputed"))
        print(f"{name}: {len(saved)} rows, {'MATCH' if not diffs else 'DIFFERENT'}")
        for d in diffs[:5]:
            print(f"  saved {d[0]}\n  check {d[1]}")
        ok = ok and not diffs
    ok = check_independent(runs) and ok
    print("ALL RECOMPUTED NUMBERS MATCH" if ok else "DIFFERENCES FOUND")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
