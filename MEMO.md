# What a Netflix title's first charted week does and doesn't tell you

**Recommendation:** Don't judge a title by its first charted week alone. Report launch size and decay together; they measure different kinds of success.

## In short
- **Big launches last longer.** In all four lists, the top fifth of runs by hours in their first charted week stayed in the Top 10 for a median of 4 to 5 weeks; the bottom fifth stayed 1 to 2.
- **But they fade slightly faster.** Half-life falls as hours in the first charted week rise (Spearman ρ −0.16 to −0.18).
- **New releases and catalog titles differ.** A first charted week predicts weeks charted much less for catalog films (ρ 0.23 and 0.44) than for new-release films (0.72 and 0.71). Even the biggest catalog films stayed a median of 2 weeks, against 4 for the biggest new releases.
- **Decay picks different winners.** Half-life's top set shares at most one run with any volume metric, in every list.

## How I tested it
I used Netflix's public global Top 10, weeks ending 2021-07-04 to 2026-12-06, in its four lists (films and TV, English and non-English). A run is one season in one list. A run's first charted week is its first week in the global Top 10, which may come long after the title's release. I used 4,056 of 4,142 runs, excluding runs cut off by the start or end of the data and 6 titles where two different works share a name. I wrote three predictions on 2026-12-14, before running the analysis, and revised prediction 1 from "yes" to "no clear link" before the first query. Two did not hold up.

## What I found
- **Prediction 1 was wrong.** I expected the size of the first charted week to say nothing about staying power. It says a lot: bigger launches stay longer in every list.
- **"Burn hot, fade fast" is the shape, not the length.** Big launches lose a slightly larger share of viewing each week, yet still last longer.
- **Prediction 2 was half right.** I expected the metric to change the top 10 a lot. Hours in the first charted week, peak hours and total hours mostly agree on which runs are biggest; half-life does not, so the change is in staying power, not size.
- **Prediction 3 is not supported.** I expected English titles to stay longer. Each language has its own list, so this can't be tested cleanly. For TV, non-English seasons average 3.35 weeks against 2.85, with the same median (2) and 75th percentile (4), and fewer one-week runs (23.4% against 39.0%). Films are level. Non-English TV also has the weakest link between launch size and weeks charted (ρ 0.41, against 0.56 to 0.71 in the other lists).

**Correction (2026-12-23).** My first version tested drop-outs after June 2023 against the #10 title's hours. But from the week ending 2023-06-18, Netflix ranks by views, so a longer title can leave the chart with more hours than #10. I now compare views from that week on. 237 of 4,056 runs changed half-life status, and the half-life correlation moved from −0.11 to −0.19 to −0.16 to −0.18. The weeks-charted results did not change.

**Possible explanations, not tested here:** big launches may start far enough above the rest of the chart to stay on it while they fade; word of mouth may spread more slowly across countries for non-English TV.

**Limits:** only titles that reached a global Top 10; a series with several seasons counts once per season; about half the runs have a half-life (42% to 53% per list), and those had higher median hours in their first charted week in every list; these are correlations, not causes.

**Sources:** full results and figures in `docs/analysis/staying-power-results.md`, and new releases against catalog titles in `docs/analysis/release-cohorts-results.md`; every number traces to a saved query output in `docs/analysis/staying-power/results/`; the dashboard runs with `make dashboard`.

This project uses Netflix's publicly published data and is not affiliated with Netflix.
