#!/usr/bin/env python3
"""Контроль после снятия push-триггера в форке llama.cpp.

Меряет два независимых факта:
  1. yml на fork/master больше не содержит push: - то есть правка действительно в ветке, а
     не только в локальном черновике;
  2. ни один workflow форка не стоит в queued/in_progress - коммит Contents API сам по
     себе изменение ref, и если бы триггер остался, эта же правка подняла бы компиляцию.

Использование: python -X utf8 kit368_llama_trigger_check_2026-11-13.py
Коды: 0 - оба факта сошлись, 1 - расходится, 2 - проверка не состоялась.
"""
import json
import re
import subprocess
import urllib.error
import urllib.request

REPO = "bahooo22/llama.cpp"
RAW = ("https://raw.githubusercontent.com/%s/master/"
       ".github/workflows/kit-build-cuda.yml" % REPO)
API = "https://api.github.com/repos/%s/actions/runs?per_page=12" % REPO


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % msg)
    raise SystemExit(2)


def get(url):
    try:
        r = urllib.request.Request(url, headers={"User-Agent": "kit-trigger-check",
                                                 "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(r, timeout=90) as resp:
            raw = resp.read()
            return raw
    except urllib.error.HTTPError as e:
        die("HTTP %s на %s" % (e.code, url[:90]))
    except Exception as e:
        die("сетевой сбой: %r" % (e,))


text = get(RAW).decode("utf-8", "replace")
if len(text) < 1000:
    die("yml короче 1000 байт - чтение не состоялось")
block = text[text.index("on:"):text.index("permissions:")]
push_lines = [ln.strip() for ln in text.splitlines() if re.search(r"push|пуш", ln, re.I)]
print("yml: байт=%d строк=%d" % (len(text.encode()), text.count(chr(10)) + 1))
print("блок on: (первые 8 непустых строк)")
for ln in [l for l in block.splitlines() if l.strip()][:8]:
    print("   " + ln[:120])
print("строк про push/пуш во всём файле: %d" % len(push_lines))
for ln in push_lines:
    print("   " + ln[:140])

runs = json.loads(get(API))
items = runs.get("workflow_runs") or []
if not items:
    die("список прогонов пуст")
active = [r for r in items if r.get("status") in ("queued", "in_progress")]
print("последние прогонов=%d активных=%d" % (len(items), len(active)))
for r in items[:6]:
    print("   %s %-34s %-16s %s/%s" % (r["created_at"], r.get("name"), r.get("event"),
                                        r["status"], r.get("conclusion")))

tree_ok = "push:" not in block
print("ВЕРДИКТ: push-триггера в блоке on нет=%s активных прогонов=%d" % (tree_ok, len(active)))
if not tree_ok:
    raise SystemExit(1)
raise SystemExit(0 if not active else 1)
