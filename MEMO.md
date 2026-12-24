# What a Netflix opening week does and doesn't tell you

**Recommendation:** Don't judge a title by its opening week alone. Report launch size and decay together; they measure different kinds of success.

## In short
- **Big launches last longer.** In all four lists, the top fifth of runs by week-one hours stayed in the Top 10 for a median of 4 to 5 weeks; the bottom fifth stayed 1 to 2.
- **But they fade slightly faster.** Half-life falls as week-one hours rise (Spearman ρ −0.11 to −0.19).
- **Decay picks different winners.** Half-life's top set shares at most one run with any volume metric, in every list.

## How I tested it
I used Netflix's public global Top 10, weeks ending 2021-07-04 to 2026-12-06, in its four lists (films and TV, English and non-English). A run is one season in one list. I used 4,056 of 4,142 runs, excluding runs cut off by the start or end of the data and 6 titles where two different works share a name. I wrote three predictions on 2026-12-14, before running the analysis (`docs/analysis/staying-power-predictions.md`). Two did not hold up. Before running it I changed prediction 1 from "yes" to "no clear link".

## What I found
- **Prediction 1 was wrong.** I expected opening size to say nothing about staying power. It says a lot: bigger launches stay longer in every list.
- **"Burn hot, fade fast" is the shape, not the length.** Big launches lose a slightly larger share of viewing each week, yet still last longer.
- **Prediction 2 was half right.** I expected the metric to change the top 10 a lot. Week-one, peak and total hours mostly agree on which runs are biggest; half-life does not, so the change is in staying power, not size.
- **Prediction 3 is not supported.** I expected English titles to stay longer. Each language has its own list, so this can't be tested cleanly. For TV, non-English seasons average 3.35 weeks against 2.85, with the same median (2) and 75th percentile (4), and fewer one-week runs (23.4% against 39.0%). Films are level. Non-English TV also has the weakest link between launch size and weeks charted (ρ 0.41, against 0.56 to 0.71 in the other lists).

**Possible explanations, not tested here:** big launches may start far enough above the rest of the chart to stay on it while they fade; word of mouth may spread more slowly across countries for non-English TV.

**Limits:** only titles that reached a global Top 10; a series with several seasons counts once per season; about half the runs have a half-life (42% to 54% per list), and those had higher median week-one hours in every list; these are correlations, not causes.

**Sources:** full results and figures in `docs/analysis/staying-power-results.md`; every number traces to a saved query output in `docs/analysis/staying-power/results/`; the dashboard runs with `make dashboard`.

This project uses Netflix's publicly published data and is not affiliated with Netflix.
