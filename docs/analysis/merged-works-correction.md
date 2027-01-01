# Correction (2026-12-31): seven names that each covered two works

Seven names in the global Top 10 each covered two different works: Aftermath, Dhamaka, Dragon, Kingdom, Noise, The Mummy and The Reunion. I had counted each as one run. The MEMO listed 6 of them as excluded; there are 7, and the seventh (The Reunion) was counted as one run. I now split a name where Netflix's own count of weeks in the Top 10 restarts at 1, and every number below is rerun on the same weeks (ending 2021-07-04 to 2026-12-06) and the same title matches as before.

Country lists: each country's weeks are split where that country's count restarts at 1. Each stretch goes to the global work of that name that most recently started by the stretch's first week. A second stretch for the same work in the same country is kept as its own work and counts toward no global run. For example, The Killer is one work in the global Top 10, but its count restarts in 83 countries. This changes only country reach, by at most 0.004.

The second works of Kingdom and Dhamaka have no IMDb start year, so they are not in the new releases against catalog titles comparison.

Sources: the saved query outputs in `docs/analysis/staying-power/results/` and `docs/analysis/release-cohorts/results/`.

## How long titles stay

| Number | Before | After |
|---|---|---|
| Runs used | 4,056 of 4,142 | 4,069 of 4,149 |
| Titles excluded as two works sharing a name | 6 | 0 |
| Median weeks, top fifth and bottom fifth by first-charted-week hours | 4 to 5 and 1 to 2 | 4 to 5 and 1 to 2 |
| Half-life against first-charted-week hours, Spearman ρ | −0.12 to −0.18 | −0.12 to −0.18 |
| Runs with a half-life, per list | 41% to 53% | 41% to 54% |
| Half-life's top set shares at most one run with a volume metric | 1 | 1 |
| TV mean weeks, non-English against English | 3.35 against 2.85 | 3.35 against 2.85 |
| TV median and 75th percentile | 2 and 4 | 2 and 4 |
| One-week runs, TV non-English against English | 23.4% against 39.0% | 23.4% against 39.1% |
| Weeks charted ρ, non-English TV against the other lists | 0.41 against 0.56 to 0.71 | 0.41 against 0.56 to 0.70 |
| Views drop-outs failing the runtime check, all TV | 54 of 399 | 53 of 398 |
| By period (before and from 2023-06-18): top fifth 4 to 5, bottom fifth 1 to 2; half-life ρ negative in every list | holds | holds |
| Country reach ρ with the other metrics (results page, 3 decimals) | for example 0.653, 0.626, −0.328 | 12 of 24 move by 0.001 to 0.004 (0.652, 0.622, −0.325); top sets unchanged |

## New releases against catalog titles

| Number | Before | After |
|---|---|---|
| Usable runs | 3,100 of 4,056 | 3,102 of 4,069 |
| English films ρ, catalog against new release | 0.23 against 0.72 | 0.23 against 0.72 |
| New-release films ρ, English and non-English | 0.72 and 0.71 | 0.72 and 0.71 |
| Catalog films ρ, English and non-English | 0.23 and 0.44 | 0.23 and 0.45 |
| Non-English films across the 4 sensitivity checks, catalog against new release | 0.30 to 0.64 against 0.69 to 0.72 | 0.30 to 0.65 against 0.69 to 0.71 |
| New-release ρ above catalog ρ, every list and check | 20 of 20 | 20 of 20 |
| Films one-week share, catalog (English and non-English) against new release | 54% and 64% against 25% and 28% | 54% and 63% against 25% and 28% |
| Top-fifth catalog films: median weeks against new releases; English films' hours range | 2 against 4; 10.6M to 42.8M against 33.1M to 148.7M | same |
| Top-fifth catalog films that left after one week | 21% to 35% | 16% to 35% |
| English TV ρ, new release against catalog | 0.68 against 0.34 | 0.68 against 0.34 |
| Non-English TV ρ, new release against catalog | 0.39 against 0.06 | 0.39 against 0.06 |
| TV catalog mean weeks (English and non-English) against new release | 3.31 and 4.23 against 2.83 and 3.42 | same |
| TV catalog runs, English and non-English | 67 and 47 | 67 and 47 |
| TV means from 2023-06-18: English catalog against new; non-English catalog against new | 2.65 against 2.71; 2.84 against 3.19 | same |
