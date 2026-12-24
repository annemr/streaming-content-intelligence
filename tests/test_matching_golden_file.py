"""The hand-checked golden IMDb IDs live in the git-ignored data/matching-golden-imdb.tsv.
Git holds only its sha256 and row count (tests/golden/matching_golden.json). This test fails when
the
local file differs from them. It needs the local file, so it is marked `local_data` and runs in
`make match`, not in CI (the file is not in git)."""

import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
EXPECTED = json.loads((ROOT / "tests/golden/matching_golden.json").read_text())


@pytest.mark.local_data
def test_golden_file_matches_recorded_hash_and_rows():
    data = (ROOT / EXPECTED["file"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == EXPECTED["sha256"]
    assert len(data.decode("utf-8").splitlines()) - 1 == EXPECTED["rows"]
