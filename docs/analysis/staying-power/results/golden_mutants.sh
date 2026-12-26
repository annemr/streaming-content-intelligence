#!/usr/bin/env bash
# Staying-power golden test: each mutant breaks one rule; the golden test must fail on it. Files are restored from git.
# Run from the repo root with Trino up:  bash docs/analysis/staying-power/results/golden_mutants.sh
set -u
# Each mutant ends with `git checkout -- <file>`, which would also drop uncommitted edits.
if ! git diff --quiet -- analysis docs/analysis; then
  echo "uncommitted changes in analysis/ or docs/analysis/: commit first"; exit 1
fi
Q=docs/analysis/staying-power/queries
T="uv run pytest -m dbt tests/integration/test_staying_power_golden.py -q -p no:cacheprovider"

mutant() {
  local name=$1 file=$2 from=$3 to=$4
  grep -qF -- "$from" "$file" || { echo "== $name: pattern not found, NOT RUN"; return; }
  # Literal replacement of the first occurrence (no regex).
  F="$from" R="$to" python3 -I -c 'import os,sys; p=sys.argv[1]; s=open(p).read();
open(p,"w").write(s.replace(os.environ["F"], os.environ["R"], 1))' "$file"
  echo "== $name ($file: '$from' -> '$to')"
  $T 2>&1 | tail -1
  git checkout -q -- "$file"
}

# 1. Merged-work titles not excluded from the included runs.
mutant m1-merged-kept analysis/staying_power.py "where not censored and not merged_work" "where not censored"
# 2. Kendall without the tie correction (tau-a denominator).
mutant m2-kendall-tau-a $Q/q04_q1_kendall.sql "(p.n0 - p.tied_x) as double) * (p.n0 - p.tied_y)" "p.n0 as double) * p.n0"
# 3. Ties not averaged in Spearman ranks.
mutant m3-spearman-no-ties $Q/q03_q1_spearman.sql "staying, x) - 1) / 2e0" "staying, x) - 1) * 0e0"
# 4. Top 10 by row_number: tied runs at the boundary dropped.
mutant m4-top10-row-number $Q/q06_metric_pairs.sql "rank() over (partition by list, idx_a, idx_b order by va desc)" "row_number() over (partition by list, idx_a, idx_b order by va desc, list)"
# 5. Quartiles without interpolation (lower value).
mutant m5-no-interpolation $Q/q10_weeks_by_list.sql "+ (1 + 0.25e0" "+ 0 * (1 + 0.25e0"
# 6. Bins by row_number, so tied hours can split across bins.
mutant m6-bins-row-number $Q/q05_q1_bins.sql "5 * (rank() over (partition by list order by week_one_hours)" "5 * (row_number() over (partition by list order by week_one_hours)"
# 7. Half-life status filter dropped (a too_few_weeks run with a half-life value counts).
mutant m7-no-status-filter $Q/q03_q1_spearman.sql "    where half_life_status in ('reached', 'dropout')" "    where true"
# 8. Column mix-up in the metric pairs: peak hours read from total hours.
mutant m8-peak-is-total $Q/q06_metric_pairs.sql "cast(peak_hours as double) as v" "cast(total_hours as double) as v"
# 9. Ties not counted in the top-value list (each value counted once).
mutant m9-ties-not-counted $Q/q11_half_life_top.sql "count(*) as runs" "count(distinct list) as runs"
# 10. Half-life status filter dropped in the conclusion shares.
mutant m10-shares-no-status-filter $Q/q12_conclusion_shares.sql "count_if(half_life_status in ('reached', 'dropout')) as with_half_life" "count(half_life_weeks) as with_half_life"
# Sensitivity split by first charted week (q13, q14), added 2026-12-24.
# 11. The switch week counted as before (<=).
mutant m11-q13-switch-week-before $Q/q13_sensitivity_period_spearman.sql "i.first_week_charted < date '2023-06-18'" "i.first_week_charted <= date '2023-06-18'"
# 12. The split one week early.
mutant m12-q13-split-one-week-early $Q/q13_sensitivity_period_spearman.sql "i.first_week_charted < date '2023-06-18'" "i.first_week_charted < date '2023-06-11'"
# 13. Half-life status filter dropped in the split.
mutant m13-q13-no-status-filter $Q/q13_sensitivity_period_spearman.sql "    where half_life_status in ('reached', 'dropout')" "    where true"
# 14. The switch week counted as before in the bins.
mutant m14-q14-switch-week-before $Q/q14_sensitivity_period_bins.sql "i.first_week_charted < date '2023-06-18'" "i.first_week_charted <= date '2023-06-18'"
# 15. Fifths over the whole list, not within each side of the switch.
mutant m15-q14-bins-whole-list $Q/q14_sensitivity_period_bins.sql "partition by first_charted, list order by week_one_hours" "partition by list order by week_one_hours"
git status --short -- analysis $Q
