"""Создаёт issues и draft-PR для Strata и llama.cpp по публикационному комплекту.

    python create_strata_prs.py [--dry-run]

Токен берётся из git credential helper (github.com) и никогда не печатается.
Payloads читаются из glm/2026-11-05_session/pr-publication-kit.md (fenced json блоки:
первые 4 — PR'ы, следующие 2 — issues). Скрипт идемпотентен: существующие issue по
точному title и открытые PR с тем же head переиспользуются/пропускаются.
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.request

KIT = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-05_session\pr-publication-kit.md")
SHA = {
    "pr-serve-oom-mib": "e74ccf1e",
    "pr-fa-mma": "04d13e7a",
    "pr-super-chunk": "f4324e03",
    "pr-h2d-event-lifetime": "97301c53e",
}
API = "https://api.github.com"


def token() -> str:
    out = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True, text=True, check=True,
    ).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("в credential helper нет пароля для github.com")


def api(method: str, path: str, tok: str, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API + path, data=data, method=method, headers={
        "Authorization": "token " + tok,
        "Accept": "application/vnd.github+json",
        "User-Agent": "strata-pr-kit/1.0",
        "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        raise SystemExit("HTTP %s %s %s: %s" % (e.code, method, path, body[:500]))


def parse_kit() -> list[dict]:
    text = KIT.read_text(encoding="utf-8")
    blocks = re.findall(r"```json\n(.*?)```", text, re.S)
    return [json.loads(b) for b in blocks]


def find_issue(tok: str, title: str):
    q = urllib.parse.quote('repo:Niko1221/Strata in:title "%s"' % title)
    res = api("GET", "/search/issues?q=" + q, tok)
    for it in res.get("items", []):
        if it.get("title") == title:
            return it
    return None


def find_pr(tok: str, head: str, base_repo: str):
    owner, branch = head.split(":", 1)
    pulls = api("GET", "/repos/%s/pulls?state=open&head=%s:%s" % (base_repo, owner, branch), tok)
    return pulls[0] if pulls else None


def main() -> int:
    dry = "--dry-run" in sys.argv
    tok = token()
    blocks = parse_kit()
    prs, issues = blocks[:4], blocks[4:6]
    if not dry:
        print("kit: %d PR payloads, %d issue payloads" % (len(prs), len(issues)))

    created_issues = {}
    for item in issues:
        found = find_issue(tok, item["title"])
        if found:
            created_issues[item["title"]] = found["html_url"]
            print("issue уже есть: #%d %s" % (found["number"], found["html_url"]))
            continue
        if dry:
            print("[dry] создал бы issue:", item["title"])
            created_issues[item["title"]] = "<dry>"
            continue
        res = api("POST", "/repos/Niko1221/Strata/issues", tok, item)
        created_issues[item["title"]] = res["html_url"]
        print("issue создан: #%d %s" % (res["number"], res["html_url"]))

    oom_url = created_issues.get("[Engine] q36: report need/free MiB on expert-buffer and staging OOM", "")
    fa_url = created_issues.get("[Engine] q36: flash attention for the prompt", "")

    for pr in prs:
        body = pr["body"]
        body = body.replace("<SHA>", SHA.get(pr["head"].split(":", 1)[1], "<SHA>"))
        if pr["head"].endswith("pr-serve-oom-mib"):
            body = body.replace("<ISSUE_URL>", oom_url).replace("Tracking issue: .", "Tracking issue: none.")
        elif pr["head"].endswith("pr-fa-mma"):
            body = body.replace("<ISSUE_URL>", fa_url).replace("Tracking issue: .", "Tracking issue: none.")
        elif pr["head"].endswith("pr-super-chunk"):
            body = body.replace(
                "Tracking issue: <ISSUE_URL>.",
                "Related: #3976 is the layer-major walk of the src/prefill engine; the q36 native path "
                "this PR changes does not run Prefill and has no layer-major mode.",
            )
        pr = dict(pr, body=body)

        repo = "ggml-org/llama.cpp" if "llama.cpp" in pr["head"] or pr["base"] == "master" else "Niko1221/Strata"
        head = pr["head"]
        found = find_pr(tok, head, repo)
        if found:
            print("PR уже открыт: #%d %s" % (found["number"], found["html_url"]))
            continue
        if dry:
            print("[dry] создал бы PR:", pr["title"], "->", repo)
            continue
        res = api("POST", "/repos/%s/pulls" % repo, tok, pr)
        print("PR создан: #%d %s (%s)" % (res["number"], res["html_url"], repo))
    return 0


if __name__ == "__main__":
    import urllib.parse  # noqa: E402  (используется в find_issue)
    sys.exit(main())
