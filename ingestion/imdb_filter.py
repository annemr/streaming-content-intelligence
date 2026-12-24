"""IMDb candidate filter, run before Trino.

A candidate generator, not a matcher: it keeps every IMDb title that could plausibly be a
Netflix title, so that title matching (exact rules, then fuzzy, unmatched to a review table) has the
candidates it needs. It never decides a match.

Kept, from the latest landed IMDb files:
- title.basics rows with titleType in KEEP_TYPES whose primaryTitle, originalTitle or any akas
  title shares a loose key (title_keys) with any Netflix title;
- title.basics rows of episodes (title.episode) whose parentTconst was kept above;
- title.episode rows whose parentTconst was kept;
- title.ratings and title.akas rows whose tconst / titleId was kept (titles or episodes).
Kept lines are written byte-for-byte as read, in file order, under the original header.

Netflix titles come from every landed Netflix file: Top 10 show_title and season_title (not
"N/A"), and What We Watched titles (both sides of " // ").

Memory: titles are tracked as integer tconst numbers in bitmaps, and the big files are streamed
line by line, so memory stays well under the file sizes (peak RSS measured).
"""

import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from ingestion.contracts import ContractError, iter_lines

KEEP_TYPES = frozenset({"movie", "tvSeries", "tvMiniSeries", "tvMovie", "tvSpecial"})
SERIES_TYPES = frozenset({"tvSeries", "tvMiniSeries"})
ARTICLES = ("the ", "a ", "an ")
# 1, not 2: a one-character key drops real titles ("9", "M"); measured in 07-prepare.
MIN_KEY_LEN = 1
_NON_WORD = re.compile(r"[\W_]+")
_TRAILING_NUMBER = re.compile(r"\s+\d+$")
_PREFIX_SEPARATORS = (":", " - ", " – ", " — ")
# Widened after the golden set. Its misses: a trailing language or year
# suffix ("Beast (Tamil)"), letters run into digits ("GOLGO13" vs "Golgo 13"), a connector word
# ("en" vs "&") and different small words ("is up on the" vs "Above in the").
_YEAR_SUFFIX = re.compile(r"\s+\(((?:19|20)\d{2})\)\s*$")
_WORD_SUFFIX = re.compile(r"\s+\([A-Za-z]+\)\s*$")  # "(Tamil)", "(TBA)", "(WT)"
_LETTER_DIGIT = re.compile(r"(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_])")
# Articles, "and" in the languages seen in Top 10 titles, copulas and short prepositions.
FUNCTION_WORDS = frozenset(
    "the a an and en et y und e og och is are was be of in on up at to above over into onto upon"
    " by with for from under".split()
)

IMDB_FILES = {
    "basics": "imdb_title_basics",
    "episode": "imdb_title_episode",
    "ratings": "imdb_title_ratings",
    "akas": "imdb_title_akas",
}
OUT_NAMES = {
    "basics": "title.basics.tsv",
    "episode": "title.episode.tsv",
    "ratings": "title.ratings.tsv",
    "akas": "title.akas.tsv",
}


def normalize(s: str) -> str:
    """Loose form for matching: NFKC, casefold, '&' as 'and', accents dropped, punctuation and
    underscores as spaces, spaces collapsed."""
    s = unicodedata.normalize("NFKC", s).casefold().replace("&", " and ")
    s = "".join(ch for ch in unicodedata.normalize("NFKD", s) if unicodedata.category(ch) != "Mn")
    s = unicodedata.normalize("NFC", s)
    return _NON_WORD.sub(" ", s).strip()


def strip_suffixes(title: str) -> tuple[str, int | None]:
    """Remove trailing ' (YYYY)' and ' (Word)' suffixes, in any order and any number. Returns the
    stripped title and the year of a year suffix (None if there is none).
    'Beast (Tamil) (2022)' -> ('Beast', 2022)."""
    year = None
    while True:
        if m := _YEAR_SUFFIX.search(title):
            year = year or int(m.group(1))
            title = title[: m.start()]
        elif m := _WORD_SUFFIX.search(title):
            title = title[: m.start()]
        else:
            return title.strip(), year


