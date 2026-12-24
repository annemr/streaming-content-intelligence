"""Title strings for matching: suffix strip and season parsing.

Normalization is the IMDb pre-filter's own (`ingestion.imdb_filter.normalize`), so a title the
filter kept is never missed by a difference between two normalizations.
"""

import re
from dataclasses import dataclass

from ingestion.imdb_filter import normalize, strip_suffixes, title_keys

__all__ = ["Season", "normalize", "parse_season", "strip_suffixes", "title_keys"]


@dataclass(frozen=True)
class Season:
    series: str | None  # None: the shape is not recognized (reason unparsed_season)
    number: int | None
    limited: bool = False
    part: bool = False
    episode_like: bool = False


_SEASON_N = re.compile(r"^(?P<s>.*?):\s*(?::\s*)?Season (?P<n>\d+)$")
_LIMITED = re.compile(r"^(?P<s>.*?):\s*(?::\s*)?Limited Series$")
_PART = re.compile(r"^(?P<s>.*?):\s*(?P<k>Part|Volume|Vol\.|Chapter|Collection)\s*(?P<n>\d+)$")
_TRAILING_N = re.compile(r"^(?P<s>.*\S)\s+(?P<n>\d+)\.?$")
_DATE = re.compile(
    r":\s*(January|February|March|April|May|June|July|August|September|October|November|"
    r"December) \d{1,2}, \d{4}$"
)


def parse_season(show_title: str, season_title: str) -> Season:
    """Split a Top 10 season title into its series part and season number.

    The series part comes from the season title, not from show_title (show_title is shorter in a
    few cases: 'Homicide' vs 'Homicide: New York: Season 1'). An empty segment
    ('Reba: : Season 1') is collapsed.
    """
    s = season_title.strip()
    if m := _SEASON_N.match(s):
        return Season(m["s"].rstrip(": ").strip(), int(m["n"]))
    if m := _LIMITED.match(s):
        return Season(m["s"].rstrip(": ").strip(), 1, limited=True)
    if m := _PART.match(s):
        return Season(m["s"].rstrip(": ").strip(), int(m["n"]), part=True)
    if _DATE.search(s):
        return Season(show_title, None, episode_like=True)
    if (m := _TRAILING_N.match(s)) and m["s"] == show_title:
        return Season(show_title, int(m["n"]))
    if s.startswith(show_title + ":"):
        return Season(show_title, None)  # '<series>: <subtitle>'
    return Season(None, None)
