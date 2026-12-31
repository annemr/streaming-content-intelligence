"""Golden rows for the metrics, written before any metric.

Status: derived by hand from the small made-up inputs below and the definitions in
docs/metrics.md, then hand-checked again with an independent check of every row. Two readings
were set with them: metric 1 keeps published views
when runtime is 0 or missing (C, D) and flags runtime_missing; metric 5 content-type share counts
rows with no title link (2024H1 film = 0.45). Nothing here comes from data or from the output of
any metric code.

Each case is independent: `given` holds the input rows (only the columns a metric reads), `expect`
the output rows. All titles, keys, countries and numbers are invented. Every expected value has its
derivation in a comment. Shares and half-lives are compared to 6 decimals.

Weeks used (all Sundays, Monday-to-Sunday weeks):
  W1 2024-01-07  W2 2024-01-14  W3 2024-01-21  W4 2024-01-28  W5 2024-02-04
  W6 2024-02-11  W7 2024-02-18  W8 2024-02-25  W9 2024-03-03  W10 2024-03-10
"""

W1, W2, W3, W4, W5 = "2024-01-07", "2024-01-14", "2024-01-21", "2024-01-28", "2024-02-04"
W6, W7, W8, W9, W10 = "2024-02-11", "2024-02-18", "2024-02-25", "2024-03-03", "2024-03-10"
M = 1_000_000

TV_EN, TV_NON, FILM_EN = "TV (English)", "TV (Non-English)", "Films (English)"
FILM_NON = "Films (Non-English)"


def c(country, week, rank, title, season):
    """A fct_title_week_country_rank row."""
    return {"country_iso2": country, "week_end": week, "weekly_rank": rank,
            "title_key": title, "season_key": season}  # fmt: skip


def h(period, title, content_type, hours, available_globally=True):
    """A fct_title_halfyear row."""
    return {"report_period": period, "title_key": title, "content_type": content_type,
            "hours_viewed": hours, "available_globally": available_globally}  # fmt: skip


def g(week, category, rank, title, season, hours, runtime=None, views=None, cum=None):
    """A fct_title_week_global row (only the columns the metrics read)."""
    return {
        "week_end": week,
        "category": category,
        "weekly_rank": rank,
        "title_key": title,
        "season_key": season,
        "weekly_hours_viewed": hours,
        "runtime_hours": runtime,
        "weekly_views": views,
        "cumulative_weeks_in_top_10": cum,
    }


# ---------------------------------------------------------------------------------------------
# 1. Runtime-normalized views: per (title, season, week); weekly_views as published, null only when
#    weekly_views is null; runtime_missing flags runtime 0 or null; from 2023-06-18; competition
#    rank within (week, list) over non-null values.
# ---------------------------------------------------------------------------------------------
VIEWS = {
    "given": {
        "fct_title_week_global": [
            # B: before 2023-06-18, even with views and a runtime -> no output row (early weeks a).
            g("2023-06-11", TV_EN, 1, "B", "B|na", 5 * M, runtime=5.0, views=1 * M),
            # E: the first week counted (boundary, 2023-06-18 >= 2023-06-18).
            g("2023-06-18", TV_NON, 1, "E", "E|na", 1_800_000, runtime=1.5, views=1_200_000),
            # Week W1, list TV (English), ranked by views (Netflix's rank from 2023-06-18; A and G
            # tie on views, and Netflix still gives distinct ranks): A, F, G have views;
            # C zero runtime; D no runtime. A has the most hours but ranks below F.
            # F: published views 6,200,000 although 10,000,000 / 1.6 = 6,250,000 -> published wins.
            g(W1, TV_EN, 1, "F", "F|s1", 10 * M, runtime=1.6, views=6_200_000),
            g(W1, TV_EN, 2, "A", "A|s1", 12 * M, runtime=2.0, views=6 * M),
            g(W1, TV_EN, 3, "G", "G|na", 9 * M, runtime=1.5, views=6 * M),
            g(W1, TV_EN, 4, "C", "C|s2", 3 * M, runtime=0.0, views=3_400_000),
            g(W1, TV_EN, 5, "D", "D|na", 2 * M, runtime=None, views=2 * M),
        ],
    },
    "expect": [
        # (week_end, category, title_key, season_key, runtime_normalized_views, views_rank,
        #  runtime_missing)
        # E: alone in its list and week -> rank 1.
        ("2023-06-18", TV_NON, "E", "E|na", 1_200_000, 1, False),
        # W1 TV (English): F 6.2M, A 6.0M, G 6.0M, C 3.4M, D 2.0M.
        # Competition rank: F 1; A and G tie at 2; C 4 (3 is skipped); D 5.
        ("2024-01-07", TV_EN, "F", "F|s1", 6_200_000, 1, False),
        ("2024-01-07", TV_EN, "A", "A|s1", 6_000_000, 2, False),
        ("2024-01-07", TV_EN, "G", "G|na", 6_000_000, 2, False),
        # C: runtime 0 -> published views kept, flagged.
        ("2024-01-07", TV_EN, "C", "C|s2", 3_400_000, 4, True),
        # D: runtime null -> published views kept, flagged.
        ("2024-01-07", TV_EN, "D", "D|na", 2_000_000, 5, True),
        # B: no row (week 2023-06-11 is before 2023-06-18).
    ],
}