def title_keys(title: str) -> set[str]:
    """Loose keys of one title string. Applied the same way to Netflix and IMDb titles; two
    titles are candidates when their key sets intersect.

    Keys: the whole title, and the title without trailing ' (YYYY)' / ' (Word)' suffixes; the
    part before the first ':' / ' - ' / dash of each (drops "Season 2", "Limited Series",
    subtitles); each of those also with letters and digits split apart ("golgo13" ->
    "golgo 13"); each without a trailing number ("Stranger Things 5"); each without a leading
    article; and each without its FUNCTION_WORDS when at least two words are left. Keys shorter
    than MIN_KEY_LEN characters are dropped.
    """
    bases = {title, strip_suffixes(title)[0]}
    for t in list(bases):
        for sep in _PREFIX_SEPARATORS:
            if sep in t:
                bases.add(t.split(sep, 1)[0])
    keys: set[str] = set()
    for b in bases:
        n = normalize(b)
        for v in {n, _LETTER_DIGIT.sub(" ", n)}:
            keys.add(v)
            keys.add(_TRAILING_NUMBER.sub("", v))
    for k in list(keys):
        for art in ARTICLES:
            if k.startswith(art):
                keys.add(k[len(art) :])
    for k in list(keys):
        words = [w for w in k.split() if w not in FUNCTION_WORDS]
        if len(words) >= 2 and len(words) < len(k.split()):
            keys.add(" ".join(words))
    return {k for k in keys if len(k) >= MIN_KEY_LEN}


def split_www_title(title: str) -> list[str]:
    """What We Watched writes non-English titles as 'English // Original'."""
    return [p.strip() for p in title.split(" // ") if p.strip()]


class Bitmap:
    """Set of non-negative ints as a growable bit array (IMDb tconst numbers reach ~10^8)."""

    def __init__(self) -> None:
        self._b = bytearray()

    def add(self, i: int) -> None:
        byte = i >> 3
        if byte >= len(self._b):
            self._b.extend(bytes(byte - len(self._b) + 1 + (1 << 20)))
        self._b[byte] |= 1 << (i & 7)

    def __contains__(self, i: int) -> bool:
        byte = i >> 3
        return byte < len(self._b) and bool(self._b[byte] & (1 << (i & 7)))

    def __len__(self) -> int:
        return sum(bin(b).count("1") for b in self._b if b)


def tnum(tconst: str) -> int:
    if not tconst.startswith("tt") or not tconst[2:].isdigit():
        raise ContractError(f"bad tconst {tconst!r}")
    return int(tconst[2:])


@dataclass
class NetflixTitles:
    """Distinct Netflix title strings per family, and the key -> titles index."""

    titles: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    index: dict[str, set[tuple[str, str]]] = field(default_factory=lambda: defaultdict(set))

    def add(self, family: str, title: str, parts: Iterable[str] | None = None) -> None:
        if title in self.titles[family]:
            return
        self.titles[family].add(title)
        for part in parts if parts is not None else [title]:
            for k in title_keys(part):
                self.index[k].add((family, title))


def netflix_titles(top10_files: list[Path], www_tsvs: list[Path]) -> NetflixTitles:
    """top10_files: Top 10 TSVs (global or countries); www_tsvs: converted What We Watched TSVs."""
    nt = NetflixTitles()
    for path in top10_files:
        lines = iter_lines(path)
        cols = next(lines).split("\t")
        i_show, i_season = cols.index("show_title"), cols.index("season_title")
        for line in lines:
            f = line.split("\t")
            nt.add("top10_show_title", f[i_show])
            if f[i_season] != "N/A":
                nt.add("top10_season_title", f[i_season])
    for path in www_tsvs:
        lines = iter_lines(path)
        cols = next(lines).split("\t")
        i_b, i_e = cols.index("col_b"), cols.index("col_e")
        for line in lines:
            f = line.split("\t")
            # Data rows: a title in column B and an integer "Hours Viewed" in column E. This
            # skips the preamble, the header row ("Hours Viewed" is text) and footnotes.
            if f[i_b] and f[i_e].isdigit():
                nt.add("www_title", f[i_b], split_www_title(f[i_b]))
    return nt


