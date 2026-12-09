#!/usr/bin/env python3
"""В каких ветках форка llama.cpp лежит kit-build-cuda.yml и на чём он там триггерится.

Зачем: push-прогоны сборки берут workflow из целевой ветки, а правку я отправила в
master. Пока не снято, в какой ветке живой yml и есть ли в ней push:, утверждать, что
требование «компиляции только по требованию» выполнено, нельзя.

Печатает для каждой ветки: sha, размер, содержимое блока on: (непустые строки до
permissions:) и отметку push-триггера; отдельно - размер локальной копии llama-kit.

Использование: python -X utf8 kit369_llama_branch_workflows_2026-11-13.py [ветка ...]
Коды: 0 - ни в одной проверенной ветке нет push:, 1 - где-то остался push:,
2 - проверка не состоялась (нет токена, сети, ни одной читаемой ветки).
"""
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/llama.cpp"
PATH = ".github/workflows/kit-build-cuda.yml"
BRANCHES = sys.argv[1:] or ["master", "kit-all-sync", "kit-all", "kit-ci-live", "main"]
LOCAL = r"C:/Projects/Strata-3060Ti/llama-kit/.github/workflows/kit-build-cuda.yml"


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % msg)
    raise SystemExit(2)


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=30)
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    die("токен не получен")


def req(url, tok):
    r = urllib.request.Request(url, headers={"User-Agent": "kit-branch-workflows",
                                             "Authorization": "Bearer " + tok,
                                             "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(r, timeout=90) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:200].decode("utf-8", "replace")
    except Exception as e:
        die("сетевой сбой: %r" % (e,))


tok = token()
if os.path.isfile(LOCAL):
    with open(LOCAL, "rb") as fh:
        b = fh.read()
    print("локальная копия llama-kit: байт=%d" % len(b))
    txt = b.decode("utf-8", "replace")
    blk = txt[txt.index("on:"):txt.index("permissions:")] if "on:" in txt and "permissions:" in txt else ""
    print("   блок on: " + " | ".join(l.strip() for l in blk.splitlines() if l.strip())[:180])

seen = 0
push_any = False
for br in BRANCHES:
    st, body = req("%s/repos/%s/contents/%s?ref=%s" % (API, REPO, PATH, br), tok)
    if st == 404:
        print("%-14s файла нет (404)" % br)
        continue
    if st != 200 or not isinstance(body, dict) or not body.get("content"):
        print("%-14s HTTP %s %s" % (br, st, str(body)[:120]))
        continue
    seen += 1
    txt = base64.b64decode(body["content"]).decode("utf-8")
    has_push = "\n  push:" in txt or "\n  push :" in txt
    push_any = push_any or has_push
    blk = ""
    if "on:" in txt and "permissions:" in txt:
        blk = txt[txt.index("on:"):txt.index("permissions:")]
    print("%-14s sha=%s байт=%s push-триггер=%s" %
          (br, str(body["sha"])[:10], body.get("size"), has_push))
    for ln in [l for l in blk.splitlines() if l.strip()][:6]:
        print("      " + ln[:130])
if not seen:
    die("ни в одной ветке файл не читается")
print("ИТОГ: веток с файлом=%d push-триггер остался=%s" % (seen, push_any))
raise SystemExit(1 if push_any else 0)