# ---------------------------------------------------------------------------------------------
# 2. Weeks charted: per (title, season) in the global list; all weeks, gaps included; running count
#    recomputed; flags for the first and last week of the data window (here W1 and W9).
# ---------------------------------------------------------------------------------------------
WEEKS = {
    "given": {
        "fct_title_week_global": [
            # Q: charting in W1 (the window's first week); Netflix counts 4, 5 (earlier weeks).
            g(W1, TV_EN, 1, "Q", "Q|s1", 5 * M, cum=4),
            g(W2, TV_EN, 1, "Q", "Q|s1", 4 * M, cum=5),
            # R season 1: W2, W3, then a gap (W4, W5), then W6, W7.
            g(W2, TV_EN, 2, "R", "R|s1", 3 * M, cum=1),
            g(W3, TV_EN, 1, "R", "R|s1", 3 * M, cum=2),
            g(W6, TV_EN, 1, "R", "R|s1", 2 * M, cum=3),
            g(W7, TV_EN, 1, "R", "R|s1", 2 * M, cum=4),
            # P: W3, W4, W5, no gap.
            g(W3, TV_EN, 2, "P", "P|na", 2 * M, cum=1),
            g(W4, TV_EN, 1, "P", "P|na", 2 * M, cum=2),
            g(W5, TV_EN, 2, "P", "P|na", 1 * M, cum=3),
            # T: one week; Netflix's field says 2 (a disagreement to be listed).
            g(W5, TV_EN, 1, "T", "T|na", 3 * M, cum=2),
            # S: W8, W9 (W9 is the window's last week).
            g(W8, TV_EN, 1, "S", "S|na", 6 * M, cum=1),
            g(W9, TV_EN, 1, "S", "S|na", 5 * M, cum=2),
            # R season 2: a separate run (unit a), only W9.
            g(W9, TV_EN, 2, "R", "R|s2", 4 * M, cum=1),
        ],
    },
    "expect": [
        # (title_key, season_key, weeks_charted, charting_in_first_week, charting_in_last_week)
        ("Q", "Q|s1", 2, True, False),  # W1, W2; in W1
        ("R", "R|s1", 4, False, False),  # W2, W3, W6, W7: 4 weeks, the gap is not counted
        ("P", "P|na", 3, False, False),  # W3, W4, W5
        ("T", "T|na", 1, False, False),  # W5
        ("S", "S|na", 2, False, True),  # W8, W9; in W9
        ("R", "R|s2", 1, False, True),  # W9; separate from R|s1
    ],
    # Per row: (week_end, title_key, season_key, cumulative_weeks_recomputed)
    "expect_running": [
        (W1, "Q", "Q|s1", 1),
        (W2, "Q", "Q|s1", 2),
        (W2, "R", "R|s1", 1),
        (W3, "R", "R|s1", 2),
        (W6, "R", "R|s1", 3),  # the gap does not reset or skip the count
        (W7, "R", "R|s1", 4),
        (W3, "P", "P|na", 1),
        (W4, "P", "P|na", 2),
        (W5, "P", "P|na", 3),
        (W5, "T", "T|na", 1),
        (W8, "S", "S|na", 1),
        (W9, "S", "S|na", 2),
        (W9, "R", "R|s2", 1),
    ],
    # The difference listing: (week_end, title_key, season_key, netflix, recomputed)
    "expect_differences": [
        (W1, "Q", "Q|s1", 4, 1),
        (W2, "Q", "Q|s1", 5, 2),
        (W5, "T", "T|na", 2, 1),
    ],
}

# ---------------------------------------------------------------------------------------------
# 3. Decay half-life: per (title, season) run, within its list; data window W1..W10.
#    Z (TV (English)) and Y (Films (English)) hold rank 10 in every week: their hours are the
#    rank-10 hours used by the drop-out rule. Every other row's hours are >= the rank-10 hours in
#    its week and list, so the ranks are consistent.
# ---------------------------------------------------------------------------------------------
Z_HOURS = {w: 1 * M for w in (W1, W2, W3, W4, W5, W6, W7, W8, W9, W10)}
Y_HOURS = {W1: 1 * M, W2: 1 * M, W3: 1 * M, W4: 5_500_000, W5: 1 * M,
           W6: 4 * M, W7: 4_500_000, W8: 1 * M, W9: 1 * M, W10: 1 * M}  # fmt: skip

