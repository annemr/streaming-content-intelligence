"""Failure alert for the weekly refresh: a GitHub issue.

One open issue collects the failures. The first failure opens it; later failures add a comment,
until someone closes it. The REST calls are the documented ones (GitHub REST API, version
2022-11-28): GET /repos/{repo}/issues, POST /repos/{repo}/issues and
POST /repos/{repo}/issues/{number}/comments. Only the standard library is used, so there is no new
package.

Configuration, from .env (never from git): GITHUB_ALERT_TOKEN, a fine-grained token with
Issues: read and write on this repository only, and GITHUB_ALERT_REPO ("account/name").
GITHUB_API_URL is read so the tests can point the alert at a local stub server.
"""

import json
import os
import urllib.request

TITLE = "Weekly refresh failed (weekly_refresh)"


class AlertError(RuntimeError):
    pass


def _call(method: str, url: str, token: str, body: dict | None = None) -> object:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "sip-weekly-alert")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read() or b"null")
    except OSError as exc:  # URLError and HTTPError are OSErrors
        raise AlertError(f"{method} {url} failed: {exc}") from exc


def send(body: str, env: dict[str, str] | None = None) -> str:
    """Open the alert issue, or comment on the open one. Returns the issue's html_url."""
    env = dict(os.environ if env is None else env)
    token, repo = env.get("GITHUB_ALERT_TOKEN", ""), env.get("GITHUB_ALERT_REPO", "")
    if not token or not repo:
        raise AlertError("GITHUB_ALERT_TOKEN or GITHUB_ALERT_REPO is not set in .env")
    api = env.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
    issues = _call("GET", f"{api}/repos/{repo}/issues?state=open&per_page=100", token)
    # The issues endpoint also lists pull requests; they carry a "pull_request" key.
    open_alert = [i for i in issues if i.get("title") == TITLE and "pull_request" not in i]
    if open_alert:
        issue = open_alert[0]
        _call(
            "POST", f"{api}/repos/{repo}/issues/{issue['number']}/comments", token, {"body": body}
        )
        return issue["html_url"]
    issue = _call("POST", f"{api}/repos/{repo}/issues", token, {"title": TITLE, "body": body})
    return issue["html_url"]
