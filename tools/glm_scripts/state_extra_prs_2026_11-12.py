"""Состояние отдельных номеров PR/issue, которых нет в списке KNOWN у check_our_prs.

    python state_extra_prs_2026_11-12.py

Для каждого номера пробует и `pulls`, и `issues` (404 на одном из них — норма: это другой тип
объекта), печатает state/merged/closed/комментарии/updated и тело последних двух комментариев
после порога. Токен берёт из git credential, не печатает его.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
SINCE = "2026-11-08"
ITEMS = [
    ("ggml-org/llama.cpp", 30250),
    ("Niko1221/Strata", 5595),
    ("Niko1221/Strata", 5044),
]


def token() -> str:
    r = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=30)
    for line in (r.stdout or "").splitlines():
        if line.startswith("password="):
            return line[9:].strip()
    return ""


def get(path: str, tok: str):
    req = urllib.request.Request(API + path, headers={
        "User-Agent": "baahooo-read-only", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"})
    if tok:
        req.add_header("Authorization", "Bearer " + tok)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return {"__error__": f"HTTP {e.code}"}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    tok = token()
    print(f"токен: {'есть' if tok else 'нет — анонимный GET'}")
    for repo, n in ITEMS:
        obj = get(f"/repos/{repo}/pulls/{n}", tok)
        kind = "PR"
        if "__error__" in obj:
            obj = get(f"/repos/{repo}/issues/{n}", tok)
            kind = "issue"
        if "__error__" in obj:
            print(f"{repo}#{n}: обе точки (pulls, issues) вернули {obj['__error__']} — не проверено")
            continue
        print(f"\n{repo}#{n} [{kind}]: {obj.get('title', '')[:80]}")
        print(f"  state={obj.get('state')} merged={obj.get('merged')} merged_at={obj.get('merged_at')} "
              f"closed_at={obj.get('closed_at')} upd={obj.get('updated_at')}")
        com = get(f"/repos/{repo}/issues/{n}/comments?per_page=100", tok)
        com = com if isinstance(com, list) else []
        fresh = [c for c in com if (c.get("created_at") or "") >= SINCE]
        print(f"  комментариев всего {len(com)}, новых с {SINCE}: {len(fresh)}")
        for c in fresh[-3:]:
            u = ((c.get("user") or {}).get("login") or "?")
            print(f"   [{(c.get('created_at') or '')[:16]}] {u}: {(c.get('body') or '')[:260]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