HALF_LIFE = {
    "given": {
        "fct_title_week_global": [
            *[g(w, TV_EN, 10, "Z", "Z|na", h) for w, h in Z_HOURS.items()],
            *[g(w, FILM_EN, 10, "Y", "Y|na", h) for w, h in Y_HOURS.items()],
            # A (TV): W2 8M, W3 10M (peak), W4 7M, W5 4M, W6 3M; out from W7.
            g(W2, TV_EN, 1, "A", "A|s1", 8 * M),
            g(W3, TV_EN, 1, "A", "A|s1", 10 * M),
            g(W4, TV_EN, 1, "A", "A|s1", 7 * M),
            g(W5, TV_EN, 1, "A", "A|s1", 4 * M),
            g(W6, TV_EN, 3, "A", "A|s1", 3 * M),
            # B (TV): W3 6M (peak), W4 3M (exactly half).
            g(W3, TV_EN, 2, "B", "B|na", 6 * M),
            g(W4, TV_EN, 2, "B", "B|na", 3 * M),
            # C (Films): W4 9M (peak), W5 6M; out in W6, where Y (rank 10) has 4M.
            g(W4, FILM_EN, 1, "C", "C|na", 9 * M),
            g(W5, FILM_EN, 2, "C", "C|na", 6 * M),
            # D (Films): W5 8M (peak), W6 5M; out in W7, where Y has 4.5M.
            g(W5, FILM_EN, 1, "D", "D|na", 8 * M),
            g(W6, FILM_EN, 1, "D", "D|na", 5 * M),
            # E (Films): W2 10M (peak), W3 6M; out in W4 (Y 5.5M); back in W5 with 2M.
            g(W2, FILM_EN, 1, "E", "E|na", 10 * M),
            g(W3, FILM_EN, 1, "E", "E|na", 6 * M),
            g(W5, FILM_EN, 3, "E", "E|na", 2 * M),
            # F (TV): one week only, W6 7M.
            g(W6, TV_EN, 1, "F", "F|na", 7 * M),
            # G (TV): W9 8M, W10 3M (W10 is the window's last week).
            g(W9, TV_EN, 1, "G", "G|na", 8 * M),
            g(W10, TV_EN, 1, "G", "G|na", 3 * M),
            # H (TV): W6 5M, W7 5M (tied peak), W8 2M; out from W9.
            g(W6, TV_EN, 2, "H", "H|na", 5 * M),
            g(W7, TV_EN, 1, "H", "H|na", 5 * M),
            g(W8, TV_EN, 1, "H", "H|na", 2 * M),
            # Derived by hand like the rows above.
            # J (Films): W8 2M, W9 8M (peak, the last charted week); out in W10, where Y has 1M.
            g(W8, FILM_EN, 2, "J", "J|na", 2 * M),
            g(W9, FILM_EN, 1, "J", "J|na", 8 * M),
            # N (Films, Non-English): W3 8M (peak), W4 6M; out in W5. No rank-10 row exists in
            # Films (Non-English) in W5 (N is the only title in that list).
            g(W3, FILM_NON, 1, "N", "N|na", 8 * M),
            g(W4, FILM_NON, 1, "N", "N|na", 6 * M),
        ],
    },
    "expect": [
        # (title_key, season_key, half_life_weeks, status)
        # A: P = 10M (W3), H = 5M. Window W3..W6. W4 7M > H; W5 4M <= H: k = 2.
        #    (2 - 1) + (7M - 5M) / (7M - 4M) = 1 + 2/3 = 1.666667.
        ("A", "A|s1", 1.666667, "reached"),
        # B: P = 6M (W3), H = 3M. W4 3M <= H: k = 1. (1 - 1) + (6M - 3M) / (6M - 3M) = 1.0.
        ("B", "B|na", 1.0, "reached"),
        # C: P = 9M (W4), H = 4.5M. W5 6M > H; exit week W6 (e = 2). Rank 10 in Films in W6:
        #    Y 4M <= 4.5M -> dropout, half-life = e = 2.0.
        ("C", "C|na", 2.0, "dropout"),
        # D: P = 8M (W5), H = 4M. W6 5M > H; exit week W7. Y in W7: 4.5M > 4M -> null.
        ("D", "D|na", None, "dropout_unknown"),
        # E: P = 10M (W2), H = 5M. W3 6M > H; exit week W4 (gaps a: stop at the first exit, so
        #    W5's 2M is not used). Y in W4: 5.5M > 5M -> null. (Using W5 would wrongly give
        #    1 + (6 - 5) / (6 - 2) = 1.25 at k = 2: a gap that does not stop the window shows here.)
        ("E", "E|na", None, "dropout_unknown"),
        # F: weeks_charted 1 < 2 -> not reported.
        ("F", "F|na", None, "too_few_weeks"),
        # G: in the list in W10, the window's last week -> censored, excluded (even though
        #    W10 3M <= 4M would give a value).
        ("G", "G|na", None, "censored"),
        # H: tied peak 5M in W6 and W7; the earliest (W6) is the peak. H = 2.5M. W7 5M > H;
        #    W8 2M <= H: k = 2. (2 - 1) + (5M - 2.5M) / (5M - 2M) = 1 + 2.5/3 = 1.833333.
        #    (Taking W7 as the peak would give 0 + 2.5/3 = 0.833333.)
        ("H", "H|na", 1.833333, "reached"),
        # Z and Y: in the list in W1 (and W10) -> censored.
        ("Z", "Z|na", None, "censored"),
        ("Y", "Y|na", None, "censored"),
        # J: P = 8M (W9), H = 4M. No week after the peak; exit week W10 (e = 1), inside the window
        #    (J's last week W9 is not the window's last, so not censored). Rank 10 in Films in W10:
        #    Y 1M <= 4M -> dropout, half-life = e = 1.0.
        ("J", "J|na", 1.0, "dropout"),
        # N: P = 8M (W3), H = 4M. W4 6M > H; exit week W5 (e = 2). No rank-10 row in its list in
        #    W5 -> null, dropout_unknown. (Treating the missing row as 0 hours
        #    would wrongly give dropout 2.0.)
        ("N", "N|na", None, "dropout_unknown"),
    ],
}


# The case above is the hours regime: Netflix ranked the global lists by hours up to the week
# ending 2023-06-11 and by views from the week ending 2023-06-18 (docs/metrics.md, metric 3). Its
# rows are placed in 2022, before the switch, by moving W1..W10 to the ten Sundays from 2022-01-02.
_HOURS_WEEKS = dict(
    zip(
        (W1, W2, W3, W4, W5, W6, W7, W8, W9, W10),
        ("2022-01-02", "2022-01-09", "2022-01-16", "2022-01-23", "2022-01-30",
         "2022-02-06", "2022-02-13", "2022-02-20", "2022-02-27", "2022-03-06"),
        strict=True,
    )
)  # fmt: skip
for _row in HALF_LIFE["given"]["fct_title_week_global"]:
    _row["week_end"] = _HOURS_WEEKS[_row["week_end"]]

# ---------------------------------------------------------------------------------------------
# 3b. Decay half-life across the switch to views. Data window V1..V10; V1..V4 are ranked by hours
#     (no weekly_views), V5..V10 by views. "Reached" still compares hours; only the drop-out test
#     changes: by views when the exit week is V5 or later, against half the run's highest weekly
#     views (null when any of the run's weeks has no views). A views drop-out also needs the run's
#     runtime to be one nonzero value in every week: views falling to half shows hours falling to
#     half only then; otherwise dropout_unknown (QA, QZ, QN). The runtime check does not touch
#     hours-ranked drop-outs (HV) or "reached" (RV).
#     Z (TV (English)) and Y (Films (English)) hold rank 10 in every week; X holds rank 10 in
#     TV (Non-English) in V8 only. Rows are rank-ordered by hours in V1..V4 and by views from V5.
# ---------------------------------------------------------------------------------------------
V1, V2, V3, V4 = "2023-05-21", "2023-05-28", "2023-06-04", "2023-06-11"
V5, V6, V7, V8 = "2023-06-18", "2023-06-25", "2023-07-02", "2023-07-09"
V9, V10 = "2023-07-16", "2023-07-23"


def _z(week, hours, views):
    return g(week, TV_EN, 10, "Z", "Z|na", hours, views=views)


def _y(week, hours, views):
    return g(week, FILM_EN, 10, "Y", "Y|na", hours, views=views)


