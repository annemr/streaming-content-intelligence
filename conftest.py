"""Repo-wide pytest rules.

Project rule: no skipped tests. A skip (or xfail) is turned into a failure, so a
test can never silently stop running.

Git's own variables are dropped, because pytest also runs in the pre-commit hook. In a linked
worktree git sets GIT_DIR for the hook, and every git call of a test would go to that repository.
"""

import os
import subprocess

import pytest

pytest_plugins = ["pytester"]

for _name in subprocess.check_output(["git", "rev-parse", "--local-env-vars"], text=True).split():
    os.environ.pop(_name, None)


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(collector):
    # Skips raised while a file is collected (module-level pytest.skip(...,
    # allow_module_level=True) or pytest.importorskip) never reach runtest reports.
    report = yield
    if report.skipped:
        report.outcome = "failed"
        report.longrepr = f"Module-level skips are not allowed: {report.longrepr}"
    return report


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    if report.skipped:
        report.outcome = "failed"
        report.longrepr = f"Skipped/xfailed tests are not allowed: {report.longrepr}"
    return report