@dataclass
class FilterResult:
    out_dir: Path
    rows: dict[str, int]  # kept data rows per output file
    raw_rows: dict[str, int]  # data rows read per raw IMDb file
    stats: dict


def _write_kept(src: Path, dst: Path, header: str, keep) -> tuple[int, int]:
    """Copy the header and every line for which keep(fields) is true. Returns (read, kept)."""
    read = kept = 0
    lines = iter_lines(src)
    first = next(lines)
    if first != header:
        raise ContractError(f"{src.name}: header {first!r} != contract {header!r}")
    n = header.count("\t") + 1
    with dst.open("w", encoding="utf-8", newline="\n") as out:
        out.write(header + "\n")
        for line in lines:
            f = line.split("\t")
            if len(f) != n:
                raise ContractError(f"{src.name}: line {read + 2} has {len(f)} fields, not {n}")
            read += 1
            if keep(f):
                out.write(line + "\n")
                kept += 1
    return read, kept


def set_id(imdb: dict[str, str], netflix: list[str], headers: dict[str, str]) -> str:
    """Deterministic id of a filter run: the input file hashes, the contract headers, and the
    source of this module and of contracts.py (which reads the files)."""
    here = Path(__file__).resolve().parent
    code = hashlib.sha256(
        (here / "imdb_filter.py").read_bytes() + (here / "contracts.py").read_bytes()
    ).hexdigest()
    blob = json.dumps(
        {"imdb": imdb, "netflix": sorted(netflix), "headers": headers, "code": code},
        sort_keys=True,
    )
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def _fields(path: Path, header: str):
    """Yield each data line split into fields, after the header and field-count checks."""
    lines = iter_lines(path)
    first = next(lines)
    if first != header:
        raise ContractError(f"{path.name}: header {first!r} != contract {header!r}")
    n = header.count("\t") + 1
    for lineno, line in enumerate(lines, start=2):
        f = line.split("\t")
        if len(f) != n:
            raise ContractError(f"{path.name}:{lineno}: {len(f)} fields, header has {n}")
        yield f


