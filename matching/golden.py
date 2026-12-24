"""Golden check for the title matcher: compare matching.title_match with the
hand-checked IMDb IDs in the git-ignored data/matching-golden-imdb.tsv.

Reads the matcher's output table only (no matching code), so it is independent of the engine.
The file holds golden set 1 (G01-G50, the tuning set) and set 2 (H01-H50, the holdout, whose
precision is the reported number). Totals are printed per set. An
expected value of `excluded` (the row could not be resolved by hand) is left out of every total.
Prints one line per golden row and the totals; never prints an IMDb ID: a row
shows only whether the matcher's answer equals the hand-checked one.
"""

import hashlib
import json
import sys
from pathlib import Path

from ingestion.trino_load import Trino
from matching.run import lit

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "data/matching-golden-imdb.tsv"
EXPECTED = ROOT / "tests/golden/matching_golden.json"


def load_golden() -> list[dict]:
    data = GOLDEN.read_bytes()
    want = json.loads(EXPECTED.read_text())
    got = hashlib.sha256(data).hexdigest()
    if got != want["sha256"]:
        raise SystemExit(f"{GOLDEN}: sha256 {got} does not match {EXPECTED} ({want['sha256']})")
    lines = data.decode("utf-8").splitlines()
    header = lines[0].split("\t")
    rows = [dict(zip(header, ln.split("\t"), strict=True)) for ln in lines[1:]]
    if len(rows) != want["rows"]:
        raise SystemExit(f"{GOLDEN}: {len(rows)} rows, expected {want['rows']}")
    return rows


SETS = {"G": "set 1 (tuning)", "H": "set 2 (holdout)"}


def classify(expected: str, status: str, reason: str | None, tconst: str | None) -> str:
    if expected in ("pending", "excluded"):
        return expected
    if expected == "none":
        return "correct_unmatched" if status != "matched" else "false_match"
    if status == "matched":
        return "correct" if tconst == expected else "wrong"
    return f"missed:{status}:{reason}"


def main() -> int:
    golden = load_golden()
    t = Trino()
    out, results = [], []
    for g in golden:
        season = g["season_title"] or None
        rows = t.q(
            "select status, reason, tconst, stage, matched_field from iceberg.matching.title_match"
            f" where netflix_source = 'top10' and title_a = {lit(g['show_title'])}"
            f" and title_b is not distinct from {lit(season)}"
            f" and content_types = {lit(g['content_type'])}"
        )
        if len(rows) != 1:
            raise SystemExit(f"{g['golden_id']}: {len(rows)} title_match rows, expected 1")
        status, reason, tconst, stage, field = rows[0]
        c = classify(g["expected"], status, reason, tconst)
        results.append((g["golden_id"], c))
        out.append(f"{g['golden_id']}\t{c}\tstage={stage}\tfield={field}")
    print("\n".join(out))
    tallies = tally_by_set(results)
    for key, name in SETS.items():
        print(f"\n{name}")
        print_totals(tallies[key])
    return 0


def tally_by_set(results: list[tuple[str, str]]) -> dict[str, dict[str, int]]:
    """Count each class per golden set, keyed by the ID's first letter (G: set 1, H: set 2)."""
    tallies: dict[str, dict[str, int]] = {k: {} for k in SETS}
    for gid, c in results:
        if gid[0] not in SETS:
            raise SystemExit(f"{gid}: not a golden set ID (G.. or H..)")
        tallies[gid[0]][c] = tallies[gid[0]].get(c, 0) + 1
    return tallies


def print_totals(tally: dict) -> None:
    for k in sorted(tally):
        print(f"{k}\t{tally[k]}")
    matched = tally.get("correct", 0) + tally.get("wrong", 0) + tally.get("false_match", 0)
    scored = sum(v for k, v in tally.items() if k not in ("pending", "excluded"))
    print(f"precision (correct / auto-matched)\t{tally.get('correct', 0)}/{matched}")
    print(f"coverage (auto-matched / scored)\t{matched}/{scored}")
    print(f"golden rows scored (pending and excluded left out)\t{scored}")


if __name__ == "__main__":
    sys.exit(main())
