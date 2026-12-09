#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Пути, которые принёс апстрим, и где они пересекаются с нашими.

Различает два вопроса, которые раньше сводили в одно число:
  «что принёс апстрим» = merge-base(P1,P2)..P2  - дельта второй родительской ветки;
  «чем мы отличаемся от кончика апстрима» = P1..P2 - tip-to-tip, включает НАШИ коммиты.
Сообщение мержа `3c71e5ec` называет 162 - это tip-to-tip по ветке kit-all <- main,
а честная апстрим-дельта меньше; оба числа печатаются рядом, чтобы не спорить.

Для каждого мержа печатает: базу, число путей апстрима и их байты (+/-), число наших
путей, пересечение поимённо и по коммитам апстрима.

Запуск: python -X utf8 sync_audit_paths_2026-11-11.py
Коды: 0 данные сняты, 2 ref не читается.
"""
from __future__ import annotations

import subprocess
import sys

ENGINE = "C:/Projects/Strata-3060Ti/engine"
ENGINE_KIT = "C:/Projects/Strata-3060Ti/engine-kit-kitall"
LLAMA = "C:/Projects/Strata-3060Ti/llama-kit"

MERGES = [
    ("Страта: main <- upstream/main", ENGINE, "3c71e5ec"),
    # Носитель комплекта переехал на kit-all-sync: мерж aed9175a7 остался в истории как предок,
    # но число «что принёс апстрим» для приёмки надо снимать с c8b1899f9 - того дерева, байты
    # которого лежат в архиве.
    ("llama.cpp: kit-all-sync <- origin/master", LLAMA, "c8b1899f9"),
    ("Страта: kit-all <- main", ENGINE_KIT, "fa5544e2"),
]


def git(repo, *args):
    proc = subprocess.run(["git", "-C", repo, *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError("git %s: rc=%d %s" % (" ".join(args), proc.returncode,
                                                 (proc.stderr or "").strip()[:200]))
    return proc.stdout


def paths(repo, rng):
    out = git(repo, "diff", "--name-only", rng)
    return [x for x in out.splitlines() if x.strip()]


def numstat(repo, rng):
    add = dele = 0
    for line in git(repo, "diff", "--numstat", rng).splitlines():
        f = line.split("\t")
        if len(f) >= 2:
            try:
                add += int(f[0])
            except ValueError:
                pass
            try:
                dele += int(f[1])
            except ValueError:
                pass
    return add, dele


def main():
    for title, repo, merge in MERGES:
        try:
            par = git(repo, "rev-list", "--parents", "-n", "1", merge).split()[1:]
        except RuntimeError as exc:
            print("ПРОБЛЕМА: %s: %s" % (title, exc))
            return 2
        if len(par) != 2:
            print("ПРОБЛЕМА: %s: мерж %s имеет %d родителей, ждали 2" % (title, merge, len(par)))
            return 2
        p1, p2 = par
        base = git(repo, "merge-base", p1, p2).strip()
        ups = paths(repo, "%s..%s" % (base, p2))
        ours = paths(repo, "%s..%s" % (base, p1))
        tip = paths(repo, "%s..%s" % (p1, p2))
        inter = sorted(set(ups) & set(ours))
        au, du = numstat(repo, "%s..%s" % (base, p2))
        print("=== %s" % title)
        print("    мерж %s | P1 (наше) %s | P2 (влитое) %s | база %s"
              % (merge[:9], p1[:9], p2[:9], base[:9]))
        print("    что принёс апстрим (merge-base..P2): путей %d, +%d/-%d" % (len(ups), au, du))
        print("    tip-to-tip (P1..P2): путей %d  <- этим числом нельзя отвечать на «что принёс апстрим»"
              % len(tip))
        print("    наших файлов с базы: %d | пересечение: %d" % (len(ours), len(inter)))
        for f in inter:
            who = git(repo, "log", "--oneline", "%s..%s" % (base, p2), "--", f).splitlines()
            print("      %s  (апстрим-коммитов: %d)" % (f, len(who)))
            for w in who:
                print("         %s" % w)
        print()
    # Живые вершины, а не закреплённые хеши: вывод «точка истины Страты полна» держится ровно
    # столько, сколько держится дерево, поэтому его надо переснимать, а не перечитывать из тела
    # меры. Закреплённая пара ниже остаётся как доказательство того, что было на момент мержа fa5544e2.
    print("=== равенство деревьев kit-all и main на живых вершинах")
    for ref, repo in (("kit-all", ENGINE_KIT), ("main", ENGINE)):
        print("    %-8s = %s дерево %s"
              % (ref, git(repo, "rev-parse", "--short", ref),
                 git(repo, "rev-parse", "%s^{tree}" % ref)[:9]))
    live_eq = (git(ENGINE_KIT, "rev-parse", "kit-all^{tree}")
               == git(ENGINE, "rev-parse", "main^{tree}"))
    print("    побайтное равенство живых деревьев: %s" % ("ДА" if live_eq else "НЕТ"))
    trees_eq = git(ENGINE_KIT, "rev-parse", "fa5544e2^{tree}") == \
        git(ENGINE, "rev-parse", "3c71e5ec^{tree}")
    print("=== равенство деревьев kit-all и main: %s" % ("ДА" if trees_eq else "НЕТ"))
    print("    дерево kit-all %s, дерево main %s"
          % (git(ENGINE_KIT, "rev-parse", "fa5544e2^{tree}")[:9],
             git(ENGINE, "rev-parse", "3c71e5ec^{tree}")[:9]))
    print("    состав 3c71e5ec..kit-all:")
    for line in git(ENGINE_KIT, "log", "--oneline", "3c71e5ec..kit-all").splitlines():
        print("      %s" % line)
    print("    непокрытых патчей (git cherry, '+' = не покрыт):")
    # Обратная пара (main против kit-all) обязана печататься рядом с прямой: `git cherry`
    # считает покрытие patch-id'ем в одну сторону и слеп к мержам, поэтому «0 непокрытых»
    # в прямой не означает симметрии. Документ объясняет расхождение поимённо - пусть мера
    # называет те же хеши, а не только их количество.
    for repo, upto, since in ((ENGINE, "kit-all", "main"),
                              (ENGINE, "kit-all", "upstream/main"),
                              (ENGINE, "main", "kit-all"),
                              (LLAMA, "kit-all-sync", "kit-all"),
                              (LLAMA, "kit-all-sync", "origin/master")):
        plus = [l for l in git(repo, "cherry", "-v", upto, since).splitlines()
                if l.startswith("+")]
        print("      cherry %s %s (счёт по patch-id от %s) -> не покрыто %d"
              % (upto, since, upto, len(plus)))
        for l in plus[:8]:
            print("         %s" % l)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
