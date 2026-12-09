#!/usr/bin/env python3
"""Происхождение слов из ядра фильтра: апстримные они или только наши.

Смысл: запись, в которой мелькает --vram-reserve-mib, касается нас ровно в той
степени, в какой этот флаг наш. Если флаг живёт в апстриме с самого начала, это
просто апстримный флаг и «пересечение с нашей сборкой» утверждать нельзя.

Мера — поиск по коду апстрима (Search API, endpoint /search/code) плюс grep по
локальному форку как второй канал. Запуск:
    python -X utf8 kit501_axis_provenance_2026-11-13.py
Коды выхода: 0 — все слова проверены, 1 — проверка полная и есть «только наши»,
2 — хотя бы один запрос не состоялся.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
REPOS = ["Niko1221/Strata", "ggml-org/llama.cpp"]
WORDS = ["vram-reserve-mib", "vram_reserve_mib", "fit_max_tokens", "conf_steps",
         "mtp-q4", "mtp_q4", "mem_large_pages", "partial_pin", "partial-pin",
         "moe-cache-mib", "att-mb", "draft-vocab", "strata_kq", "gpu-infer-kit",
         "bahooo22", "sm_86", "STRATA_PARTIAL_PIN_SLICED"]

LOCAL = {
    "engine": pathlib.Path("C:/Projects/Strata-3060Ti/engine"),
    "llama": pathlib.Path("C:/Projects/Strata-3060Ti/llama.cpp"),
}


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    return ""


TOK = token()
deads: list = []


def search_code(q: str):
    url = "%s/search/code?%s" % (API, urllib.parse.urlencode({"q": q, "per_page": 10}))
    req = urllib.request.Request(url, headers={
        "User-Agent": "strata-kit-ci/1.0",
        "Accept": "application/vnd.github+json",
    })
    if TOK:
        req.add_header("Authorization", "token " + TOK)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                obj = json.loads(r.read() or b"null")
            return int(obj.get("total_count") or 0), 200
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429) and attempt < 2:
                time.sleep(20)
                continue
            deads.append("%s -> HTTP %s" % (url, exc.code))
            return -1, exc.code
        except Exception as exc:                                # noqa: BLE001
            if attempt < 2:
                time.sleep(10)
                continue
            deads.append("%s -> %s" % (url, exc))
            return -1, 0
    return -1, 0


def local_grep(word: str) -> int:
    """Число файлов локального форка, где стоит слово (второй канал, без сети)."""
    total = 0
    for label, root in LOCAL.items():
        if not root.exists():
            continue
        p = subprocess.run(["git", "-C", str(root), "grep", "-l", "-i", "--", word],
                           capture_output=True, text=True)
        if p.returncode not in (0, 1):
            deads.append("git grep %s в %s -> rc=%d %s"
                         % (word, label, p.returncode, p.stderr.strip()[:120]))
            continue
        total += len([x for x in p.stdout.splitlines() if x])
    return total


def main() -> int:
    print("токен: %s" % ("есть (%d симв.)" % len(TOK) if TOK else "НЕТ"))
    rows = []
    for w in WORDS:
        per_repo = {}
        for r in REPOS:
            n, code = search_code('%s repo:%s' % (w, r))
            if code != 200:
                per_repo[r] = "не состоялся(%s)" % code
            else:
                per_repo[r] = n
            time.sleep(2.5)
        loc = local_grep(w)
        rows.append((w, per_repo, loc))
        print("%-26s Strata=%-6s llama=%-6s локально(файлов)=%d"
              % (w, per_repo[REPOS[0]], per_repo[REPOS[1]], loc))

    out = pathlib.Path("E:/tmp/axis-provenance-2026-11-13.json")
    out.write_text(json.dumps({"words": [
        {"word": w, "upstream": p, "local_files": loc} for w, p, loc in rows
    ], "dead": deads}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("первичник -> %s" % out)
    print("несостоявшихся запросов=%d" % len(deads))
    if deads:
        return 2
    only_ours = [w for w, p, loc in rows if all(v == 0 for v in p.values())]
    print("только наши (в апстриме не найдено): %s" % (", ".join(only_ours) or "—"))
    return 1 if only_ours else 0


if __name__ == "__main__":
    sys.exit(main())
