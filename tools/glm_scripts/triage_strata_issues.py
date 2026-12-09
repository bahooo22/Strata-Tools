"""Полный триаж открытых issues Niko1221/Strata: области, баги, PR, счётчики.

    python triage_strata_issues.py --out E:/.../glm/2026-11-02_session
"""
from __future__ import annotations

import argparse
import json
import pathlib
import time
import urllib.error
import urllib.request

API = "https://api.github.com/repos/Niko1221/Strata/issues"
BUG = ("crash", "error", "fail", "exception", "oom", "out of memory", "hang", "freeze",
       "regression", "bug", "broken", "segfault", "exit code", "invalid", "cannot",
       "won't", "doesn't", "abort", "stuck", "wrong", "miss")
FEATURE = ("add ", "support", "request", "feature", "consider", "would be", "proposal")
AREAS = ("Engine", "TUI", "GUI", "Benchmark", "Docs", "Other")


def get(url: str) -> tuple[list[dict], str]:
    req = urllib.request.Request(url, headers={"User-Agent": "strata-triage",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.load(r)
        link = r.headers.get("Link", "")
    nxt = ""
    for part in link.split(","):
        if 'rel="next"' in part:
            nxt = part.split("<", 1)[1].split(">", 1)[0]
    return data, nxt


def area(title: str) -> str:
    for a in AREAS:
        if title.startswith(f"[{a}]"):
            return a
    return "Other"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--pages", type=int, default=60)
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    items: list[dict] = []
    url = f"{API}?state=open&per_page=100"
    for page in range(1, a.pages + 1):
        try:
            data, url = get(url)
        except urllib.error.HTTPError as e:
            print("HTTP", e.code, "page", page, e.read()[:200])
            break
        except Exception as e:
            print("stop", page, type(e).__name__, e)
            break
        print("page", page, len(data))
        items.extend(data)
        if not url or len(data) < 100:
            break
        time.sleep(0.3)
    (out / "strata-issues-open.json").write_text(json.dumps(items, ensure_ascii=False, indent=1),
                                                 encoding="utf-8")
    issues = [x for x in items if "pull_request" not in x]
    prs = [x for x in items if "pull_request" in x]
    bugs = []
    for x in issues:
        text = (x.get("title", "") + "\n" + (x.get("body") or "")).lower()
        if any(k in text for k in BUG):
            bugs.append(x)
    lines = [f"# Открытые issues Niko1221/Strata\n",
             f"Всего: {len(items)}, issues: {len(issues)}, PR: {len(prs)}, баг-подобных: {len(bugs)}\n",
             "| область | issues | баг-подобных | PR |", "| --- | ---: | ---: | ---: |"]
    for ar in AREAS:
        ii = [x for x in issues if area(x.get("title", "")) == ar]
        bb = [x for x in bugs if area(x.get("title", "")) == ar]
        pp = [x for x in prs if area(x.get("title", "")) == ar]
        lines.append(f"| {ar} | {len(ii)} | {len(bb)} | {len(pp)} |")
    lines += ["", "## Баг-подобные Engine", ""]
    for x in bugs:
        if area(x.get("title", "")) != "Engine":
            continue
        labels = ",".join(l.get("name", "") for l in x.get("labels", []))
        lines.append(f"- #{x['number']} {x['title']}  \n  labels: {labels}; comments: {x.get('comments', 0)}; "
                     f"updated: {x.get('updated_at', '')[:10]}")
    lines += ["", "## Баг-подобные вне Engine", ""]
    for x in bugs:
        if area(x.get("title", "")) == "Engine":
            continue
        labels = ",".join(l.get("name", "") for l in x.get("labels", []))
        lines.append(f"- #{x['number']} [{area(x.get('title', ''))}] {x['title']}  \n  "
                     f"labels: {labels}; comments: {x.get('comments', 0)}")
    (out / "issues-triage.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("журнал:", out / "issues-triage.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
