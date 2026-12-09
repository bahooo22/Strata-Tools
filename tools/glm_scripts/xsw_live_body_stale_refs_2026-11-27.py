# -*- coding: utf-8 -*-
"""Мера устаревания живых тел PR: на какие sha и утверждения они ссылаются после перебазы.

Имя с суффиксом stale_refs: в 04:28 тот же путь писали два диалога, и часть чужого кода была потеряна.

Нужно потому, что PATCH тел - запись, а разрешение выдано только на пуш. Прежде чем просить слово,
надо измерить, чем именно живое тело хуже локального: тело #16 описывает коммит `cd41554` (его нет ни в
одном новом tip, он выброшен перебазой), упоминает `SYSLOG`/`logWriter` (удалены правкой мейнтейнера) и
ведёт числа по старой голове.

Запуск (из glm/scripts): python xsw_live_body_stale_refs_2026-11-27.py [--selftest]
Только чтение API; токен из `git credential fill`, никогда не печатается.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.request

# stdout на Windows - cp1251: снимок, перехваченный без UTF-8, перестаёт быть валидным носителем скана.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

GLM = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm"
SES = os.path.join(GLM, "2026-11-26_session")
UPSTREAM = "ds-voix/xswitcher"
REPO_DIR = r"E:/eXample/Documents/Source/Github/Fork/xswitcher"
# Несуществующие или выброшенные sha и снятые утверждения. Имена берутся из канона, не из памяти:
# старые головы читаются из строк «(было <sha> до перебазы)» в hashes.txt.
DROPPED = ["cd41554"]
CLAIMS = ["SYSLOG", "logWriter", "initSyslog", "logwriter_test"]


def token():
    p = subprocess.run(["git", "credential", "fill"], cwd=REPO_DIR, input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    if p.returncode != 0:
        raise SystemExit("ОТКАЗ: credential fill вернул rc=%d" % p.returncode)
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("ОТКАЗ: credential fill не выдал поле password")


def api(path, tok):
    req = urllib.request.Request("https://api.github.com" + path,
                                 headers={"Authorization": "Bearer " + tok,
                                          "Accept": "application/vnd.github+json",
                                          "User-Agent": "BaHooo-fork-pr"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)


def old_heads():
    text = open(os.path.join(SES, "hashes.txt"), encoding="utf-8").read()
    return re.findall(r"\(было ([0-9a-f]{7}) до перебазы", text)


def judge(body, stale_shas):
    """Находки одного тела: битые ссылки на sha и снятые утверждения."""
    hits = []
    for sha in DROPPED + stale_shas:
        if sha in body:
            hits.append("ссылка на отсутствующий sha " + sha)
    for claim in CLAIMS:
        if claim in body:
            hits.append("утверждение про снятый " + claim)
    return hits


def main():
    stale = old_heads()
    if len(stale) != 5:
        raise SystemExit("ОТКАЗ: из канона прочитано %d старых голов, а нужно 5" % len(stale))
    if "--selftest" in sys.argv:
        good = "Layer fixes the daemon. Base ds-voix:xswitcher main. See compare/a...b.\n" + "x\n" * 20
        bad = good + "rebase dropped cd41554, the SYSLOG wrapper and logWriter stay; head 0b09572\n"
        g, b = judge(good, stale), judge(bad, stale)
        print("самотест: чистое тело -> находков %d, битое -> %d" % (len(g), len(b)))
        if len(g) or len(b) < 3:
            print("ОТКАЗ: сверка не различает тела")
            return 1
        print("итог: сверка живая")
        return 0
    tok = token()
    total = 0
    differ = 0
    for n in (16, 17, 18, 19, 20):
        pr = api("/repos/%s/pulls/%d" % (UPSTREAM, n), tok)
        body = pr.get("body") or ""
        hits = judge(body, stale)
        local = os.path.join(SES, "pr-bodies", "pr%d.md" % (n - 15))
        same = os.path.isfile(local) and open(local, encoding="utf-8").read() == body
        print("  #%d: символов %d, строк %d, находков %d, равно локальному телу: %s"
              % (n, len(body), len(body.rstrip("\n").split("\n")), len(hits), "да" if same else "нет"))
        for h in hits:
            print("      НАХОДКА:", h)
        total += len(hits)
        differ += 0 if same else 1
    print("итог: битых ссылок в живых телах %d, тел, отличных от локальных: %d из 5" % (total, differ))
    # rc=0 означает «найдено ноль»: раньше строка была инвертирована (0 при наличии находок), и зелёный
    # запуск читался как провал, а красный - как чистота.
    return 1 if total or differ else 0


if __name__ == "__main__":
    sys.exit(main())
