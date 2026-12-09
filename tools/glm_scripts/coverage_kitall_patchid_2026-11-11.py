#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""Гейт «точка истины полна» (§4.5) для kit-all: покрытие go-наборов по patch-id.

Зачем отдельная мера. `git merge-base --is-ancestor` отвечает «предок» только пока хеши не
переписаны. Наборы вливались мерж- и ребейз-коммитами, поэтому предок по хешу - плохой ориентир:
q36-oom-diagnostics им НЕ является, хотя содержимое его коммитов в дереве kit-all лежит. Мера
снимает два независимых признака и не подменяет один другим:
  1) patch-id (`git cherry`): - патч уже есть в kit-all один в один, + патча там нет;
  2) покрытие добавленных строк: для каждого + коммита берём строки, добавленные его diff-ом,
     и считаем, сколько из них встречается в тех же файлах дерева kit-all. Строки с small coverage
     - это то, что в точку истины не доехало.

Негативный контроль обязателен: без него мера способна дать «всё покрыто» на пустом входе.
gdn-step0 (вердикт no-go, его dump-патч в kit-all заведомо отсутствует) проверяет, что мера
умеет видеть непокрытие.

Запуск: python -X utf8 coverage_kitall_patchid_2026-11-11.py [--repo PATH] [--target kit-all]
Коды: 0 - все go-наборы покрыты; 1 - есть непокрытый набор/коммит ИЛИ не прошёл негативный
контроль; 2 - проверка не состоялась (нет репозитория, ветки или вход пуст).
"""
from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys

GO_SETS = ["fa-mma", "q4k-down-experts", "q36-oom-diagnostics", "pr-serve-oom-mib",
           # Ветка all-build-2026-11-09 удалена при уборке 16.11; её носитель — коммит Q2_K-MMQ
           # d797be8b9 — предок kit-all (merge-base --is-ancestor rc=0), поэтому набор
           # проверяется по хешу, а не по имени ветки.
           "d797be8b95cd3486924996e5582185a2404c5872"]
NEGATIVE = "gdn-step0"
# Минимум, ниже которого считаем, что содержимое коммита в дерево не легло.
LINE_FLOOR = 0.80
# Короткие строки ("{", "}", "return;") не доказывают перенос: их слишком много совпадений.
MIN_LINE = 32


def git(repo: pathlib.Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True).stdout


def s(x: bytes) -> str:
    return x.decode("utf-8", "replace")


def added_lines(repo: pathlib.Path, commit: str) -> list[tuple[str, str]]:
    """Пары (файл, добавленная строка) из diff коммита без контекста."""
    raw = s(git(repo, "show", "--format=", "--unified=0", commit))
    out: list[tuple[str, str]] = []
    fname = ""
    for ln in raw.splitlines():
        if ln.startswith("+++ b/"):
            fname = ln[6:].strip()
            continue
        if not ln.startswith("+") or ln.startswith("+++"):
            continue
        text = ln[1:].strip()
        if len(text) >= MIN_LINE and fname:
            out.append((fname, text))
    return out


def blob_texts(repo: pathlib.Path, tree: str, files: set[str]) -> dict[str, str]:
    """Содержимое файлов дерева kit-all; отсутствующий файл - пустая строка (совпадений не даст)."""
    texts: dict[str, str] = {}
    for f in files:
        raw = git(repo, "show", "%s:%s" % (tree, f))
        texts[f] = s(raw)
    return texts


def line_coverage(repo: pathlib.Path, tree: str, commit: str) -> tuple[int, int, float]:
    """(совпало, всего, доля) добавленных строк коммита в дереве tree."""
    pairs = added_lines(repo, commit)
    if not pairs:
        return 0, 0, 1.0
    texts = blob_texts(repo, tree, {f for f, _ in pairs})
    hit = sum(1 for f, t in pairs if t in texts[f])
    return hit, len(pairs), hit / len(pairs)


def cherry(repo: pathlib.Path, target: str, branch: str) -> list[tuple[str, str, str]]:
    """[(+/-, хеш, subject)] по patch-id: - уже в target, + отсутствует."""
    raw = s(git(repo, "cherry", "-v", target, branch)).strip()
    rows = []
    for ln in raw.splitlines():
        mark, _, rest = ln.partition(" ")
        sha, _, subj = rest.partition(" ")
        rows.append((mark.strip(), sha, subj))
    return rows


def measure_set(repo: pathlib.Path, target: str, branch: str, label: str) -> dict:
    rows = cherry(repo, target, branch)
    plus = [r for r in rows if r[0] == "+"]
    rec = {"branch": branch, "label": label, "commits": len(rows), "uncovered_patchid": len(plus),
           "bad": []}
    for mark, sha, subj in plus:
        hit, total, cov = line_coverage(repo, target, sha)
        if total and cov < LINE_FLOOR:
            rec["bad"].append((sha, subj, hit, total, cov))
    return rec


def report(rec: dict) -> None:
    print("--- %s: коммитов %d, не покрыто по patch-id %d, из них с непокрытым содержимым %d"
          % (rec["branch"], rec["commits"], rec["uncovered_patchid"], len(rec["bad"])))
    for sha, subj, hit, total, cov in rec["bad"]:
        print("    %s  покрытие строк %d/%d (%.0f %%): %s" % (sha[:8], hit, total, cov * 100, subj))
    if not rec["bad"]:
        print("    покрытие содержимым полное")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="C:/Projects/Strata-3060Ti/engine")
    ap.add_argument("--target", default="kit-all")
    args = ap.parse_args()

    repo = pathlib.Path(args.repo)
    if not (repo / ".git").exists() and not git(repo, "rev-parse", "--git-dir"):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s не git-репозиторий" % repo)
        return 2
    if not git(repo, "rev-parse", "--verify", args.target):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет ветки %s" % args.target)
        return 2

    print("мера: %s против %s, порог покрытия строк %.2f, учитываем строки от %d символов"
          % (", ".join(GO_SETS), args.target, LINE_FLOOR, MIN_LINE))

    recs = []
    for br in GO_SETS:
        if not git(repo, "rev-parse", "--verify", br):
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет ветки %s" % br)
            return 2
        rec = measure_set(repo, args.target, br, "go")
        recs.append(rec)
        report(rec)

    total_commits = sum(r["commits"] for r in recs)
    if total_commits == 0:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ни одного коммита на входе - мера ничего не доказала")
        return 2

    neg = measure_set(repo, args.target, NEGATIVE, "negative")
    print("--- негативный контроль %s: не покрыто по patch-id %d, с непокрытым содержимым %d"
          % (NEGATIVE, neg["uncovered_patchid"], len(neg["bad"])))
    for sha, subj, hit, total, cov in neg["bad"]:
        print("    %s  покрытие строк %d/%d (%.0f %%): %s" % (sha[:8], hit, total, cov * 100, subj))
    control_ok = len(neg["bad"]) > 0
    if not control_ok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: негативный контроль зелёный - мера не различает "
              "покрытие и его отсутствие, вердикт по go-наборам принимать нельзя")

    bad = [r for r in recs if r["bad"]]
    print()
    if bad:
        print("ГЕЙТ НЕ ПРОЙДЕН: непокрытые go-наборы - %s"
              % ", ".join("%s (%d комм.)" % (r["branch"], len(r["bad"])) for r in bad))
        return 1
    if not control_ok:
        return 2
    print("ГЕЙТ ПРОЙДЕН: go-наборов %d, коммитов %d, непокрытых 0; негативный контроль видит "
          "непокрытие" % (len(recs), total_commits))
    return 0


if __name__ == "__main__":
    sys.exit(main())
