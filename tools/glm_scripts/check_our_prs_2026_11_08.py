"""Проверка состояния НАШИХ PR и issues через GitHub REST (только GET, ничего не отправляет).

    python check_our_prs_2026_11_08.py [--since 2026-11-07]

Делает два шага:
  1) поиск всех PR/issue автора bahooo22 в ggml-org/llama.cpp и Niko1221/Strata (номера и заголовки),
     чтобы сверить список с известным из артефактов 07.11;
  2) по каждому номеру: состояние, draft, mergeable/mergeable_state, head/base sha, drift базы
     (compare behind_by), счётчики комментариев/ревью и последние тела после --since,
     итог check-runs по head sha, сверка с baseline-вершинами 07.11.

Пишет: E:/tmp/our-prs-raw.json (дословный API) и glm/<сегодня>/our-prs-check-<сегодня>.md
(выжимка по-русски, иероглифы помечаются [CJK n] и переводятся вручную).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
UA = "baahoo-strata-read-only"
CJK = re.compile(r"[\u3000-\u30ff\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff01-\uff5e]")

# baseline-вершины по состоянию на 07.11 (артефакт 2026-11-05_session/pr-post-publish-audit.md)
BASELINE_SHA = {
    ("Niko1221/Strata", 5466): "e74ccf1e",
    ("Niko1221/Strata", 5467): "04d13e7a",
    ("Niko1221/Strata", 5468): "f4324e03",
}
KNOWN = [
    ("Niko1221", "Strata", 5466, "PR"),
    ("Niko1221", "Strata", 5467, "PR"),
    ("Niko1221", "Strata", 5468, "PR"),
    ("Niko1221", "Strata", 5464, "issue"),
    ("Niko1221", "Strata", 5465, "issue"),
    ("ggml-org", "llama.cpp", 31850, "PR"),
]


def token_from_git() -> str:
    """Токен из git credential. Не печатать и не сохранять: только в памяти процесса."""
    try:
        r = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                           capture_output=True, text=True, timeout=30)
    except Exception:  # noqa: BLE001
        return ""
    for line in (r.stdout or "").splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    return ""


def get(path: str, token: str, tries: int = 4):
    req = urllib.request.Request(f"{API}{path}", headers={
        "User-Agent": UA, "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code == 404:
                return {"__error__": "404"}
            if e.code in (403, 429, 500, 502, 503, 504):
                time.sleep(3 * (i + 1))
                continue
            raise
        except Exception as e:  # noqa: BLE001
            last = repr(e)
            time.sleep(3 * (i + 1))
    return {"__error__": str(last)}


def pages(path: str, token: str):
    out, page = [], 1
    while True:
        chunk = get(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}", token)
        if not isinstance(chunk, list) or not chunk:
            return out
        out.extend(chunk)
        if len(chunk) < 100:
            return out
        page += 1


def scrub(s: str) -> str:
    return CJK.sub(lambda m: f"[CJK {len(m.group(0))}]", (s or "").replace("\r\n", "\n").replace("\r", "\n"))


def who(x) -> str:
    return ((x or {}).get("user") or {}).get("login", "?")


def pr_block(owner: str, repo: str, n: int, token: str, since: str) -> dict:
    base = f"/repos/{owner}/{repo}/pulls/{n}"
    pr = get(base, token)
    if "__error__" in pr:
        return {"kind": "PR", "owner": owner, "repo": repo, "n": n, **pr}
    head = (pr.get("head") or {}).get("sha", "")
    bsha = (pr.get("base") or {}).get("sha", "")
    cmp_ = get(f"/repos/{owner}/{repo}/compare/{bsha}...{head}", token) if bsha and head else {}
    revs = pages(f"{base}/reviews", token)
    rcom = pages(f"{base}/comments", token)
    icom = pages(f"/repos/{owner}/{repo}/issues/{n}/comments", token)
    checks = get(f"/repos/{owner}/{repo}/commits/{head}/check-runs", token) if head else {}
    runs = (checks.get("check_runs") or []) if isinstance(checks, dict) else []
    fresh = [c for c in icom + rcom if (c.get("created_at") or "") >= since]
    return {
        "kind": "PR", "owner": owner, "repo": repo, "n": n,
        "title": scrub(pr.get("title", "")),
        "author": who(pr), "state": pr.get("state"), "draft": pr.get("draft"),
        "merged": pr.get("merged"), "merged_at": pr.get("merged_at"), "closed_at": pr.get("closed_at"),
        "mergeable": pr.get("mergeable"), "mergeable_state": pr.get("mergeable_state"),
        "commits": pr.get("commits"), "changed_files": pr.get("changed_files"),
        "additions": pr.get("additions"), "deletions": pr.get("deletions"),
        "head_sha": head, "base_sha": bsha,
        "head_repo": ((pr.get("head") or {}).get("repo") or {}).get("full_name", "?"),
        "head_ref": (pr.get("head") or {}).get("ref"),
        "updated_at": pr.get("updated_at"),
        "behind_by": cmp_.get("behind_by"), "ahead_by": cmp_.get("ahead_by"),
        "reviews": [(who(r.get("user")), r.get("state"), (r.get("submitted_at") or "")[:16]) for r in revs],
        "n_review_comments": len(rcom), "n_issue_comments": len(icom),
        "new_since": len(fresh),
        "new_bodies": [[(c.get("created_at") or "")[:16], who(c),
                        scrub(c.get("body", ""))[:900], c.get("html_url", "")] for c in fresh],
        "check_runs": [(c.get("name"), c.get("status"), c.get("conclusion")) for c in runs],
        "url": pr.get("html_url"),
    }


def issue_block(owner: str, repo: str, n: int, token: str, since: str) -> dict:
    it = get(f"/repos/{owner}/{repo}/issues/{n}", token)
    if "__error__" in it:
        return {"kind": "issue", "owner": owner, "repo": repo, "n": n, **it}
    com = pages(f"/repos/{owner}/{repo}/issues/{n}/comments", token)
    fresh = [c for c in com if (c.get("created_at") or "") >= since]
    return {
        "kind": "issue", "owner": owner, "repo": repo, "n": n,
        "title": scrub(it.get("title", "")), "author": who(it), "state": it.get("state"),
        "state_reason": it.get("state_reason"), "comments": it.get("comments"),
        "is_pr": "pull_request" in it, "updated_at": it.get("updated_at"),
        "new_since": len(fresh),
        "new_bodies": [[(c.get("created_at") or "")[:16], who(c),
                        scrub(c.get("body", ""))[:900], c.get("html_url", "")] for c in fresh],
        "url": it.get("html_url"),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2026-11-07")
    ap.add_argument("--author", default="bahooo22")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    tok = token_from_git()
    print(f"токен: {'есть (' + str(len(tok)) + ' симв.)' if tok else 'нет — анонимный GET'}")

    found = {}
    for owner_repo in ("ggml-org/llama.cpp", "Niko1221/Strata"):
        q = urllib.parse.quote(f"repo:{owner_repo} author:{a.author} type:pr")
        r = get(f"/search/issues?q={q}", tok)
        items = r.get("items") or [] if isinstance(r, dict) else []
        print(f"PR автора {a.author} в {owner_repo}: {len(items)} (total_count={r.get('total_count','?')})")
        for it in items:
            n = it.get("number")
            found[f"{owner_repo}#{n}"] = {"title": scrub(it.get("title", "")),
                                          "state": it.get("state"),
                                          "merged": (it.get("pull_request") or {}).get("merged_at"),
                                          "updated": it.get("updated_at")}
        if isinstance(r, dict) and r.get("__error__"):
            print(f"  ошибка поиска: {r['__error__']}")

    blocks = []
    for owner, repo, n, kind in KNOWN:
        b = (pr_block(owner, repo, n, tok, a.since) if kind == "PR"
             else issue_block(owner, repo, n, tok, a.since))
        blocks.append(b)
        print(f"{owner}/{repo}#{n} [{kind}]: {b.get('state')}/"
              f"{b.get('draft') if kind=='PR' else b.get('state_reason')} "
              f"mergeable={b.get('mergeable')} behind_by={b.get('behind_by')} "
              f"новых с {a.since}: {b.get('new_since')}")

    tmp = pathlib.Path(r"E:\tmp")
    (tmp / "our-prs-raw.json").write_text(
        json.dumps({"found": found, "blocks": blocks}, ensure_ascii=False, indent=1), encoding="utf-8")

    ses = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm") / f"{dt.date.today():%Y-%m-%d}_session"
    ses.mkdir(parents=True, exist_ok=True)
    dig = ses / f"our-prs-check-{dt.date.today():%Y-%m-%d}.md"
    L = [f"# Проверка наших PR и issues (снимок {dt.datetime.now():%Y-%m-%d %H:%M}, порог «свежего» — {a.since})", ""]
    L.append(f"## найденные PR автора {a.author} (search API)")
    for k, v in sorted(found.items()):
        L.append(f"- {k}: {v['title'][:90]} | состояние {v['state']} | merged {v['merged']} | upd {v['updated']}")
    if not found:
        L.append("- поиск ничего не вернул — считать это провалом меры, а не «нет PR»")
    L.append("")
    for b in blocks:
        key = f"{b['owner']}/{b['repo']}#{b['n']}"
        L.append(f"## {key} — {b.get('title','?')}")
        L.append("")
        if b.get("__error__"):
            L.append(f"- ошибка GET: {b['__error__']} — точка не проверена")
            L.append("")
            continue
        if b["kind"] == "PR":
            bs = next((v for (k, n), v in BASELINE_SHA.items()
                       if k == f"{b['owner']}/{b['repo']}" and n == b["n"]), None)
            same = "?" if not bs else ("совпал" if (b.get("head_sha") or "").startswith(bs) else "СДВИНУТ")
            L.append(f"- состояние: {b['state']}, черновик: {b['draft']}, merged: {b['merged']} "
                     f"(closed {b.get('closed_at')})")
            L.append(f"- mergeable: {b['mergeable']}, mergeable_state: {b['mergeable_state']}")
            L.append(f"- вершина: {b['head_sha'][:10]} из {b['head_repo']}:{b['head_ref']}, "
                     f"база {b['base_sha'][:10]}, drift базы behind_by={b['behind_by']}, ahead_by={b['ahead_by']}")
            L.append(f"- baseline 07.11 `{bs}` → {same}")
            L.append(f"- объём: коммитов {b['commits']}, файлов {b['changed_files']}, "
                     f"+{b['additions']} / -{b['deletions']}, обновлён {b['updated_at']}")
            L.append(f"- ревью: {len(b['reviews'])} — {', '.join(f'{u}:{s}@{d}' for u, s, d in b['reviews'][:12]) or 'нет'}")
            L.append(f"- комментариев к коду {b['n_review_comments']}, к обсуждению {b['n_issue_comments']}, "
                     f"новых с {a.since}: {b['new_since']}")
            L.append(f"- check-runs ({len(b['check_runs'])}): "
                     f"{', '.join(f'{n0}={c0 or st}' for n0, st, c0 in b['check_runs'][:12]) or 'нет'}")
            if b["new_bodies"]:
                L.append(f"- ### новое с {a.since}")
                for d, u, body, url in b["new_bodies"]:
                    L.append(f"  - [{d}] {u}: {body[:700]}")
                    L.append(f"    ссылка: {url}")
        else:
            L.append(f"- состояние: {b['state']} ({b['state_reason']}), комментариев {b['comments']}, "
                     f"новых с {a.since}: {b['new_since']}, обновлён {b['updated_at']}")
            if b["new_bodies"]:
                for d, u, body, url in b["new_bodies"]:
                    L.append(f"  - [{d}] {u}: {body[:700]}")
                    L.append(f"    ссылка: {url}")
        L.append("")
    txt = "\n".join(L) + "\n"
    dig.write_text(txt, encoding="utf-8")
    print(f"raw: {tmp / 'our-prs-raw.json'}")
    print(f"digest: {dig} строк {len(txt.splitlines())} байт {dig.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
