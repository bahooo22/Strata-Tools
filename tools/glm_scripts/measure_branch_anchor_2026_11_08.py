"""Мерка якоря базы в тексте документа: от какого коммита ветка реально ответвлена.

    python measure_branch_anchor_2026_11_08.py <owner/repo> <база> <головка> <проверяемый короткий sha>

Зачем: в docs/research/fa-attention.md стоит строка "Branch `fa-mma`, base `main` 8ee1f346.". Имя ветки
уже проверено (fa-mma -> 404, pr-fa-mma -> 200), а номер базы не проверялся ни разу. Утверждение про
базу в опубликованном документе обязано быть снятой меркой, а не памятью автора.

Мера берётся из GitHub compare API:

    GET /repos/{repo}/compare/{база}...{головка}

поле merge_base_commit.sha - это общий предок, то есть настоящая база ветки относительно кончика базы.
Дополнительно проверяется сам утверждённый sha: существует ли он в репозитории и какова его дата.

Только GET. Токен берётся из git credential внутри скрипта, значение не печатается.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com"
HDR = {"User-Agent": "bahooo22-local-probe", "Accept": "application/vnd.github+json"}
CJK = re.compile("[\\u3040-\\u30ff\\u3400-\\u4dbf\\u4e00-\\u9fff\\uf900-\\ufaff\\uff00-\\uffef]")


def scrub(txt: str) -> str:
    if not txt:
        return ""
    n = len(CJK.findall(txt))
    t = CJK.sub("?", txt).replace("\r\n", "\n").replace("\r", "\n")
    return t + (f"\n[CJK {n}]\n" if n else "")


def token_from_git() -> str:
    r = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n", capture_output=True, text=True, timeout=30)
    for line in (r.stdout or "").splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    return ""


def get(url: str, tok: str):
    """Возвращает (json | None, код HTTP). 404 - результат мерки, а не провал транспорта."""
    hdr = dict(HDR)
    if tok:
        hdr["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(url, headers=hdr)
    last = None
    for wait in (0, 2, 5, 10):
        if wait:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8", "replace")), r.status
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None, 404
            last = e
        except (urllib.error.URLError, TimeoutError) as e:
            last = e
    print(f"МЕРКА НЕ СНИТА: {url} -> {last}", file=sys.stderr)
    return None, -1


def main() -> int:
    if len(sys.argv) != 5:
        print(__doc__)
        return 2
    repo, base, head, claimed = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    tok = token_from_git()
    print(f"токен длины {len(tok)} символов получен (значение не печатается)")

    cmp_, code = get(f"{API}/repos/{repo}/compare/{base}...{head}", tok)
    if code != 200 or not isinstance(cmp_, dict):
        print(f"compare не снят: HTTP {code}")
        return 1

    mb = (cmp_.get("merge_base_commit") or {}).get("sha") or ""
    mb_date = ((cmp_.get("merge_base_commit") or {}).get("commit") or {}).get("committer", {}).get("date", "?")
    print(f"compare {base}...{head}: статус {cmp_.get('status')}, "
          f"ahead_by {cmp_.get('ahead_by')}, behind_by {cmp_.get('behind_by')}, total {cmp_.get('total_commits')}")
    print(f"merge_base = {mb[:10]} (дата {mb_date})")

    tip, tip_code = get(f"{API}/repos/{repo}/commits/{base}", tok)
    tip_sha = (tip or {}).get("sha", "") if tip_code == 200 else "?"
    print(f"кончик {base} = {tip_sha[:10]}")

    cm, cm_code = get(f"{API}/repos/{repo}/commits/{claimed}", tok)
    if cm_code == 404:
        print(f"утверждённый sha {claimed}: 404, такого коммита в {repo} нет")
    elif cm_code == 200:
        sha = cm.get("sha", "")
        date = (cm.get("commit") or {}).get("committer", {}).get("date", "?")
        msg = (cm.get("commit") or {}).get("message", "").splitlines()[0]
        print(f"утверждённый sha {claimed}: существует, {sha[:10]} (дата {date}) | {scrub(msg)[:90]}")
        print(f"  == merge_base? {sha == mb}   == кончик {base}? {sha == tip_sha}")
    else:
        print(f"утверждённый sha {claimed}: мерка не снята (HTTP {cm_code})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