def run_filter(
    imdb_paths: dict[str, Path],
    headers: dict[str, str],
    nt: NetflixTitles,
    out_dir: Path,
    inputs: dict | None = None,
) -> FilterResult:
    """imdb_paths / headers keyed by 'basics', 'episode', 'ratings', 'akas'. inputs (file
    paths and hashes) is recorded in filter_stats.json as is."""
    tmp = out_dir.with_name(out_dir.name + ".partial")
    tmp.mkdir(parents=True, exist_ok=True)
    keep_type = Bitmap()  # tconsts with titleType in KEEP_TYPES
    series = Bitmap()  # ... of which tvSeries / tvMiniSeries
    matched = Bitmap()  # candidates found by title keys
    cand: dict[tuple[str, str], set[int]] = defaultdict(set)
    raw_rows: dict[str, int] = {}

    def match(t: int, title: str) -> None:
        for k in title_keys(title):
            hits = nt.index.get(k)
            if hits:
                matched.add(t)
                for h in hits:
                    cand[h].add(t)

    # Pass 1, basics: types and primary/original title keys.
    cols = headers["basics"].split("\t")
    i_t, i_type = cols.index("tconst"), cols.index("titleType")
    i_p, i_o = cols.index("primaryTitle"), cols.index("originalTitle")
    for f in _fields(imdb_paths["basics"], headers["basics"]):
        if f[i_type] in KEEP_TYPES:
            t = tnum(f[i_t])
            keep_type.add(t)
            if f[i_type] in SERIES_TYPES:
                series.add(t)
            match(t, f[i_p])
            if f[i_o] != f[i_p]:
                match(t, f[i_o])

    # Pass 1, akas: more title keys for kept-type titles.
    cols = headers["akas"].split("\t")
    i_id, i_title = cols.index("titleId"), cols.index("title")
    for f in _fields(imdb_paths["akas"], headers["akas"]):
        t = tnum(f[i_id])
        if t in keep_type:
            match(t, f[i_title])

    # Episodes of kept series.
    episodes = Bitmap()
    cols = headers["episode"].split("\t")
    i_et, i_parent = cols.index("tconst"), cols.index("parentTconst")

    def keep_episode(f: list[str]) -> bool:
        p = tnum(f[i_parent])
        if p in matched and p in series:
            episodes.add(tnum(f[i_et]))
            return True
        return False

    rows: dict[str, int] = {}
    raw_rows["episode"], rows["episode"] = _write_kept(
        imdb_paths["episode"], tmp / OUT_NAMES["episode"], headers["episode"], keep_episode
    )

    def kept(t: int) -> bool:
        return t in matched or t in episodes

    cols = headers["basics"].split("\t")
    i_bt = cols.index("tconst")
    raw_rows["basics"], rows["basics"] = _write_kept(
        imdb_paths["basics"],
        tmp / OUT_NAMES["basics"],
        headers["basics"],
        lambda f: kept(tnum(f[i_bt])),
    )
    cols = headers["akas"].split("\t")
    i_at = cols.index("titleId")
    raw_rows["akas"], rows["akas"] = _write_kept(
        imdb_paths["akas"], tmp / OUT_NAMES["akas"], headers["akas"],
        lambda f: kept(tnum(f[i_at])),
    )  # fmt: skip
    cols = headers["ratings"].split("\t")
    i_rt = cols.index("tconst")
    raw_rows["ratings"], rows["ratings"] = _write_kept(
        imdb_paths["ratings"], tmp / OUT_NAMES["ratings"], headers["ratings"],
        lambda f: kept(tnum(f[i_rt])),
    )  # fmt: skip

    stats = candidate_stats(nt, cand)
    stats["kept_titles_by_key"] = len(matched)
    stats["kept_episodes"] = len(episodes)
    # Everything a later run reuses is written before the rename, so a folder under its final
    # name is always complete (a crash leaves only the .partial folder, which is redone).
    stats["raw_rows"] = raw_rows
    stats["extract_rows"] = rows
    stats["inputs"] = inputs
    (tmp / "filter_stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n")
    tmp.rename(out_dir)
    return FilterResult(out_dir, rows, raw_rows, stats)


def candidate_stats(nt: NetflixTitles, cand: dict[tuple[str, str], set[int]]) -> dict:
    """Candidates per Netflix title: totals, zero-candidate titles and a histogram, per family.
    Netflix titles only (no IMDb values), so it can be committed."""
    buckets = [(0, 0), (1, 1), (2, 5), (6, 20), (21, 100), (101, 1000), (1001, None)]

    def label(lo: int, hi: int | None) -> str:
        return f"{lo}" if lo == hi else (f"{lo}+" if hi is None else f"{lo}-{hi}")

    out: dict = {"families": {}}
    for family in sorted(nt.titles):
        counts = sorted(len(cand.get((family, t), ())) for t in nt.titles[family])
        hist = Counter()
        for c in counts:
            for lo, hi in buckets:
                if c >= lo and (hi is None or c <= hi):
                    hist[label(lo, hi)] += 1
                    break
        out["families"][family] = {
            "netflix_titles": len(counts),
            "zero_candidates": sum(1 for c in counts if c == 0),
            "median_candidates": counts[len(counts) // 2] if counts else 0,
            "max_candidates": counts[-1] if counts else 0,
            "histogram": {label(lo, hi): hist.get(label(lo, hi), 0) for lo, hi in buckets},
            "zero_candidate_titles": sorted(
                t for t in nt.titles[family] if not cand.get((family, t))
            ),
        }
    return out
