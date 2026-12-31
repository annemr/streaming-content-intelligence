"""The weekly refresh: the alert, the catch-up rule and the crontab block, offline.

The alert runs against a local stub of the three GitHub REST endpoints it uses; the stub records
every request, so the tests check what was sent, not what the alert code says it sent.
"""

import json
import sys
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from orchestration import alert, schedule, weekly  # noqa: E402


class StubGitHub:
    """GET /repos/o/r/issues, POST /repos/o/r/issues, POST /repos/o/r/issues/<n>/comments."""

    def __init__(self, open_issues: list[dict]):
        self.open_issues, self.requests = open_issues, []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _reply(self, obj, code=200):
                data = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                stub.requests.append(("GET", self.path, None, self.headers["Authorization"]))
                self._reply(stub.open_issues)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                stub.requests.append(("POST", self.path, body, self.headers["Authorization"]))
                if self.path.endswith("/comments"):
                    self._reply({"id": 1}, 201)
                else:
                    self._reply({"number": 7, "html_url": "http://stub/issues/7"}, 201)

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def env(self):
        return {"GITHUB_ALERT_TOKEN": "t0k", "GITHUB_ALERT_REPO": "o/r", "GITHUB_API_URL": self.url}


@pytest.fixture
def stub_factory():
    stubs = []

    def make(open_issues):
        stubs.append(StubGitHub(open_issues))
        return stubs[-1]

    yield make
    for s in stubs:
        s.server.shutdown()
        s.server.server_close()


def test_first_failure_opens_the_issue(stub_factory):
    stub = stub_factory([])
    assert alert.send("run x failed", stub.env()) == "http://stub/issues/7"
    assert [r[:2] for r in stub.requests] == [
        ("GET", "/repos/o/r/issues?state=open&per_page=100"),
        ("POST", "/repos/o/r/issues"),
    ]
    assert stub.requests[1][2] == {"title": alert.TITLE, "body": "run x failed"}
    assert all(r[3] == "Bearer t0k" for r in stub.requests)


def test_a_later_failure_comments_on_the_open_issue_and_ignores_prs(stub_factory):
    stub = stub_factory([
        {"number": 3, "title": alert.TITLE, "html_url": "http://stub/pull/3", "pull_request": {}},
        {"number": 5, "title": alert.TITLE, "html_url": "http://stub/issues/5"},
    ])  # fmt: skip
    assert alert.send("again", stub.env()) == "http://stub/issues/5"
    assert stub.requests[1][:3] == ("POST", "/repos/o/r/issues/5/comments", {"body": "again"})


def test_missing_token_or_unreachable_api_raises():
    with pytest.raises(alert.AlertError, match="not set"):
        alert.send("x", {"GITHUB_ALERT_REPO": "o/r"})
    env = {
        "GITHUB_ALERT_TOKEN": "t",
        "GITHUB_ALERT_REPO": "o/r",
        "GITHUB_API_URL": "http://127.0.0.1:9",
    }
    with pytest.raises(alert.AlertError, match="failed"):
        alert.send("x", env)


def test_catch_up_rule():
    now = datetime(2026, 12, 12, tzinfo=UTC)
    assert weekly.catch_up_needed(None, now)
    assert weekly.catch_up_needed(now - timedelta(days=7, seconds=1), now)
    assert not weekly.catch_up_needed(now - timedelta(days=7), now)
    assert not weekly.catch_up_needed(now - timedelta(days=1), now)


def test_crontab_block_lines():
    lines = schedule.block(Path("/repo"), "/bin/uv").splitlines()
    assert lines[0] == schedule.BEGIN and lines[-1] == schedule.END
    assert lines[1].startswith("0 20 * * 2 cd /repo && ")
    assert lines[1].endswith(
        "/bin/uv run python -m orchestration.weekly >> data/logs/weekly/cron.log 2>&1"
    )
    assert lines[2].startswith("@reboot sleep 60 && cd /repo && ")
    assert "orchestration.weekly --catch-up >>" in lines[2]


def test_crontab_merge_keeps_other_lines_and_replaces_the_block():
    new = schedule.block(Path("/repo"), "/bin/uv")
    old = schedule.block(Path("/old"), "/bin/uv")
    assert schedule.merge("", new) == new + "\n"
    current = f'MAILTO=""\n5 * * * * echo keep\n{old}\n'
    merged = schedule.merge(current, new)
    assert merged == f'MAILTO=""\n5 * * * * echo keep\n{new}\n'
    assert schedule.merge(merged, new) == merged  # installing again changes nothing
    with pytest.raises(ValueError):
        schedule.merge(f"{schedule.BEGIN}\n* * * * * x\n", new)