HALF_LIFE_VIEWS = {
    "given": {
        "fct_title_week_global": [
            # Z: 1M hours in every week; 500k views from V5; in V4 3.5M hours; in V5 3M hours and
            # 1M views; in V8 3M hours and 2.5M views.
            _z(V1, 1 * M, None),
            _z(V2, 1 * M, None),
            _z(V3, 1 * M, None),
            _z(V4, 3_500_000, None),
            _z(V5, 3 * M, 1 * M),
            _z(V6, 1 * M, 500_000),
            _z(V7, 1 * M, 500_000),
            _z(V8, 3 * M, 2_500_000),
            _z(V9, 1 * M, 500_000),
            _z(V10, 1 * M, 500_000),
            # Y: 1M hours in every week, 500k views from V5; in V8 5M hours and 1.75M views.
            _y(V1, 1 * M, None),
            _y(V2, 1 * M, None),
            _y(V3, 1 * M, None),
            _y(V4, 1 * M, None),
            _y(V5, 1 * M, 500_000),
            _y(V6, 1 * M, 500_000),
            _y(V7, 1 * M, 500_000),
            _y(V8, 5 * M, 1_750_000),
            _y(V9, 1 * M, 500_000),
            _y(V10, 1 * M, 500_000),
            # T (TV): V2 8M (peak), V3 5M; out in V4, the last week ranked by hours (Z 3.5M).
            g(V2, TV_EN, 1, "T", "T|na", 8 * M),
            g(V3, TV_EN, 2, "T", "T|na", 5 * M),
            # S (TV): V3 8M (peak), V4 6M; out in V5, the first week ranked by views (Z: 3M hours,
            # 1M views). S has no views: both its weeks are before the switch.
            g(V3, TV_EN, 1, "S", "S|na", 8 * M),
            g(V4, TV_EN, 1, "S", "S|na", 6 * M),
            # R (TV), a longer title leaving a views-ranked list: V6 8M hours, 4M views (peak);
            # V7 6M hours, 3M views;
            # out in V8, where Z has 3M hours but 2.5M views. Out of a views-ranked list, R had
            # fewer views than Z in V8, but its hours may still be above Z's 3M: 2.4M views of a
            # 2-hour title are 4.8M hours, more than half R's peak (4M).
            # Runtime 2.0 in both weeks. (R, U and W got a runtime when the runtime check was
            # added: without one the check alone makes them dropout_unknown, and the mutants
            # they were written for survived.)
            g(V6, TV_EN, 1, "R", "R|na", 8 * M, runtime=2.0, views=4 * M),
            g(V7, TV_EN, 1, "R", "R|na", 6 * M, runtime=2.0, views=3 * M),
            # Q (Films): V6 9M hours, 3M views (the hours peak); V7 7M hours, 3.5M views (the views
            # peak); out in V8, where Y has 5M hours and 1.75M views.
            # Runtime 2.5 in both weeks (the same in every week, so the runtime check passes).
            g(V6, FILM_EN, 5, "Q", "Q|na", 9 * M, runtime=2.5, views=3 * M),
            g(V7, FILM_EN, 1, "Q", "Q|na", 7 * M, runtime=2.5, views=3_500_000),
            # QA, QZ, QN (Films): each V6 9M hours, 3.5M views (both peaks); V7 7M hours, 3M
            # views; out in V8, where Y has 1.75M views. Runtime: QA 2.5 then 2.3 (varies); QZ 0
            # in both weeks; QN 2.5 then missing.
            g(V6, FILM_EN, 2, "QA", "QA|na", 9 * M, runtime=2.5, views=3_500_000),
            g(V7, FILM_EN, 2, "QA", "QA|na", 7 * M, runtime=2.3, views=3 * M),
            g(V6, FILM_EN, 3, "QZ", "QZ|na", 9 * M, runtime=0.0, views=3_500_000),
            g(V7, FILM_EN, 3, "QZ", "QZ|na", 7 * M, runtime=0.0, views=3 * M),
            g(V6, FILM_EN, 4, "QN", "QN|na", 9 * M, runtime=2.5, views=3_500_000),
            g(V7, FILM_EN, 4, "QN", "QN|na", 7 * M, runtime=None, views=3 * M),
            # RV (Films): V6 8M hours, 4M views, runtime 2.0; V7 3M hours, 2M views, runtime 1.5.
            # (V6 ranks by views: RV 4M, QA, QZ, QN 3.5M, Q 3M; V7: Q 3.5M, QA, QZ, QN 3M, RV 2M.)
            g(V6, FILM_EN, 1, "RV", "RV|na", 8 * M, runtime=2.0, views=4 * M),
            g(V7, FILM_EN, 5, "RV", "RV|na", 3 * M, runtime=1.5, views=2 * M),
            # HV (Films), before the switch: V2 8M hours, runtime 2.0; V3 5M hours, runtime 2.5;
            # out in V4, ranked by hours (Y 1M).
            g(V2, FILM_EN, 1, "HV", "HV|na", 8 * M, runtime=2.0),
            g(V3, FILM_EN, 1, "HV", "HV|na", 5 * M, runtime=2.5),
            # U (TV, Non-English): V6 8M hours, 4M views (peak); V7 6M hours, 3M views; out in V8,
            # where X (rank 10) has 1M hours and no views.
            # Runtime 2.0 in both weeks.
            g(V6, TV_NON, 1, "U", "U|na", 8 * M, runtime=2.0, views=4 * M),
            g(V7, TV_NON, 1, "U", "U|na", 6 * M, runtime=2.0, views=3 * M),
            g(V8, TV_NON, 10, "X", "X|na", 1 * M),
            # W (Films), a run across the switch: V4 8M (peak, no views); V5 6M hours, 2M views;
            # out in V6, where Y has 1M hours and 500k views.
            # Runtime 3.0 in both weeks. Real data has no runtime before 2023-06-18 (a week has
            # views exactly when it has a runtime), so there the runtime check alone already
            # makes W dropout_unknown; the V4 runtime keeps the missing-peak-views rule tested.
            g(V4, FILM_EN, 1, "W", "W|na", 8 * M, runtime=3.0),
            g(V5, FILM_EN, 1, "W", "W|na", 6 * M, runtime=3.0, views=2 * M),
            # K (Films, Non-English): V5 6M hours, 4M views (the views peak, before the hours
            # peak); V6 8M hours, 2M views (the hours peak); V7 5M hours, 1.5M views; out in V8,
            # where L (rank 10) has 1M hours and 1.8M views.
            # Runtime 1.5 in all three weeks.
            g(V5, FILM_NON, 1, "K", "K|na", 6 * M, runtime=1.5, views=4 * M),
            g(V6, FILM_NON, 1, "K", "K|na", 8 * M, runtime=1.5, views=2 * M),
            g(V7, FILM_NON, 1, "K", "K|na", 5 * M, runtime=1.5, views=1_500_000),
            g(V8, FILM_NON, 10, "L", "L|na", 1 * M, views=1_800_000),
        ],
    },
    "expect": [
        # (title_key, season_key, half_life_weeks, status)
        # T: P = 8M (V2), H = 4M. V3 5M > H; exit week V4 (e = 2), ranked by hours.
        #    Z 3.5M hours <= 4M -> dropout 2.0. (Judging V4 by views would give dropout_unknown:
        #    no views exist before the switch.)
        ("T", "T|na", 2.0, "dropout"),
        # S: P = 8M (V3), H = 4M. V4 6M > H; exit week V5 (e = 2), ranked by views. S's weeks have
        #    no views, so its peak views are missing -> dropout_unknown. (The hours test would
        #    wrongly give dropout 2.0: Z 3M <= 4M.)
        ("S", "S|na", None, "dropout_unknown"),
        # R: P = 8M (V6), H = 4M. V7 6M > H; exit week V8 (e = 2), ranked by views. Peak views
        #    4M, half 2M; Z 2.5M views > 2M -> dropout_unknown. (The hours test would wrongly give
        #    dropout 2.0: Z 3M hours <= 4M.) Runtime 2.0 in both weeks: the check passes.
        ("R", "R|na", None, "dropout_unknown"),
        # Q: P = 9M (V6), H = 4.5M. V7 7M > H; exit week V8 (e = 2), ranked by views. Peak views
        #    3.5M (V7), half 1.75M; Y 1.75M, exactly half, <= 1.75M -> dropout 2.0. (The hours
        #    test would give dropout_unknown: Y 5M > 4.5M. Taking the views of the hours-peak
        #    week, 3M, half 1.5M, would also give dropout_unknown: 1.75M > 1.5M; and so would a
        #    strict "below half": 1.75M is not < 1.75M.)
        #    Runtime 2.5 in both weeks -> the runtime check passes.
        ("Q", "Q|na", 2.0, "dropout"),
        # QA: P = 9M (V6), H = 4.5M. V7 7M > H; exit week V8 (e = 2), ranked by views. Peak views
        #    3.5M, half 1.75M; Y 1.75M <= 1.75M, so the views test alone gives dropout 2.0. But
        #    the runtime is 2.5 in V6 and 2.3 in V7 -> dropout_unknown.
        ("QA", "QA|na", None, "dropout_unknown"),
        # QZ: as QA, with runtime 0 in both weeks: one value, but 0 -> dropout_unknown. (A test
        #    of "distinct runtimes = 1" alone would wrongly give dropout 2.0.)
        ("QZ", "QZ|na", None, "dropout_unknown"),
        # QN: as QA, with runtime 2.5 in V6 and missing in V7 -> dropout_unknown. (A count of
        #    distinct non-null runtimes alone sees one value and would wrongly give dropout 2.0.)
        ("QN", "QN|na", None, "dropout_unknown"),
        # RV: P = 8M (V6), H = 4M. V7 3M <= H at k = 1 -> reached:
        #    (1 - 1) + (8M - 4M) / (8M - 3M) = 0.8. The runtime varies (2.0, 1.5), but "reached"
        #    compares hours, so the runtime check does not apply.
        ("RV", "RV|na", 0.8, "reached"),
        # HV: P = 8M (V2), H = 4M. V3 5M > H; exit week V4 (e = 2), ranked by hours; Y 1M <= 4M
        #    -> dropout 2.0. The runtime varies (2.0, 2.5), but the exit week is ranked by hours,
        #    so the runtime check does not apply.
        ("HV", "HV|na", 2.0, "dropout"),
        # U: P = 8M (V6), H = 4M. V7 6M > H; exit week V8 (e = 2), ranked by views. X has no
        #    views -> dropout_unknown. (The hours test would give dropout 2.0: X 1M <= 4M; counting
        #    X's missing views as 0 would too, since U's runtime, 2.0 in both weeks, passes.)
        ("U", "U|na", None, "dropout_unknown"),
        # W: P = 8M (V4), H = 4M. V5 6M > H; exit week V6 (e = 2), ranked by views. W's V4 has no
        #    views, so its peak views are missing -> dropout_unknown. (The highest views W has, 2M
        #    in V5, half 1M, would wrongly give dropout 2.0: Y 500k <= 1M; so would the hours
        #    test: Y 1M <= 4M. W's runtime, 3.0 in both weeks, passes the check, so only the
        #    missing peak views decide.)
        ("W", "W|na", None, "dropout_unknown"),
        # K: P = 8M (V6), H = 4M. V7 5M > H; exit week V8 (e = 2), ranked by views. Peak views
        #    over the whole run: 4M (V5, before the hours peak), half 2M; L 1.8M <= 2M -> dropout
        #    2.0. (The highest views from the hours peak on, 2M, half 1M, would wrongly give
        #    dropout_unknown: 1.8M > 1M.) Runtime 1.5 in all three weeks -> the check passes.
        ("K", "K|na", 2.0, "dropout"),
        # L: one week only -> too_few_weeks.
        ("L", "L|na", None, "too_few_weeks"),
        # X: one week only -> too_few_weeks. Z and Y: in the list in V1 and V10 -> censored.
        ("X", "X|na", None, "too_few_weeks"),
        ("Z", "Z|na", None, "censored"),
        ("Y", "Y|na", None, "censored"),
    ],
}

