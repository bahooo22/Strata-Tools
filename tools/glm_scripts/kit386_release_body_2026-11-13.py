"""Тело релиза kit-2026-11-13: дословно, с сохранением на носитель для правки.

Нужно знать фактический текст, а не пересказ: если в теле осталась фраза про «ассета ещё нет»,
после загрузки она станет ложью в витрине, и править её надо точечной заменой, а не на память.
rc=2 - тело не получено; rc=1 - в теле есть устаревшая фраза про отсутствие ассета; 0 - чисто.
"""
import json
import subprocess
import sys
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
TAG = "kit-2026-11-13"
OUT = r"E:/tmp/kit386_release_body.md"
# Фразы, которые становятся ложью в момент публикации ассета.
STALE = ("ассета ещё нет", "ассет не загружен", "пока нет ассета", "no asset yet")


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    return None


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    req = urllib.request.Request("%s/repos/%s/releases/tags/%s" % (API, REPO, TAG),
                                 headers={"User-Agent": "kit-body", "Accept": "application/vnd.github+json",
                                          "Authorization": "token " + tok})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            j = json.loads(resp.read() or b"{}")
    except Exception as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %r" % (e,))
        return 2
    body = j.get("body") or ""
    if not body.strip():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: пустое тело релиза")
        return 2
    print("релиз id=%s tag=%s draft=%s prerelease=%s ассетов=%d"
          % (j.get("id"), j.get("tag_name"), j.get("draft"), j.get("prerelease"),
             len(j.get("assets") or [])))
    print("тело: байт=%d строк=%d имя=%s" % (len(body.encode()), body.count("\n") + 1, j.get("name")))
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body)
    print("сохранено: %s" % OUT)
    print("--- начало тела ---")
    print(body[:1200])
    print("--- конец тела ---")
    print(body[-600:])
    hits = [p for p in STALE if p.lower() in body.lower()]
    if hits:
        print("НАХОДКА: устаревшие фразы про отсутствие ассета: %s" % ", ".join(hits))
        return 1
    print("устаревших фраз про отсутствие ассета нет")
    return 0


if __name__ == "__main__":
    sys.exit(main())
