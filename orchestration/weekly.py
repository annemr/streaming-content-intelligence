"""The weekly refresh, as cron starts it. No Dagster daemon runs.

    uv run python -m orchestration.weekly             # Tuesday evening (crontab)
    uv run python -m orchestration.weekly --catch-up  # at WSL start (@reboot): only if needed

Every run writes data/logs/weekly/<UTC timestamp>.log (git-ignored). Steps:
1. One run at a time (lock data/.weekly.lock); a second start exits with code 3.
   Runs only when the folder is on main: on any other branch, or a detached HEAD, it logs the skip
   and exits with code 4, so an unmerged branch never builds the analytics schema.
2. Waits up to 10 minutes for Docker (at WSL start it may not be up yet; crontab(5): @reboot runs
   at cron's start, possibly before other daemons). If Trino is down, starts the core stack and
   stops it again at the end, so the machine is left as it was.
3. --catch-up: does nothing if the last successful weekly_refresh ended less than 7 days ago,
   read from the Dagster instance (run storage on Postgres).
4. Runs `dagster job execute -j weekly_refresh` with DBT_SCHEMA=analytics, tagged with a unique
   id, and reads the run's status back from the instance by that tag (not from the exit code).
5. On failure, opens or updates the GitHub alert issue (orchestration/alert.py). If the alert
   cannot be sent, the log says so and the exit code is 2.
Any unexpected error in these steps is logged and alerted like a failed run.
Exit codes: 0 success or nothing to do, 1 the run failed (alert sent), 2 alert not sent, 3 locked,
4 skipped: the folder is not on main (no alert).
"""

import argparse
import fcntl
import json
import os
import subprocess
import sys
import time
import urllib.request
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
LOG_DIR = DATA / "logs" / "weekly"
JOB = "weekly_refresh"
TAG = "sip/weekly_invocation"
CATCH_UP_AFTER = timedelta(days=7)
VENV_BIN = Path(sys.executable).parent


def load_env(path: Path = ROOT / ".env") -> dict[str, str]:
    """KEY=VALUE lines of .env (the format `make env` writes); the process env wins."""
    values: dict[str, str] = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                values[k.strip()] = v.strip()
    return {**values, **os.environ}


def current_branch() -> str:
    """The branch the folder is on (git symbolic-ref); "HEAD" when HEAD is detached."""
    proc = subprocess.run(
        ["git", "-C", str(ROOT), "symbolic-ref", "--short", "-q", "HEAD"],
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip() if proc.returncode == 0 else "HEAD"


def catch_up_needed(last_success_end: datetime | None, now: datetime) -> bool:
    return last_success_end is None or now - last_success_end > CATCH_UP_AFTER


class Log:
    def __init__(self) -> None:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        self.path = LOG_DIR / f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}.log"

    def __call__(self, msg: str) -> None:
        line = f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ} {msg}"
        print(line, flush=True)
        with self.path.open("a") as f:
            f.write(line + "\n")


def _trino_up(env: dict[str, str]) -> bool:
    url = f"http://{env.get('TRINO_HOST', '127.0.0.1')}:{env.get('TRINO_PORT', '8080')}/v1/info"
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return not json.loads(r.read()).get("starting", True)
    except OSError:
        return False


def _wait_for_docker(log: Log, timeout_s: int = 600) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if subprocess.run(["docker", "info"], capture_output=True).returncode == 0:
            return True
        time.sleep(10)
    log(f"ERROR: Docker did not answer within {timeout_s} s")
    return False


def _compose(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", "compose", "-f", str(ROOT / "compose.yaml"), *args],
                          cwd=ROOT, capture_output=True, text=True)  # fmt: skip


def _instance(env: dict[str, str]):
    os.environ.update({k: env[k] for k in ("POSTGRES_USER", "POSTGRES_PASSWORD") if k in env})
    os.environ["DAGSTER_HOME"] = env["DAGSTER_HOME"]
    from dagster import DagsterInstance

    return DagsterInstance.get()


def last_success_end(instance) -> datetime | None:
    from dagster import DagsterRunStatus, RunsFilter

    records = instance.get_run_records(
        RunsFilter(job_name=JOB, statuses=[DagsterRunStatus.SUCCESS]), limit=1
    )
    if not records or records[0].end_time is None:
        return None
    return datetime.fromtimestamp(records[0].end_time, UTC)