# ---------------------------------------------------------------------------------------------
# 4. Country reach: per (title, season); distinct countries over the whole run, any rank 1-10,
#    country-only runs included; shown "n of <dim_country rows>" (94 on real data; 4 here).
# ---------------------------------------------------------------------------------------------
REACH = {
    "given": {
        "dim_country": [{"country_iso2": c} for c in ("US", "GB", "IN", "BR")],
        "fct_title_week_country_rank": [
            # (country_iso2, week_end, weekly_rank, title_key, season_key)
            c("US", W1, 1, "K", "K|s1"),
            c("US", W2, 3, "K", "K|s1"),
            c("GB", W1, 10, "K", "K|s1"),
            c("IN", W3, 5, "K", "K|s2"),
            c("BR", W1, 2, "L", "L|na"),
            c("BR", W2, 2, "L", "L|na"),
            c("IN", W2, 7, "L", "L|na"),
            c("US", W2, 9, "L", "L|na"),
        ],
        "fct_title_week_global": [
            g(W1, TV_EN, 1, "K", "K|s1", 9 * M),
            g(W1, TV_EN, 2, "M", "M|na", 8 * M),  # global only: never in a country list
        ],
    },
    "expect": [
        # (title_key, season_key, country_reach, countries_listed)
        ("K", "K|s1", 2, 4),  # US (twice) and GB (rank 10 counts): 2 distinct countries
        ("K", "K|s2", 1, 4),  # IN; a separate season is a separate run
        ("L", "L|na", 3, 4),  # BR (twice), IN, US; only in country lists, still included
        ("M", "M|na", 0, 4),  # global only -> 0
    ],
}

