#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Склейка латиницы и кириллицы через дефис во всех поверхностях незапушенных коммитов.

Зачем: канон leakcheck ловит соседние буквы («послереbase»), но сочетания через дефис
(«research-док») он пропускает, а именно в них прячется обрезанное русское слово. Поверхности
три: заголовок, тело и diff - все три уходят в публичную историю после пуша.

Мера печатает уникальные слова целиком, а не вердикт «плохо»: «CUDA-рантайм» - нормальное
сочетание, «research-док» - обрезок. Решение по каждому слову остаётся за человеком.

Коды: 0 - склеек нет вообще, 1 - склейки найдены (список напечатан), 2 - проверка не состоялась.
"""
import os
import re
import subprocess
import sys
from collections import Counter

REPO = r"C:\Projects\Strata-3060Ti\engine"
COMMITS = ["4bb19cc5", "370c93fa"]
CYR = "А-Яа-яЁё"
RX = re.compile(r"[A-Za-z0-9]+[-_][" + CYR + "]+|[" + CYR + r"]+[-_][A-Za-z0-9]+")
# Склейка «имя + русское слово» нормальна: «CUDA-рантайм», «JSON-меры», «EN-зеркало». Дефект -
# обрезанное русское слово («research-док») или транслит («чанк»). Регэксп этого различия не
# знает, поэтому имена, пишущиеся латиницей, идут в белый список и печатаются отдельным
# списком: их видно, но они не красят меру. Новое имя добавляется сюда явно, а не молча.
ALLOW = {"EN", "RU", "CUDA", "JSON", "CI", "ci", "GPU", "CPU", "MTP", "FA", "SHA", "H2D",
         "FP16", "LoadLibrary", "redist", "pwsh", "README", "CMake", "llama", "strata",
         "git", "ZIP", "zip", "GGUF", "SHA256", "MSVC", "PE", "Python", "python", "PowerShell",
         "VRAM", "DRAM", "KV", "MoE", "GDN", "Q3", "Q4", "Q5", "Q8", "IQ4", "UTF", "ANSI",
         "ASCII", "HTTP", "API", "UI", "CLI", "exe", "dll", "bat", "ps1", "yml", "json"}


def classify(text):
    """(находки, отброшенные по белому списку) - оба счётчика печатаются всегда."""
    found, skipped = Counter(), Counter()
    for m in RX.findall(text):
        head = re.split(r"[-_]", m)[0]
        (skipped if head in ALLOW else found)[m] += 1
    return found, skipped


def run(args):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main():
    total = Counter()
    for sha in COMMITS:
        surfaces = {}
        for fmt, label in (("%s", "заголовок"), ("%B", "тело")):
            rc, out = run(["git", "-C", REPO, "log", "-1", "--format=" + fmt, sha])
            if rc != 0:
                print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: git log --format=%s по %s rc=%s" % (fmt, sha, rc))
                return 2
            surfaces[label] = out
        rc, diff = run(["git", "-C", REPO, "show", "--format=", "-p", sha])
        if rc != 0:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: git show -p по %s rc=%s" % (sha, rc))
            return 2
        surfaces["diff"] = diff
        hits = Counter()
        skipped = Counter()
        for label, text in surfaces.items():
            found, sk = classify(text)
            for m, n in found.items():
                hits[(m, label)] += n
                total[m] += n
            for m, n in sk.items():
                skipped[(m, label)] += n
        print("%s: заголовок %d, тело %d, diff %d символов -> находок %d, по белому списку %d"
              % (sha, len(surfaces["заголовок"].strip()), len(surfaces["тело"]),
                 len(surfaces["diff"]), len(hits), len(skipped)))
        for (word, label), n in sorted(hits.items(), key=lambda kv: (-kv[1], kv[0][0])):
            print("   НАХОДКА %-28s %-9s %d" % (word, label, n))
        for (word, label), n in sorted(skipped.items(), key=lambda kv: (-kv[1], kv[0][0])):
            print("   имя     %-28s %-9s %d" % (word, label, n))
    print("ИТОГ: уникальных находок %d, всех вхождений %d" % (len(total), sum(total.values())))
    if total:
        print("--- частота по всем поверхностям ---")
        for word, n in total.most_common():
            print("   %-34s %d" % (word, n))
    return 1 if total else 0


sys.exit(main())
