# What a Netflix title's first charted week does and doesn't tell you

**Recommendation:** Don't judge a title by its first charted week alone. Report launch size and decay together; they measure different kinds of success.

## In short
- **Big launches last longer.** In all four lists, the top fifth of runs by hours in their first charted week stayed in the Top 10 for a median of 4 to 5 weeks; the bottom fifth stayed 1 to 2.
- **But they fade slightly faster.** Half-life falls as hours in the first charted week rise (Spearman ρ −0.12 to −0.18).
- **New releases and catalog titles differ.** A first charted week predicts weeks charted less for catalog titles than for new releases, in every list and every sensitivity check. Under the main rule, the gap is largest for English films (ρ 0.23 against 0.72).
- **Decay picks different winners.** Half-life's top set shares at most one run with any volume metric, in every list.

## How I tested it
I used Netflix's public global Top 10, weeks ending 2021-07-04 to 2026-12-06, in its four lists (films and TV, English and non-English). A run is one season in one list. A run's first charted week is its first week in the global Top 10, which may come long after the title's release. I used 4,069 of 4,149 runs, excluding runs cut off by the start or end of the data. Where two different works share a name, I split them where Netflix's own week count restarts at 1. I wrote three predictions on 2026-12-14, before running the analysis, and revised prediction 1 from "yes" to "no clear link" before the first query. Two did not hold up.

## What I found
- **Prediction 1 was wrong.** I expected the size of the first charted week to say nothing about staying power. It says a lot: bigger launches stay longer in every list.
- **"Burn hot, fade fast" is the shape, not the length.** Big launches lose a slightly larger share of viewing each week, yet still last longer.
- **Prediction 2 was half right.** I expected the metric to change the top 10 a lot. Hours in the first charted week, peak hours and total hours mostly agree on which runs are biggest; half-life does not, so the change is in staying power, not size.
- **Prediction 3 is not supported.** I expected English titles to stay longer. Each language has its own list, so this can't be tested cleanly. For TV, non-English seasons average 3.35 weeks against 2.85, with the same median (2) and 75th percentile (4), and fewer one-week runs (23.4% against 39.1%). Films are level. Non-English TV also has the weakest link between launch size and weeks charted (ρ 0.41, against 0.56 to 0.70 in the other lists).

**Correction (2026-12-23).** My first version tested drop-outs after June 2023 against the #10 title's hours. But from the week ending 2023-06-18, Netflix ranks by views, so a longer title can leave the chart with more hours than #10. I now compare views from that week on. 237 of 4,056 runs changed half-life status, and the half-life correlation moved from −0.11 to −0.19 to −0.16 to −0.18. The weeks-charted results did not change.

**Update (2026-12-24).** 54 TV runs whose runtime changed between weeks, or was 0, can't use the views test, so their half-life is now unknown. The half-life correlation is now −0.12 to −0.18.

**Correction (2026-12-31).** Seven names in the global Top 10 each covered two different works, and I had counted each as one run. I now split them where Netflix's own week count restarts at 1. This memo earlier listed 6 such names; there are 7. I use 4,069 of 4,149 runs (was 4,056 of 4,142). Runs with a half-life are 41% to 54% per list (was 41% to 53%); weeks charted ρ in the other lists is 0.56 to 0.70 (was 0.56 to 0.71); 53 of 398 views drop-outs fail the runtime check (was 54 of 399). For non-English films, catalog ρ is 0.45 (was 0.44), and 0.30 to 0.65 against 0.69 to 0.71 across the sensitivity checks (was 0.30 to 0.64 against 0.69 to 0.72). Top-fifth catalog films that left after one week: 16% to 35% (was 21% to 35%). The main results did not change. The [full before/after table](docs/analysis/merged-works-correction.md) lists every number in this memo, the README and the conclusions.

**Possible explanations, not tested here:** big launches may start far enough above the rest of the chart to stay on it while they fade; word of mouth may spread more slowly across countries for non-English TV.

**Limits:** only titles that reached a global Top 10; a series with several seasons counts once per season; about half the runs have a half-life (41% to 54% per list), and those had higher median hours in their first charted week in every list; these are correlations, not causes. I count a drop-out from a list ranked by views as a half-life only when the run's runtime is the same in every week, because only then does a fall to half in views mean a fall to half in hours: 53 of 398 such runs, all TV, failed that check and have no half-life.

**Sources:** full results and figures in `docs/analysis/staying-power-results.md`, and new releases against catalog titles in `docs/analysis/release-cohorts-results.md`; every number traces to a saved query output in `docs/analysis/staying-power/results/`; the dashboard runs with `make dashboard`.

This project uses Netflix's publicly published data and is not affiliated with Netflix.