# ---------------------------------------------------------------------------------------------
# 5. Catalog share: per half-year report; denominator = sum of all rows' hours in the period;
#    title share (all seasons of a title; rows with no title link only in the denominator) and
#    content-type share (every row, so a period's shares sum to 1); available_globally = false
#    included; competition rank on title share.
# ---------------------------------------------------------------------------------------------
SHARE = {
    "given": {
        "fct_title_halfyear": [
            # (report_period, title_key, content_type, hours_viewed, available_globally)
            h("2024H1", "T1", "tv", 3 * M),
            h("2024H1", "T1", "tv", 1 * M),
            h("2024H1", "T2", "film", 2 * M, available_globally=False),
            h("2024H1", "T3", "film", 2 * M),
            h("2024H1", "T4", "tv", 1_500_000),
            h("2024H1", None, "film", 500_000),
            h("2024H2", "T1", "tv", 1 * M),
            h("2024H2", "T5", "tv", 1 * M),
            # A period with no content type on any row
            # (as in the real 2023H1).
            h("2023H1", "T6", None, 3 * M),
            h("2023H1", "T7", None, 1 * M),
        ],
    },
    # 2024H1: D = 3 + 1 + 2 + 2 + 1.5 + 0.5 = 10M. 2024H2: D = 1 + 1 = 2M.
    "expect_title": [
        # (report_period, title_key, title_share, title_share_rank)
        ("2024H1", "T1", 0.4, 1),  # (3M + 1M) / 10M, both seasons
        ("2024H1", "T2", 0.2, 2),  # 2M / 10M; not available globally, still included
        ("2024H1", "T3", 0.2, 2),  # tie with T2 -> same rank 2
        ("2024H1", "T4", 0.15, 4),  # 1.5M / 10M; rank 4 (3 is skipped)
        ("2024H2", "T1", 0.5, 1),  # 1M / 2M; periods are separate
        ("2024H2", "T5", 0.5, 1),
        # 2023H1: D = 3M + 1M = 4M. Title share does not need a content type.
        ("2023H1", "T6", 0.75, 1),  # 3M / 4M
        ("2023H1", "T7", 0.25, 2),  # 1M / 4M
        # The row with no title link gets no title row.
    ],
    "expect_content_type": [
        # (report_period, content_type, content_type_share)
        ("2024H1", "tv", 0.55),  # (3M + 1M + 1.5M) / 10M
        ("2024H1", "film", 0.45),  # (2M + 2M + 0.5M) / 10M; the unlinked film row counts
        ("2024H2", "tv", 1.0),  # 2M / 2M
        # 2023H1: no content type on any row -> no content-type share rows for 2023H1.
    ],
}

# ---------------------------------------------------------------------------------------------
# 6. Weekly hours viewed: Netflix's published
#    weekly_hours_viewed as is, one row per (week, list, rank), that is one (title, season) in one
#    week of one list. Every week counts (no 2023-06-18 cut, unlike views); a week a run is not in
#    the list has no row (no zero filled in). Derived by hand before
#    the model was written.
# ---------------------------------------------------------------------------------------------
WEEKLY_HOURS = {
    "given": {
        "fct_title_week_global": [
            # P: TV (English), in the list W1 to W3, out in W4, back in W5 (a gap).
            g(W1, TV_EN, 1, "P", "P|s1", 10 * M),
            g(W2, TV_EN, 1, "P", "P|s1", 6 * M),
            g(W3, TV_EN, 2, "P", "P|s1", 2 * M),
            g(W5, TV_EN, 1, "P", "P|s1", 1 * M),
            # R: above P in W3 (hours order follows rank).
            g(W3, TV_EN, 1, "R", "R|s2", 3 * M),
            # Q: a film in another list, same weeks as P.
            g(W1, FILM_EN, 1, "Q", "Q|na", 4 * M),
            g(W2, FILM_EN, 1, "Q", "Q|na", 4 * M),
            # S: a week before 2023-06-18; kept, since hours were published then too.
            g("2023-06-11", TV_NON, 1, "S", "S|na", 700_000),
        ],
    },
    "expect": [
        # (week_end, category, title_key, season_key, weekly_hours_viewed)
        # P: the four charted weeks, hours as given; no W4 row (the gap is not filled with 0).
        ("2024-01-07", TV_EN, "P", "P|s1", 10_000_000),
        ("2024-01-14", TV_EN, "P", "P|s1", 6_000_000),
        ("2024-01-21", TV_EN, "P", "P|s1", 2_000_000),
        ("2024-02-04", TV_EN, "P", "P|s1", 1_000_000),
        # R: its one week.
        ("2024-01-21", TV_EN, "R", "R|s2", 3_000_000),
        # Q: two weeks in Films (English), not mixed with P although the weeks are the same.
        ("2024-01-07", FILM_EN, "Q", "Q|na", 4_000_000),
        ("2024-01-14", FILM_EN, "Q", "Q|na", 4_000_000),
        # S: kept, although before 2023-06-18.
        ("2023-06-11", TV_NON, "S", "S|na", 700_000),
    ],
}


# ---------------------------------------------------------------------------------------------
# 8. Works (written before the split code). Global: a key's weeks split into works where
#    Netflix's running count is 1 in a week after the key's first week. Work 1 keeps the season
#    key; work n > 1 gets sip_key('work', season key, n).
#    Country (rule decided 2026-12-31, rows added before its code): each country's weeks of a key
#    split into stretches at that country's own restarts (in one week, a row whose count goes on
#    comes before a row at 1, then the better rank). A stretch goes to the global work that most
#    recently started by the stretch's first week (work 1 if none has started yet). If that work
#    already owns an earlier stretch in the same country, the stretch is a country-only work:
#    work_number NULL, key sip_key('country work', season key, country, stretch), no global run.
#    A key that never charts globally keeps its season key. Inputs are staging rows; the key
#    strings are computed here from the key definitions in dbt/macros/marts.sql.
# ---------------------------------------------------------------------------------------------
def _sip(*parts) -> str:
    from hashlib import md5

    return md5(chr(31).join("" if p is None else str(p) for p in parts).encode()).hexdigest()


