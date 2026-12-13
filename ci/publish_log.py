#!/usr/bin/env python3
"""Write the tail of the build log and a small status file to the ci-logs
branch (same mechanism as kygowl77/atom-kernel), so the result can be read
with a plain git fetch / contents API call without downloading Actions logs."""
import base64
import json
import os
import urllib.error
import urllib.request

token = os.environ["GH_TOKEN"]
repo = os.environ["REPO"]
run_id = os.environ["RUN_ID"]
commit_sha = os.environ["COMMIT_SHA"]
status = os.environ.get("BUILD_STATUS") or "unknown"
log_path = os.environ.get("LOG_PATH", "kernel_build.log")
branch = os.environ.get("LOG_BRANCH", "ci-logs")

api_base = "https://api.github.com/repos/%s/contents" % repo
headers = {"Authorization": "token %s" % token, "Accept": "application/vnd.github+json"}


def gh_get_sha(path):
    req = urllib.request.Request("%s/%s?ref=%s" % (api_base, path, branch), headers=headers)
    try:
        with urllib.request.urlopen(req) as resp:
            return json.load(resp).get("sha")
    except urllib.error.HTTPError:
        return None


def gh_put(path, content_bytes, message):
    body = {
        "message": message,
        "content": base64.b64encode(content_bytes).decode("ascii"),
        "branch": branch,
    }
    sha = gh_get_sha(path)
    if sha:
        body["sha"] = sha
    req = urllib.request.Request(
        "%s/%s" % (api_base, path),
        data=json.dumps(body).encode("utf-8"),
        method="PUT",
        headers=dict(headers, **{"Content-Type": "application/json"}),
    )
    with urllib.request.urlopen(req) as resp:
        resp.read()


if os.path.exists(log_path):
    with open(log_path, "rb") as f:
        tail = f.read()[-200000:]
else:
    tail = b"(no log produced)"

gh_put("latest.log", tail, "ci: build log run %s (%s)" % (run_id, status))
status_obj = {
    "run_id": run_id,
    "status": status,
    "commit": commit_sha,
    "run_url": "https://github.com/%s/actions/runs/%s" % (repo, run_id),
}
gh_put("status.json", json.dumps(status_obj, indent=2).encode("utf-8"),
       "ci: status run %s (%s)" % (run_id, status))
print("Published build log and status for run %s (%s) to %s" % (run_id, status, branch))
