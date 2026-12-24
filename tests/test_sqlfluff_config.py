"""The repo's .sqlfluff must actually lint: good Trino SQL passes, bad SQL fails.

Guards against `sqlfluff lint` passing only because there is nothing to lint.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sqlfluff(*args: str, sql: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "sqlfluff", *args, "-"],
        input=sql,
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )


def test_clean_sql_passes():
    result = sqlfluff("lint", sql="select\n    a,\n    b\nfrom t\n")
    assert result.returncode == 0, result.stdout + result.stderr


def test_badly_formatted_sql_fails():
    result = sqlfluff("lint", sql="SELECT a,b   from t\n")
    assert result.returncode == 1, result.stdout + result.stderr


def test_repo_config_uses_trino_dialect():
    # A Trino lambda inside transform() parses under trino. Passing --dialect ansi
    # explicitly must fail on the same text, which proves the parse depends on dialect.
    sql = "select transform(xs, x -> x + 1) as ys from t\n"
    with_repo_config = sqlfluff("parse", sql=sql)
    with_ansi = sqlfluff("parse", "--dialect", "ansi", sql=sql)
    assert with_repo_config.returncode == 0, with_repo_config.stdout + with_repo_config.stderr
    assert with_ansi.returncode != 0, with_ansi.stdout
