"""Title matching rules. Pure functions, no I/O.

Stages: 0 override, 1 exact, 2 normalized, 3 fuzzy (never auto-accepted).
Constraints: type map with tvSpecial as an extra type; year mode C (a year suffix within +-1
and "not after the upper year" are hard filters; the WWW release year only orders candidates).
Ties (amended the same day): order by stage, Netflix string role, year
agreement, original-title agreement, matched field, primary type; a tie left after that goes to the
top candidate by IMDb votes when every tied candidate has a rating and the top one has at least 10x
the votes of the next, else `ambiguous`. Score: discrete tiers, set before any golden scoring.
Review rule: a film match, for a title whose WWW original title differs
from its English title, with no agreeing year evidence and an IMDb start year more than OLD_YEARS
before the first chart year is `unmatched`, reason `old_no_year`.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

from rapidfuzz import fuzz

from matching.keys import Season, normalize, parse_season, strip_suffixes, title_keys

FILM_TYPES = frozenset({"movie", "tvMovie"})
TV_TYPES = frozenset({"tvSeries", "tvMiniSeries"})
EXTRA_TYPES = frozenset({"tvSpecial"})
SERIES_TYPES = TV_TYPES

# A tie left after the order goes to the top candidate by IMDb votes
# when it has at least VOTE_RATIO times the votes of the next one (and more than it). Amended
# 2026-12-11: only when every tied candidate has an IMDb rating; a missing rating is unknown.
VOTE_RATIO = 10
# See _old_without_year. First chart year for WWW: the year the
# earliest report ends.
OLD_YEARS = 10

# Tiers, fixed 2026-12-11 before the golden IDs were used.
SCORE_OVERRIDE = 1.00
SCORE_EXACT_AGREE = 0.95  # stage 1, year agrees (exact or +-1), primary type
SCORE_EXACT = 0.90
SCORE_NORMALIZED = 0.85
FUZZY_SCALE = 0.80  # stage 3 score = 0.80 * token_sort_ratio / 100, always below auto-accept

FIELD_NAMES = ("primary", "original", "akas")


@dataclass(frozen=True)
class NetflixTitle:
    source: str  # 'top10' or 'www'
    title_a: str  # Top 10 show_title, or WWW title_english
    title_b: str | None  # Top 10 season_title, or WWW title_original
    content_types: frozenset[str]  # {'film'}, {'tv'}, both, or empty (unknown)
    strings: tuple[tuple[str, int], ...]  # (string as written, role rank; 0 is preferred)
    year_suffix: int | None
    release_years: frozenset[int]
    upper_year: int | None
    season: Season | None
    unparsed_season: bool = False
    stale: bool = False
    # A WWW original title that differs from the
    # English title (after normalize()) is a ranking signal: a candidate matching one of these at
    # stage 1 or 2 ranks first among otherwise equal ones. A Top 10 title takes them from its one
    # linked WWW title (matching/run.py with_linked_years).
    original_titles: tuple[str, ...] = ()
    # Age check scope: a WWW original title that differs from the English title after
    # trimming only (chosen for precision). A Top 10 title takes it
    # when any pair of its one linked WWW title has one.
    differing_original: bool = False


@dataclass(frozen=True)
class ImdbTitle:
    tconst: str
    title_type: str
    start_year: int | None
    titles: tuple[tuple[str, int], ...]  # (title, field rank: 0 primary, 1 original, 2 akas)
    seasons: frozenset[int] | None = None  # season numbers that have episodes (series only)
    votes: int | None = None  # stg_imdb_title_ratings.num_votes; None: no rating row (unknown)


@dataclass(frozen=True)
class Candidate:
    tconst: str
    stage: int
    field: str
    score: float
    rank: tuple = field(compare=False, repr=False, default=())


@dataclass(frozen=True)
class Decision:
    status: str  # matched | ambiguous | unmatched
    reason: str | None
    tconst: str | None
    stage: int | None
    matched_field: str | None
    score: float | None
    season_number: int | None
    season_in_imdb: bool | None
    candidates: tuple[Candidate, ...]


def _strings(*items: tuple[str | None, int]) -> tuple[tuple[str, int], ...]:
    """Netflix strings as written (stage 1 compares them byte for byte); the suffix
    strip happens at stage 2, in _pair_stage."""
    out: dict[str, int] = {}
    for s, role in items:
        if s and s.strip():
            t = s.strip()
            if t not in out or role < out[t]:
                out[t] = role
    return tuple(sorted(out.items(), key=lambda x: (x[1], x[0])))


def top10_title(
    show: str, season: str | None, ctype: str, upper_year: int | None, *, stale: bool = False
) -> NetflixTitle:
    year = strip_suffixes(show)[1]
    parsed, unparsed = None, False
    if ctype == "tv" and season:
        parsed = parse_season(show, season)
        year = year or strip_suffixes(parsed.series or "")[1]
        if parsed.series is None:
            unparsed = True
            strings = _strings((show, 1))
        else:
            strings = _strings((parsed.series, 0), (show, 1))
    else:
        strings = _strings((show, 0))
    return NetflixTitle(
        "top10", show, season, frozenset({ctype}), strings, year, frozenset(), upper_year,
        parsed, unparsed, stale,
    )  # fmt: skip


def www_title(
    english: str,
    original: str | None,
    ctypes: frozenset[str],
    release_years: frozenset[int],
    upper_year: int | None,
    *,
    stale: bool = False,
) -> NetflixTitle:
    """A WWW (title_english, title_original) pair. A season-shaped English title (': Season N',
    ': Limited Series', ': Part N') is matched on its series part; the original title's part
    before its last ':' is tried too in that case. Roles (title_english, then
    title_original; D2: the series part first): English series part 0, English title 1, original
    series part 2, original title 3."""
    head = english.split(":", 1)[0]
    p = parse_season(head, english) if ":" in english else None
    seasonal = p is not None and p.series is not None and (p.number is not None or p.limited)
    items: list[tuple[str | None, int]] = []
    if seasonal:
        items += [(p.series, 0), (english, 1)]
        if original and ":" in original:
            items.append((original.rsplit(":", 1)[0], 2))
    else:
        items.append((english, 1))
    items.append((original, 3))
    year = strip_suffixes(p.series if seasonal else english)[1] or strip_suffixes(english)[1]
    return NetflixTitle(
        "www", english, original, ctypes, _strings(*items), year, release_years, upper_year,
        p if seasonal else None, False, stale, original_titles(english, original),
        bool(original and original.strip() and original.strip() != english.strip()),
    )  # fmt: skip


def original_titles(english: str, original: str | None) -> tuple[str, ...]:
    """The original-title strings that rank a candidate first among equals:
    none when there is no original title or it equals the English title after normalize(). For a
    season-shaped original ('Costa Silenciosa: Temporada 2'), its part before the last ':' too."""
    if not original or normalize(original) == normalize(english):
        return ()
    out = [original.strip()]
    if ":" in original:
        out.append(original.rsplit(":", 1)[0].strip())
    return tuple(dict.fromkeys(t for t in out if t))


def allowed_types(ctypes: frozenset[str]) -> frozenset[str]:
    allowed = frozenset()
    if not ctypes:
        return FILM_TYPES | TV_TYPES | EXTRA_TYPES
    if "film" in ctypes:
        allowed |= FILM_TYPES
    if "tv" in ctypes:
        allowed |= TV_TYPES
    return allowed | EXTRA_TYPES


def _pair_stage(s: str, t: str) -> tuple[int, float] | None:
    """Stage 1: byte for byte. Stage 2: normalize() on both sides, with the Netflix side's
    trailing ' (YYYY)' / ' (Word)' suffixes stripped first. Stage 3: a shared loose key."""
    if s == t:
        return 1, 1.0
    ns, nt = normalize(strip_suffixes(s)[0]), normalize(t)
    if ns and (ns == nt or normalize(s) == nt):
        return 2, 1.0
    if title_keys(s) & title_keys(t):
        return 3, fuzz.token_sort_ratio(ns, nt) / 100
    return None


def _year_rank(nt: NetflixTitle, start: int | None) -> int:
    evidence = {nt.year_suffix} if nt.year_suffix else set(nt.release_years)
    if start is None or not evidence:
        return 2
    gap = min(abs(start - y) for y in evidence)
    return 0 if gap == 0 else 1 if gap == 1 else 2


def _rejection(nt: NetflixTitle, c: ImdbTitle, allowed: frozenset[str]) -> str | None:
    """Why the hard constraints reject this candidate, or None when it passes."""
    if c.title_type not in allowed:
        return "type_or_year_conflict"
    if c.start_year is not None:
        if nt.year_suffix and abs(c.start_year - nt.year_suffix) > 1:
            return "type_or_year_conflict"
        if nt.upper_year is not None and c.start_year > nt.upper_year:
            return "type_or_year_conflict"
    return None


def _matches_original(nt: NetflixTitle, c: ImdbTitle) -> bool:
    """Some IMDb title of the candidate equals an original title at stage 1 or 2."""
    for o in nt.original_titles:
        for t, _f in c.titles:
            hit = _pair_stage(o, t)
            if hit is not None and hit[0] in (1, 2):
                return True
    return False


def _evaluate(nt: NetflixTitle, c: ImdbTitle) -> tuple[tuple, int, int, float] | None:
    """Best (stage, role, field) pairing of this candidate, with its fuzzy ratio."""
    best = None
    for s, role in nt.strings:
        for t, f in c.titles:
            r = _pair_stage(s, t)
            if r is None:
                continue
            stage, ratio = r
            key = (stage, role, f, -ratio)
            if best is None or key < best[0]:
                best = (key, stage, f, ratio)
    return best


def _old_without_year(nt: NetflixTitle, c: ImdbTitle) -> bool:
    """The old-title rule for golden row G35, set in two steps against precision readings.
    Only a film (the Netflix type is not TV only, and the candidate is not a
    series) with a differing WWW original title (`differing_original`); no year suffix, and not
    every release year within +-1 of the IMDb start year; and that start year more than OLD_YEARS
    before the first chart year (upper_year)."""
    # A title typed only TV is skipped; one typed both film and TV, or untyped, is checked when
    # the candidate is not a series (chosen for precision).
    if not nt.differing_original or nt.content_types == {"tv"} or c.title_type in SERIES_TYPES:
        return False
    if c.start_year is None or nt.upper_year is None or nt.year_suffix:
        return False
    if nt.release_years and all(abs(y - c.start_year) <= 1 for y in nt.release_years):
        return False
    return nt.upper_year - c.start_year > OLD_YEARS


def _season_check(nt: NetflixTitle, c: ImdbTitle) -> bool | None:
    s = nt.season
    if s is None or s.number is None or s.part or c.title_type not in SERIES_TYPES:
        return None
    if c.seasons is None:
        return None
    return s.number in c.seasons


def _unmatched(nt, reason, cands=()) -> Decision:
    num = nt.season.number if nt.season else None
    return Decision("unmatched", reason, None, None, None, None, num, None, tuple(cands))


def decide(
    nt: NetflixTitle, candidates: Iterable[ImdbTitle], override: str | None = None
) -> Decision:
    num = nt.season.number if nt.season else None
    if override is not None:
        if override == "no_match":
            return _unmatched(nt, "reviewed_no_match")
        return Decision("matched", None, override, 0, None, SCORE_OVERRIDE, num, None, ())
    if nt.stale:
        return _unmatched(nt, "imdb_stale")
    if nt.unparsed_season:
        return _unmatched(nt, "unparsed_season")

    allowed = allowed_types(nt.content_types)
    seen, kept, rejected = set(), [], []
    for c in candidates:
        if c.tconst in seen:
            continue
        seen.add(c.tconst)
        ev = _evaluate(nt, c)
        if ev is None:
            continue
        if why := _rejection(nt, c, allowed):
            rejected.append(why)
            continue
        key, stage, f, ratio = ev
        yr = _year_rank(nt, c.start_year)
        type_rank = 1 if c.title_type in EXTRA_TYPES else 0
        # Year agreement ranks before the matched field. The
        # original title ranks between them.
        orig = 0 if not nt.original_titles or _matches_original(nt, c) else 1
        rank = (stage, key[1], yr, orig, f, type_rank) if stage < 3 else (3, -ratio, key[1], f)
        if stage == 1:
            score = SCORE_EXACT_AGREE if yr <= 1 and type_rank == 0 else SCORE_EXACT
        elif stage == 2:
            score = SCORE_NORMALIZED
        else:
            score = round(FUZZY_SCALE * ratio, 4)
        kept.append((rank, Candidate(c.tconst, stage, FIELD_NAMES[f], score, rank), c))

    if not kept:
        return _unmatched(nt, "type_or_year_conflict" if rejected else "no_candidate")
    kept.sort(key=lambda x: (x[0], x[1].tconst))
    top = tuple(k[1] for k in kept[:3])
    best_rank, best, best_c = kept[0]
    if best.stage == 3:
        return _unmatched(nt, "fuzzy_only", top)
    reason = None
    if len(kept) > 1 and kept[1][0] == best_rank:
        tied = [k for k in kept if k[0] == best_rank]
        # A missing rating is unknown: any unrated tied candidate keeps
        # the tie, since its votes could be the highest.
        rated = all(k[2].votes is not None for k in tied)
        if rated:
            tied.sort(key=lambda k: (-k[2].votes, k[1].tconst))
        if not rated or not (
            tied[0][2].votes > tied[1][2].votes
            and tied[0][2].votes >= VOTE_RATIO * tied[1][2].votes
        ):
            cands = tuple(k[1] for k in tied)[:3]
            return Decision("ambiguous", "tie", None, None, None, None, num, None, cands)
        _r, best, best_c = tied[0]
        reason = "vote_ratio"  # matched by the vote-ratio tie-break
        top = tuple(k[1] for k in tied)[:3]
    if _old_without_year(nt, best_c):
        return _unmatched(nt, "old_no_year", top)
    return Decision(
        "matched", reason, best.tconst, best.stage, best.field, best.score, num,
        _season_check(nt, best_c), top,
    )  # fmt: skip
