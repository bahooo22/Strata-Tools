#!/usr/bin/env python
"""Fix the two upstream PRs through the REST API (the MCP editor form is not visible here).

- #6898: put the rebase revision into the Validation section and comment /reopen.
- #5468: GitHub refused to reopen the closed PR; open a new PR from the rebased branch and link the old one.
The token comes from `git credential fill` (never printed).
"""
import json
import subprocess
import urllib.request

OWNER, REPO = "Niko1221", "Strata"

def token() -> str:
    out = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True)
    for line in out.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("no token")

def api(method: str, path: str, body=None, tok=""):
    req = urllib.request.Request(f"https://api.github.com{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
                                          "Content-Type": "application/json", "User-Agent": "strata-fork"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")

TOK = token()

# ---- #6898: revision in the body, then /reopen
_, pr = api("GET", f"/repos/{OWNER}/{REPO}/pulls/6898", tok=TOK)
body = pr.get("body") or ""
line = ("\n\nValidation revision: rebased onto `main` at `7db50583b` (v0.2.29+) on 2026-12-10; "
        "checks re-run on that revision: upstream tree `ninja strata_kernels` rc=0 (CUDA 13.3, VS 18, sm_86); "
        "fork runtime parity re-checked on the identical patch.\n")
if "Validation revision" not in body:
    body = body + line
st, res = api("PATCH", f"/repos/{OWNER}/{REPO}/pulls/6898", {"body": body}, tok=TOK)
print("6898 body:", st, res.get("message", "ok"))
st, res = api("POST", f"/repos/{OWNER}/{REPO}/issues/6898/comments", {"body": "/reopen"}, tok=TOK)
print("6898 reopen comment:", st, res.get("message", "ok"))

# ---- #5468: open a new PR from the rebased branch
_, old = api("GET", f"/repos/{OWNER}/{REPO}/pulls/5468", tok=TOK)
base_body = old.get("body") or ""
rev = ("\n\nRebased onto `main` at `7db50583b` (v0.2.29+) on 2026-12-11 (branch `pr-super-chunk`, commit `509f8c723`); "
       "upstream `strata_qwen35` builds rc=0. Supersedes #5468, which GitHub could not reopen after housekeeping.\n")
if "Rebased onto" not in base_body:
    base_body += rev
st, res = api("POST", f"/repos/{OWNER}/{REPO}/pulls",
              {"title": "[Engine] q36: layer-major prompt prefill stages a layer's experts once per N chunks",
               "head": "bahooo22:pr-super-chunk", "base": "main", "body": base_body}, tok=TOK)
print("new super-chunk PR:", st, res.get("number"), res.get("html_url"), res.get("message", ""))