def test_load_env_reads_dotenv_and_process_env_wins(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("# c\nA=1\nB = two\n\nC=x=y\n")
    monkeypatch.setenv("B", "env")
    env = weekly.load_env(f)
    assert (env["A"], env["B"], env["C"]) == ("1", "env", "x=y")


# --- wrapper failure paths: each must alert, with the documented exit code ---


@pytest.fixture
def wrapper(tmp_path, monkeypatch):
    """weekly.main with the stack, Dagster and the alert replaced by fakes; returns (run, sent)."""
    monkeypatch.setattr(weekly, "DATA", tmp_path)
    monkeypatch.setattr(weekly, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(weekly, "load_env", lambda: {"DAGSTER_HOME": str(tmp_path)})
    monkeypatch.setattr(weekly, "_wait_for_docker", lambda log: True)
    monkeypatch.setattr(weekly, "_trino_up", lambda env: True)
    monkeypatch.setattr(weekly, "current_branch", lambda: "main")
    sent = []

    def fake_send(body, env):
        sent.append(body)
        return "http://stub/issues/1"

    monkeypatch.setattr(alert, "send", fake_send)
    return (lambda argv=(): weekly.main(list(argv))), sent


def test_a_branch_other_than_main_skips_without_running_or_alerting(wrapper, monkeypatch, tmp_path):
    run, sent = wrapper
    monkeypatch.setattr(weekly, "current_branch", lambda: "merged-works-check")

    def must_not_wait(log):
        raise AssertionError("the refresh went past the branch check")

    monkeypatch.setattr(weekly, "_wait_for_docker", must_not_wait)
    assert run() == 4
    assert sent == []
    (log,) = (tmp_path / "logs").glob("*.log")
    assert "skipped: the folder is on branch merged-works-check, not main" in log.read_text()


def test_a_detached_head_skips(wrapper, monkeypatch):
    run, sent = wrapper
    monkeypatch.setattr(weekly, "current_branch", lambda: "HEAD")
    assert run() == 4
    assert sent == []


def test_current_branch_reads_git(tmp_path, monkeypatch):
    import subprocess

    subprocess.run(["git", "init", "-q", "-b", "side", str(tmp_path)], check=True)
    monkeypatch.setattr(weekly, "ROOT", tmp_path)
    assert weekly.current_branch() == "side"


def test_docker_down_alerts(wrapper, monkeypatch):
    run, sent = wrapper
    monkeypatch.setattr(weekly, "_wait_for_docker", lambda log: False)
    assert run() == 1
    assert "Docker was not available" in sent[0]


def test_an_unexpected_error_alerts(wrapper, monkeypatch):
    run, sent = wrapper

    def broken(env):
        raise ConnectionError("postgres unreachable")

    monkeypatch.setattr(weekly, "_instance", broken)
    assert run() == 1
    assert "wrapper failed: ConnectionError" in sent[0]
    assert "postgres unreachable" in sent[0]  # the log tail carries the error


def test_no_run_record_alerts(wrapper, monkeypatch):
    run, sent = wrapper

    class Instance:
        def get_run_records(self, *a, **k):
            return []

    monkeypatch.setattr(weekly, "_instance", lambda env: Instance())
    monkeypatch.setattr(weekly, "run_job", lambda env, log, inv: 0)
    assert run() == 1
    assert "No Dagster run was recorded" in sent[0]


def test_alert_not_sent_exits_2(wrapper, monkeypatch):
    run, _ = wrapper
    monkeypatch.setattr(weekly, "_wait_for_docker", lambda log: False)

    def failing(body, env):
        raise alert.AlertError("no token")

    monkeypatch.setattr(alert, "send", failing)
    assert run() == 2


def test_the_job_does_not_get_the_alert_token(tmp_path, monkeypatch):
    seen = {}

    def fake_run(cmd, cwd, env, stdout, stderr):
        seen.update(env)
        return type("P", (), {"returncode": 0})()

    monkeypatch.setattr(weekly, "LOG_DIR", tmp_path)
    monkeypatch.setattr(weekly.subprocess, "run", fake_run)
    weekly.run_job({"GITHUB_ALERT_TOKEN": "secret", "X": "1"}, weekly.Log(), "inv")
    assert seen == {"X": "1"}


def test_merge_replaces_a_block_written_under_an_older_begin_wording():
    old = (
        "# BEGIN sip weekly refresh (an older wording)\n0 20 * * 2 old\n# END sip weekly refresh\n"
    )
    new = schedule.block(Path("/repo"), "/bin/uv")
    merged = schedule.merge("MAILTO=x\n" + old, new)
    assert "old" not in merged.replace("older", "")
    assert merged == "MAILTO=x\n" + new + "\n"
