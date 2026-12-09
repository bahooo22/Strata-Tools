#!/usr/bin/env python3
"""Три вопроса перед любой правкой .github/workflows в форке llama.cpp.

1. Какие исходные ветки у ОТКРЫТЫХ pull request-ов этого форка: если bench-3060ti кормит PR
   в ggml-org, массовое удаление чужих workflow-файлов уехало бы в дифф PR и его бы завернули.
2. Как именно закрывали это же в kit-all-sync (номер и состав коммита-удаления) - чтобы
   повторять прецедент, а не изобретать второй способ.
3. Какие триггеры у НАШИХ файлов в fork/master, kit-all-sync и bench-3060ti: там обязано быть
   только workflow_dispatch (компиляция по требованию), любой push - дефект.

Коды: 0 - ответов достаточно и наших файлов по push не запускается; 1 - у наших файлов есть
push (дефект) или bench-3060ti кормит открытый PR (удалять нельзя); 2 - проверка не состоялась.
"""
import json
import re
import subprocess
import sys
import urllib.request

REPO = "bahooo22/llama.cpp"
UA = {"User-Agent": "kit468", "Accept": "application/vnd.github+json"}
LLAMA = "C:/Projects/Strata-3060Ti/llama.cpp"
OURS = ["kit-build-cuda.yml", "kit-build.yml", "kit-release.yml"]


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % msg)
    raise SystemExit(2)


p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
if p.returncode != 0:
    die("git credential fill отказал: %s" % p.stderr.strip()[:100])
tok = ""
for line in p.stdout.splitlines():
    k, _, v = line.partition("=")
    if k.strip() == "password" and v.strip():
        tok = v.strip()
if not tok:
    die("в credential fill нет password для github.com")


def api(url):
    req = urllib.request.Request(url, headers=dict(UA, Authorization="Bearer " + tok))
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        die("API %s не ответил: %s" % (url.split("?")[0], str(e)[:100]))


bad = 0
print("=== 1. открытые pull request-ы форка: исходные ветки ===")
prs = api("https://api.github.com/repos/%s/pulls?state=open&per_page=100" % REPO)
if not isinstance(prs, list):
    die("_pulls вернул не список")
print("  открытых=%d" % len(prs))
for pr in prs:
    head = (pr.get("head") or {}).get("label") or "?"
    print("  #%s head=%s base=%s (%s)" % (pr["number"], head,
                                          (pr.get("base") or {}).get("label"),
                                          (pr.get("title") or "")[:60]))
    if head.startswith("%s:bench-3060ti" % REPO.split("/")[0]):
        print("  ВНИМАНИЕ: bench-3060ti кормит открытый PR #%s" % pr["number"])
        bad = max(bad, 1)

print("\n=== 2. прецедент удаления в kit-all-sync ===")
log = subprocess.run(["git", "-C", LLAMA, "log", "--oneline", "--diff-filter=D", "-n", "5",
                      "--name-only", "kit-all-sync", "--", ".github/workflows"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace")
if log.returncode != 0:
    die("git log по kit-all-sync вернул rc=%d: %s" % (log.returncode, log.stderr.strip()[:100]))
lines = [x for x in (log.stdout or "").splitlines() if x.strip()]
if not lines:
    die("в kit-all-sync не найдено ни одного коммита, удалявшего .github/workflows - "
        "прецедента нет, спрашивать нечего")
print("  найдено строк с удалёнными файлами=%d" % len(lines))
for x in lines[:14]:
    print("   ", x.strip()[:110])
if len(lines) > 14:
    print("    ... ещё %d" % (len(lines) - 14))

print("\n=== 3. триггеры наших файлов по трём веткам ===")
for br in ("fork/master", "kit-all-sync", "bench-3060ti"):
    have = subprocess.run(["git", "-C", LLAMA, "ls-tree", "--name-only", "-r", br,
                           ".github/workflows/"], capture_output=True, text=True)
    if have.returncode != 0:
        die("ls-tree по %s вернул rc=%d" % (br, have.returncode))
    files = [f for f in (have.stdout or "").splitlines() if f.strip()]
    ours = [f for f in files if f.split("/")[-1] in OURS]
    print("  %s: всего workflow-файлов=%d, наших=%d" % (br, len(files), len(ours)))
    for f in ours:
        body = subprocess.run(["git", "-C", LLAMA, "show", "%s:%s" % (br, f)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if body.returncode != 0:
            die("show %s:%s не отработал" % (br, f))
        block = re.search(r"^on:\n(.*?)(?=^\S)", body.stdout, re.S | re.M)
        keys = re.findall(r"^  (\w[\w-]*):", block.group(1) if block else "", re.M)
        text = block.group(1) if block else body.stdout
        if re.search(r"^on:\s.*push", body.stdout, re.M):
            keys.append("push(inline)")
        reactive = [k for k in keys if k in ("push", "schedule")]
        print("    %s: триггеры=%s%s" % (f.split("/")[-1], keys,
                                         "  <- РЕАКТИВНЫЙ" if reactive else ""))
        if reactive:
            print("    ДЕФЕКТ: компиляция уйдёт на пуше. Фрагмент: %s"
                  % " ".join(text.split("\n")[:4])[:120])
            bad = max(bad, 1)

print("\nИТОГ: проблем=0" if bad == 0 else "\nИТОГ: проблем=%d" % bad)
raise SystemExit(bad)