def _title(show, ctype, lang):
    return _sip("top10", show, ctype, lang)


def _season(title_key, season):
    return _sip(title_key, "n/a") if season is None else _sip("season", title_key, season)


def _work(season_key, n):
    return season_key if n == 1 else _sip("work", season_key, n)


def _country_work(season_key, country, stretch):
    """A country-only work: a country stretch whose global work already owns an earlier stretch."""
    return _sip("country work", season_key, country, stretch)


def sg(week, category, rank, show, ctype, lang, cum, season=None):
    """A stg_netflix_top10_global row (the columns the fact table reads)."""
    return {"week": week, "category": category, "weekly_rank": rank, "show_title": show,
            "content_type": ctype, "language_group": lang, "season_title": season,
            "weekly_hours_viewed": 1 * M, "runtime_hours": None, "weekly_views": None,
            "cumulative_weeks_in_top_10": cum}  # fmt: skip


def sc(country, week, rank, show, ctype, cum, season=None):
    """A stg_netflix_top10_countries row."""
    return {"country_iso2": country, "week": week,
            "category": "Films" if ctype == "film" else "TV", "weekly_rank": rank,
            "show_title": show, "content_type": ctype, "season_title": season,
            "cumulative_weeks_in_top_10": cum}  # fmt: skip


ALPHA = _title("Alpha", "film", "English")
ECHO = _title("Echo", "tv", "English")
_A = _season(ALPHA, None)
_E1, _E2 = _season(ECHO, "Echo: Season 1"), _season(ECHO, "Echo: Season 2")
_B = _season(_title("Beta", "film", "English"), None)
_G = _season(_title("Gamma", "film", "English"), None)
_D = _season(_title("Delta", "film", "English"), None)
_F = _season(_title("Foxtrot", "film", "English"), None)
HOTEL = _title("Hotel", "film", "English")
_H = _season(HOTEL, None)
INDIA = _title("India", "film", None)  # country lists only: no language group
_I = _season(INDIA, None)

