"""Install the weekly refresh in the user's crontab.

    uv run python -m orchestration.schedule show      # print the block that would be installed
    uv run python -m orchestration.schedule install   # add it, or replace an older copy of it

The block sits between two marker lines. Installing replaces only that block and keeps every other
crontab line, so running it again changes nothing. Times are the machine's local time (cron(8)).
- Tuesday 20:00: the weekly run.
- @reboot: the catch-up check. crontab(5): "@reboot Run once, at startup", meaning when the cron
  daemon starts. With systemd enabled in WSL (/etc/wsl.conf [boot] systemd=true), cron.service
  starts when the distribution boots. orchestration/weekly.py waits for Docker itself.
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BEGIN = "# BEGIN sip weekly refresh (make schedule-install)"
END = "# END sip weekly refresh"
# A block is found by this prefix, so a block written under an older BEGIN wording is replaced too.
BEGIN_PREFIX = "# BEGIN sip weekly refresh"


def block(root: Path, uv: str) -> str:
    run = f"cd {root} && mkdir -p data/logs/weekly && {uv} run python -m orchestration.weekly"
    log = ">> data/logs/weekly/cron.log 2>&1"
    return "\n".join([
        BEGIN,
        f"0 20 * * 2 {run} {log}",
        f"@reboot sleep 60 && {run} --catch-up {log}",
        END,
    ])  # fmt: skip


def merge(current: str, new_block: str) -> str:
    """`current` with the marked block replaced by `new_block` (or appended if absent)."""
    lines, out, inside = current.splitlines(), [], False
    for line in lines:
        if line.startswith(BEGIN_PREFIX):
            inside = True
            continue
        if line == END and inside:
            inside = False
            continue
        if not inside:
            out.append(line)
    if inside:
        raise ValueError("the crontab has a BEGIN marker without its END marker; fix it by hand")
    while out and not out[-1].strip():
        out.pop()
    return "\n".join([*out, new_block]) + "\n" if out else new_block + "\n"


def main(argv: list[str]) -> int:
    uv = shutil.which("uv")
    if uv is None:
        print("ERROR: uv is not on PATH", file=sys.stderr)
        return 1
    new_block = block(ROOT, uv)
    if argv[:1] == ["show"]:
        print(new_block)
        return 0
    if argv[:1] != ["install"]:
        print("usage: python -m orchestration.schedule show|install", file=sys.stderr)
        return 2
    listed = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    # crontab -l exits 1 with "no crontab for <user>" when there is none yet.
    current = listed.stdout if listed.returncode == 0 else ""
    if listed.returncode != 0 and "no crontab" not in listed.stderr:
        print(f"ERROR: crontab -l failed: {listed.stderr.strip()}", file=sys.stderr)
        return 1
    merged = merge(current, new_block)
    subprocess.run(["crontab", "-"], input=merged, text=True, check=True)
    print(merged, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
