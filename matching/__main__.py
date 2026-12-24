"""python -m matching run: the title matcher. See matching/run.py."""

import sys

from matching.run import run

if __name__ == "__main__":
    if sys.argv[1:] != ["run"]:
        sys.exit("usage: python -m matching run")
    sys.exit(run())