WORKS = {
    "given": {
        "stg_netflix_top10_global": [
            # Alpha: one restart (count 1 again in W5) -> works 1, 1, 2, 2.
            sg(W1, FILM_EN, 1, "Alpha", "film", "English", 1),
            sg(W2, FILM_EN, 1, "Alpha", "film", "English", 2),
            sg(W5, FILM_EN, 1, "Alpha", "film", "English", 1),
            sg(W6, FILM_EN, 1, "Alpha", "film", "English", 2),
            # Beta: two restarts (W3, W7) -> works 1, 2, 2, 3.
            sg(W1, FILM_EN, 2, "Beta", "film", "English", 1),
            sg(W3, FILM_EN, 2, "Beta", "film", "English", 1),
            sg(W4, FILM_EN, 2, "Beta", "film", "English", 2),
            sg(W7, FILM_EN, 2, "Beta", "film", "English", 1),
            # Gamma: a gap with the count going on (3 in W6) -> one work.
            sg(W1, FILM_EN, 3, "Gamma", "film", "English", 1),
            sg(W2, FILM_EN, 3, "Gamma", "film", "English", 2),
            sg(W6, FILM_EN, 3, "Gamma", "film", "English", 3),
            # Delta: first week in the data has count 5 (charted before the data); 1 in W4 is a
            # restart -> works 1, 1, 2.
            sg(W1, FILM_EN, 4, "Delta", "film", "English", 5),
            sg(W2, FILM_EN, 4, "Delta", "film", "English", 6),
            sg(W4, FILM_EN, 4, "Delta", "film", "English", 1),
            # Foxtrot: a missing count is not a restart -> one work.
            sg(W1, FILM_EN, 5, "Foxtrot", "film", "English", 1),
            sg(W2, FILM_EN, 5, "Foxtrot", "film", "English", None),
            # Hotel: one work, first global week W3.
            sg(W3, FILM_EN, 6, "Hotel", "film", "English", 1),
            sg(W4, FILM_EN, 6, "Hotel", "film", "English", 2),
            # Echo: two seasons each starting at 1 are two season keys, not a restart.
            sg(W1, TV_EN, 1, "Echo", "tv", "English", 1, "Echo: Season 1"),
            sg(W3, TV_EN, 1, "Echo", "tv", "English", 1, "Echo: Season 2"),
        ],
        "stg_netflix_top10_countries": [
            # AA: Alpha with the country's count restarting in W5 -> works 1, 1, 2, 2.
            sc("AA", W1, 1, "Alpha", "film", 1),
            sc("AA", W2, 1, "Alpha", "film", 2),
            sc("AA", W5, 1, "Alpha", "film", 1),
            sc("AA", W6, 1, "Alpha", "film", 2),
            # BB: the older work charts again in W7, after the newer one charted globally (W5);
            # the country's count goes on (2), so it stays work 1.
            sc("BB", W1, 1, "Alpha", "film", 1),
            sc("BB", W7, 1, "Alpha", "film", 2),
            # CC: restart in W5, then the count goes on in W8 -> works 1, 2, 2.
            sc("CC", W1, 1, "Alpha", "film", 1),
            sc("CC", W5, 1, "Alpha", "film", 1),
            sc("CC", W8, 1, "Alpha", "film", 2),
            # DD: a gap with the count going on -> work 1 both weeks.
            sc("DD", W1, 1, "Alpha", "film", 1),
            sc("DD", W6, 1, "Alpha", "film", 2),
            # EE: both works in the same country week (W5): the newer at rank 1 with count 1, the
            # older at rank 2 with its count going on (3). Within a week the continuing row comes
            # first, so the older stays work 1 and the newer is work 2, whatever the ranks.
            sc("EE", W1, 1, "Alpha", "film", 1),
            sc("EE", W2, 1, "Alpha", "film", 2),
            sc("EE", W5, 1, "Alpha", "film", 1),
            sc("EE", W5, 2, "Alpha", "film", 3),
            # FF: two stretches start together (W1, counts 1 and 1; the better rank first). Both
            # start before Alpha's work 2 (W5), so both would be work 1; work 1 already owns the
            # first, so the second is a country-only work.
            sc("FF", W1, 2, "Alpha", "film", 1),
            sc("FF", W1, 3, "Alpha", "film", 1),
            # GG (like Noise): the country charts only the newer work. Its one stretch starts in W5,
            # when global work 2 has started -> work 2.
            sc("GG", W5, 1, "Alpha", "film", 1),
            sc("GG", W6, 1, "Alpha", "film", 2),
            # HH (like The Killer): Gamma is one work globally; the country's count restarts in W3.
            # Stretch 2 would be work 1 again, which owns stretch 1 -> a country-only work.
            sc("HH", W1, 1, "Gamma", "film", 1),
            sc("HH", W2, 1, "Gamma", "film", 2),
            sc("HH", W3, 1, "Gamma", "film", 1),
            sc("HH", W6, 1, "Gamma", "film", 2),
            # JJ: Beta's three global works start W1, W3, W7; the country's stretches start W2, W4,
            # W8 -> works 1, 2, 3.
            sc("JJ", W2, 1, "Beta", "film", 1),
            sc("JJ", W4, 1, "Beta", "film", 1),
            sc("JJ", W8, 1, "Beta", "film", 1),
            # MM: Hotel charts in the country (W1) before its first global week (W3): no global work
            # has started by then, so the stretch goes to work 1.
            sc("MM", W1, 1, "Hotel", "film", 1),
            sc("MM", W2, 1, "Hotel", "film", 2),
            # NN: India never charts globally: its stretches keep the key's own season key
            # (work 1), as before the split; they count toward no global run either way.
            sc("NN", W1, 1, "India", "film", 1),
            sc("NN", W3, 1, "India", "film", 1),
            # AA: Echo seasons, each from 1, stay work 1 of their own season key.
            sc("AA", W1, 1, "Echo", "tv", 1, "Echo: Season 1"),
            sc("AA", W3, 1, "Echo", "tv", 1, "Echo: Season 2"),
        ],
        "int_top10_title_keys": [
            {
                "show_title": "Alpha",
                "content_type": "film",
                "title_key": ALPHA,
                "is_resolved_key": True,
            },
            {
                "show_title": "Echo",
                "content_type": "tv",
                "title_key": ECHO,
                "is_resolved_key": True,
            },
            {
                "show_title": "Beta",
                "content_type": "film",
                "title_key": _title("Beta", "film", "English"),
                "is_resolved_key": True,
            },
            {
                "show_title": "Gamma",
                "content_type": "film",
                "title_key": _title("Gamma", "film", "English"),
                "is_resolved_key": True,
            },
            {
                "show_title": "Hotel",
                "content_type": "film",
                "title_key": HOTEL,
                "is_resolved_key": True,
            },
            {
                "show_title": "India",
                "content_type": "film",
                "title_key": INDIA,
                "is_resolved_key": True,
            },
        ],  # fmt: skip
    },
    # (show_title, week_end, work_number, season_key)
    "expect_global": [
        ("Alpha", W1, 1, _A),
        ("Alpha", W2, 1, _A),
        ("Alpha", W5, 2, _work(_A, 2)),
        ("Alpha", W6, 2, _work(_A, 2)),
        ("Beta", W1, 1, _B),
        ("Beta", W3, 2, _work(_B, 2)),
        ("Beta", W4, 2, _work(_B, 2)),
        ("Beta", W7, 3, _work(_B, 3)),
        ("Gamma", W1, 1, _G),
        ("Gamma", W2, 1, _G),
        ("Gamma", W6, 1, _G),
        ("Delta", W1, 1, _D),
        ("Delta", W2, 1, _D),
        ("Delta", W4, 2, _work(_D, 2)),
        ("Foxtrot", W1, 1, _F),
        ("Foxtrot", W2, 1, _F),
        ("Hotel", W3, 1, _H),
        ("Hotel", W4, 1, _H),
        ("Echo", W1, 1, _E1),
        ("Echo", W3, 1, _E2),
    ],  # fmt: skip
    # (country_iso2, show_title, week_end, work_number, season_key)
    "expect_country": [
        ("AA", "Alpha", W1, 1, _A),
        ("AA", "Alpha", W2, 1, _A),
        ("AA", "Alpha", W5, 2, _work(_A, 2)),
        ("AA", "Alpha", W6, 2, _work(_A, 2)),
        ("BB", "Alpha", W1, 1, _A),
        ("BB", "Alpha", W7, 1, _A),
        ("CC", "Alpha", W1, 1, _A),
        ("CC", "Alpha", W5, 2, _work(_A, 2)),
        ("CC", "Alpha", W8, 2, _work(_A, 2)),
        ("DD", "Alpha", W1, 1, _A),
        ("DD", "Alpha", W6, 1, _A),
        ("EE", "Alpha", W1, 1, _A),
        ("EE", "Alpha", W2, 1, _A),
        ("EE", "Alpha", W5, 1, _A),
        ("EE", "Alpha", W5, 2, _work(_A, 2)),
        ("FF", "Alpha", W1, 1, _A),
        ("FF", "Alpha", W1, None, _country_work(_A, "FF", 2)),
        ("GG", "Alpha", W5, 2, _work(_A, 2)),
        ("GG", "Alpha", W6, 2, _work(_A, 2)),
        ("HH", "Gamma", W1, 1, _G),
        ("HH", "Gamma", W2, 1, _G),
        ("HH", "Gamma", W3, None, _country_work(_G, "HH", 2)),
        ("HH", "Gamma", W6, None, _country_work(_G, "HH", 2)),
        ("JJ", "Beta", W2, 1, _B),
        ("JJ", "Beta", W4, 2, _work(_B, 2)),
        ("JJ", "Beta", W8, 3, _work(_B, 3)),
        ("MM", "Hotel", W1, 1, _H),
        ("MM", "Hotel", W2, 1, _H),
        ("NN", "India", W1, 1, _I),
        ("NN", "India", W3, 1, _I),
        ("AA", "Echo", W1, 1, _E1),
        ("AA", "Echo", W3, 1, _E2),
    ],  # fmt: skip
}

CASES = {
    "works": WORKS,
    "runtime_normalized_views": VIEWS,
    "weeks_charted": WEEKS,
    "decay_half_life": HALF_LIFE,
    "decay_half_life_views": HALF_LIFE_VIEWS,
    "country_reach": REACH,
    "catalog_share": SHARE,
    "weekly_hours": WEEKLY_HOURS,
}