def run_job(env: dict[str, str], log: Log, invocation: str) -> int:
    cmd = [str(VENV_BIN / "dagster"), "job", "execute", "-f", "orchestration/definitions.py",
           "-j", JOB, "--tags", json.dumps({TAG: invocation})]  # fmt: skip
    log(f"start: {' '.join(cmd)}")
    with log.path.open("a") as f:
        # The alert token stays in this process: the job and dbt never need it.
        child = {k: v for k, v in env.items() if k != "GITHUB_ALERT_TOKEN"}
        proc = subprocess.run(cmd, cwd=ROOT, env=child, stdout=f, stderr=subprocess.STDOUT)
    log(f"dagster exited with code {proc.returncode}")
    return proc.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m orchestration.weekly")
    parser.add_argument("--catch-up", action="store_true",
                        help="run only if the last success is more than 7 days old")  # fmt: skip
    args = parser.parse_args(argv)
    env = load_env()
    env.setdefault("DAGSTER_HOME", str(ROOT / "orchestration" / "dagster_home"))
    env["DBT_SCHEMA"] = "analytics"
    env["PATH"] = f"{VENV_BIN}{os.pathsep}{env.get('PATH', '/usr/bin:/bin')}"
    log = Log()
    DATA.mkdir(exist_ok=True)
    with (DATA / ".weekly.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log("another weekly run holds data/.weekly.lock; exiting")
            return 3
        try:
            return _locked(args, env, log)
        except Exception as exc:  # any unexpected error still alerts
            log(f"ERROR: {type(exc).__name__}: {exc}")
            return _alert(env, log, f"The weekly refresh wrapper failed: {type(exc).__name__}.")


def _locked(args, env: dict[str, str], log: Log) -> int:
    log(f"weekly refresh ({'catch-up' if args.catch_up else 'scheduled'}); log {log.path}")
    branch = current_branch()
    if branch != "main":
        log(f"skipped: the folder is on branch {branch}, not main; the refresh runs only from main")
        return 4
    if not _wait_for_docker(log):
        return _alert(env, log, "Docker was not available, so the weekly refresh did not run.")
    started = False
    if not _trino_up(env):
        log("the stack is down: starting the core services (compose up -d --wait)")
        up = _compose("up", "-d", "--wait")
        log(up.stdout[-2000:] + up.stderr[-2000:])
        if up.returncode != 0:
            return _alert(env, log, "The stack did not start, so the weekly refresh did not run.")
        started = True
    try:
        instance = _instance(env)
        if args.catch_up:
            last = last_success_end(instance)
            log(f"last successful {JOB}: {last.isoformat() if last else 'never'}")
            if not catch_up_needed(last, datetime.now(UTC)):
                log("catch-up: the last success is less than 7 days old; nothing to do")
                return 0
        invocation = uuid.uuid4().hex
        run_job(env, log, invocation)
        from dagster import DagsterRunStatus, RunsFilter

        runs = instance.get_run_records(RunsFilter(job_name=JOB, tags={TAG: invocation}), limit=1)
        if not runs:
            return _alert(env, log, f"No Dagster run was recorded for invocation {invocation}.")
        run = runs[0].dagster_run
        log(f"run {run.run_id}: {run.status.value}")
        if run.status == DagsterRunStatus.SUCCESS:
            return 0
        return _alert(
            env, log, f"Dagster run `{run.run_id}` ended with status `{run.status.value}`."
        )
    finally:
        if started:
            log("stopping the core services this run started (compose stop)")
            _compose("stop")


def _alert(env: dict[str, str], log: Log, summary: str) -> int:
    from orchestration import alert

    tail = "\n".join(log.path.read_text().splitlines()[-40:])
    body = (f"{summary}\n\nHost log: `{log.path}`\n\nLast lines:\n"
            f"```\n{tail}\n```")  # fmt: skip
    try:
        url = alert.send(body, env)
    except alert.AlertError as exc:
        log(f"ALERT NOT SENT: {exc}")
        return 2
    log(f"alert sent: {url}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
