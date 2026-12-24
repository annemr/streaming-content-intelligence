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
#     views (null when any of the run's weeks has no views).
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
            g(V6, TV_EN, 1, "R", "R|na", 8 * M, views=4 * M),
            g(V7, TV_EN, 1, "R", "R|na", 6 * M, views=3 * M),
            # Q (Films): V6 9M hours, 3M views (the hours peak); V7 7M hours, 3.5M views (the views
            # peak); out in V8, where Y has 5M hours and 1.75M views.
            g(V6, FILM_EN, 1, "Q", "Q|na", 9 * M, views=3 * M),
            g(V7, FILM_EN, 1, "Q", "Q|na", 7 * M, views=3_500_000),
            # U (TV, Non-English): V6 8M hours, 4M views (peak); V7 6M hours, 3M views; out in V8,
            # where X (rank 10) has 1M hours and no views.
            g(V6, TV_NON, 1, "U", "U|na", 8 * M, views=4 * M),
            g(V7, TV_NON, 1, "U", "U|na", 6 * M, views=3 * M),
            g(V8, TV_NON, 10, "X", "X|na", 1 * M),
            # W (Films), a run across the switch: V4 8M (peak, no views); V5 6M hours, 2M views;
            # out in V6, where Y has 1M hours and 500k views.
            g(V4, FILM_EN, 1, "W", "W|na", 8 * M),
            g(V5, FILM_EN, 1, "W", "W|na", 6 * M, views=2 * M),
            # K (Films, Non-English): V5 6M hours, 4M views (the views peak, before the hours
            # peak); V6 8M hours, 2M views (the hours peak); V7 5M hours, 1.5M views; out in V8,
            # where L (rank 10) has 1M hours and 1.8M views.
            g(V5, FILM_NON, 1, "K", "K|na", 6 * M, views=4 * M),
            g(V6, FILM_NON, 1, "K", "K|na", 8 * M, views=2 * M),
            g(V7, FILM_NON, 1, "K", "K|na", 5 * M, views=1_500_000),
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
        #    dropout 2.0: Z 3M hours <= 4M.)
        ("R", "R|na", None, "dropout_unknown"),
        # Q: P = 9M (V6), H = 4.5M. V7 7M > H; exit week V8 (e = 2), ranked by views. Peak views
        #    3.5M (V7), half 1.75M; Y 1.75M, exactly half, <= 1.75M -> dropout 2.0. (The hours
        #    test would give dropout_unknown: Y 5M > 4.5M. Taking the views of the hours-peak
        #    week, 3M, half 1.5M, would also give dropout_unknown: 1.75M > 1.5M; and so would a
        #    strict "below half": 1.75M is not < 1.75M.)
        ("Q", "Q|na", 2.0, "dropout"),
        # U: P = 8M (V6), H = 4M. V7 6M > H; exit week V8 (e = 2), ranked by views. X has no
        #    views -> dropout_unknown. (The hours test would give dropout 2.0: X 1M <= 4M.)
        ("U", "U|na", None, "dropout_unknown"),
        # W: P = 8M (V4), H = 4M. V5 6M > H; exit week V6 (e = 2), ranked by views. W's V4 has no
        #    views, so its peak views are missing -> dropout_unknown. (The highest views W has, 2M
        #    in V5, half 1M, would wrongly give dropout 2.0: Y 500k <= 1M; so would the hours
        #    test: Y 1M <= 4M.)
        ("W", "W|na", None, "dropout_unknown"),
        # K: P = 8M (V6), H = 4M. V7 5M > H; exit week V8 (e = 2), ranked by views. Peak views
        #    over the whole run: 4M (V5, before the hours peak), half 2M; L 1.8M <= 2M -> dropout
        #    2.0. (The highest views from the hours peak on, 2M, half 1M, would wrongly give
        #    dropout_unknown: 1.8M > 1M.)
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

CASES = {
    "runtime_normalized_views": VIEWS,
    "weeks_charted": WEEKS,
    "decay_half_life": HALF_LIFE,
    "decay_half_life_views": HALF_LIFE_VIEWS,
    "country_reach": REACH,
    "catalog_share": SHARE,
    "weekly_hours": WEEKLY_HOURS,
}
