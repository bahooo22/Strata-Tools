#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""Якоря `файл:строка` для ревизии аудита синка (план §3.1, п. «у каждого коммита - корзина и якорь»).

Зачем отдельная мера. План требует, чтобы вердикт каждой корзины опирался на якорь `файл:строка`,
живущий в ТЕКУЩЕМ дереве, а не в диффе прошлого прогона: после мержа строки уезжают, и якорь,
переписанный «на глаз» из diff коммита, через один мерж становится битым. check_anchors.py такие
якоря ловит, но ловит постфактум - здесь же якорь снимается сразу по фактическому дереву.

Как снимается один якорь:
  1) из diff коммита берётся добавленная строка, взятая по двум порядка: сначала каталог по
     приоритету (приоритет - что вообще цепляет наш стенд: src, include, serve, apps,
     strata_cli, strata_control, packaging, cmake, tests, tools, ggml, common, docs - в этом
     порядке), внутри каталога - самая длинная строка. По «первой строке файла» якорь получился
     бы тривиальным: у коммита, добавившего файл целиком, первая строка - заголовок файла, и
     контроль это ловил до правки.
  2) та же строка ищется grep-ом в дереве ветки (`git show BRANCH:path`). Найденный номер -
     якорь; если строки в дереве нет, ищется её нормализованный префикс (первые 40 символов).
  3) если у коммита добавленных строк нет вовсе (чистое удаление), якорем становится начало
     ханка в живом файле дерева; удаление в самом конце файла берёт его последней строкой и
     помечается «хвост файла». Такой якорь указывает место правки и честным образом подписан.
     Если и ханк негде закрепить (файл удалён, файл пуст), коммит помечен «ЯКОРЯ НЕТ» с названной
     причиной: выдумывать номер смысла нет, проверка это и заметит.

Саботаж-контроль (--selftest) обязателен: мера, разбирающая git-вывод, молча даёт пустой список
на битом парсере (проверено на мерке cuobjdump), поэтому контроль посадит в репозиторий-временщик
заметку и добьётся, чтобы (а) якорь по ней нашёлся, (б) запрос к несуществующему коммиту дал
отказ с названной причиной, а не пустой строку.

Запуск:
  python -X utf8 sync_audit_anchors_2026-11-11.py --selftest
  python -X utf8 sync_audit_anchors_2026-11-11.py --repo PATH --range P1..P2 [--branch BR] [--top N]
Коды: 0 якоря сняты, 1 нет ни одного живого якоря либо часть коммитов без якоря (список напечатан),
      2 проверка не состоялась (нет дерева/репо/диапазона, selftest не прошёл).
"""
from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys

PRIORITY = ["src", "include", "serve", "apps", "strata_cli", "strata_control", "packaging",
            "cmake", "tests", "tools", "ggml", "common", "docs", "scripts", ".github", "vendor"]


class NotMeasured(Exception):
    """Причина отказа меры.

    SystemExit со строкой печатает сообщение и выходит с кодом 1 - то есть «найдено расхождение»,
    хотя меры не было. Контроль на пустом диапазоне это и поймал, поэтому отказ бросает свой
    тип, а main превращает его в rc=2.
    """


def git(repo: pathlib.Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True)


def s(x: bytes) -> str:
    return x.decode("utf-8", "replace")


def rank(path: str) -> int:
    top = path.split("/", 1)[0]
    return PRIORITY.index(top) if top in PRIORITY else len(PRIORITY) + 1


def added_lines(repo: pathlib.Path, commit: str) -> list[tuple[str, int, str]]:
    """[(путь, номер в новом файле, текст)] добавленных строк коммита, по возрастанию приоритета."""
    res = git(repo, "show", "--format=", "--unified=0", commit)
    if res.returncode != 0:
        raise NotMeasured("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: git show %s вернул rc=%d: %s"
                          % (commit, res.returncode, s(res.stderr).strip()[:160]))
    out: list[tuple[str, int, str]] = []
    fname = ""
    lineno = 0
    for ln in s(res.stdout).splitlines():
        if ln.startswith("+++ b/"):
            fname = ln[6:].strip()
            continue
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", ln)
        if m:
            lineno = int(m.group(1))
            continue
        if not fname:
            continue
        if ln.startswith("+") and not ln.startswith("+++"):
            text = ln[1:].rstrip()
            if text.strip():
                out.append((fname, lineno, text.strip()))
                lineno += 1
        elif ln.startswith("-") and not ln.startswith("---"):
            pass
        elif ln.startswith(" "):
            lineno += 1
    out.sort(key=lambda r: (rank(r[0]), -len(r[2])))
    return out


def hunk_anchors(repo: pathlib.Path, commit: str) -> list[tuple[str, int]]:
    """[(путь, номер первой строки нового файла в ханке)] - запасная опора для чистых удалений.

    Коммит, который только удаляет строки (например, убирает неиспользуемый typedef), не даёт
    добавленной строки, и якорь по ней физически неотъемлем. Номер начала ханка берём из самого
    diff и проверяем по дереву, что файл жив и строка в его пределах: якорь остаётся живым, но
    помечается, что он указывает на место правки, а не на доказательство правки.
    """
    res = git(repo, "show", "--format=", "--unified=0", commit)
    out: list[tuple[str, int]] = []
    fname = ""
    for ln in s(res.stdout).splitlines():
        if ln.startswith("+++ b/"):
            fname = ln[6:].strip()
            continue
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", ln)
        if m and fname:
            out.append((fname, int(m.group(1))))
    return out


def head_line_no(repo: pathlib.Path, branch: str, path: str, text: str) -> tuple[int, int] | None:
    """(номер строки в дереве branch, сколько раз её текст встречается в файле); None - не найдено.

    Счёт нужен потому, что в тестовых файлах одна и та же строка регистрации встречается десятки
    раз: якорь по такой строке существует (check_anchors.py его подтвердит), но не доказывает
    конкретный коммит. Мера отдаёт приоритет однозначным якорям, а неоднозначные помечает.
    """
    res = git(repo, "show", "%s:%s" % (branch, path))
    if res.returncode != 0:
        return None
    lines = s(res.stdout).splitlines()
    if text in lines:
        return lines.index(text) + 1, lines.count(text)
    norm = re.sub(r"\s+", " ", text)[:40].strip()
    if not norm:
        return None
    hits = [i + 1 for i, ln in enumerate(lines) if norm in re.sub(r"\s+", " ", ln)]
    if not hits:
        return None
    return hits[0], len(hits)


def anchors(repo: pathlib.Path, rng: str, branch: str,
            top: int) -> tuple[list[str], int, int, int, int, int]:
    """(строки отчёта, коммитов, без якоря, якорей по дублированной строке, мержей, якорей по ханку)."""
    commits = [c for c in s(git(repo, "rev-list", "--reverse", rng).stdout).split() if c]
    if not commits:
        raise NotMeasured("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: диапазон %s в %s не дала ни одного коммита"
                          % (rng, repo))
    rows, no_anchor, ambiguous, n_merge, hunk = [], 0, 0, 0, 0
    for c in commits:
        subj = s(git(repo, "log", "-1", "--format=%s", c).stdout).strip()
        short = s(git(repo, "rev-parse", "--short", c).stdout).strip()
        if bool(s(git(repo, "log", "-1", "--format=%P", c).stdout).split()[1:2]):
            n_merge += 1
            rows.append("%s | %s | (мерж апстрима: дельта уже учтена в списке выше)" % (short, subj))
            continue
        cand = added_lines(repo, c)
        hit = ""
        weak = ""
        for path, _ln, text in cand[:top * 6]:
            found = head_line_no(repo, branch, path, text)
            if not found:
                continue
            n, cnt = found
            if cnt == 1:
                hit = "%s:%d" % (path, n)
                break
            if not weak:
                weak = "%s:%d (строка встречается %d раз)" % (path, n, cnt)
        if hit:
            rows.append("%s | %s | %s" % (short, subj, hit))
        elif weak:
            ambiguous += 1
            rows.append("%s | %s | %s" % (short, subj, weak))
        else:
            hk = hunk_anchors(repo, c)
            placed = ""
            why = ""
            for path, n in hk:
                res = git(repo, "show", "%s:%s" % (branch, path))
                if res.returncode != 0:
                    why = "файл %s в дереве %s не найден" % (path, branch)
                    continue
                total = len(s(res.stdout).splitlines())
                if total == 0:
                    why = "файл %s в дереве %s пуст" % (path, branch)
                    continue
                tail = ""
                if n > total:
                    # Удаление в самом конце файла: начало ханка за последней строкой.
                    n = total
                    tail = ", хвост файла"
                placed = "%s:%d%s" % (path, n, tail)
                break
            if placed:
                hunk += 1
                rows.append("%s | %s | %s (чистое удаление: якорь по началу ханка)"
                            % (short, subj, placed))
            else:
                no_anchor += 1
                cause = why or ("нет добавленных строк" if hk else "нет изменённых путей")
                rows.append("%s | %s | ЯКОРЯ НЕТ (%s)" % (short, subj, cause))
    return rows, len(commits), no_anchor, ambiguous, n_merge, hunk


def selftest() -> int:
    import tempfile
    d = pathlib.Path(tempfile.mkdtemp(prefix="sync-anchor-"))
    env = {"GIT_CONFIG_NOSYSTEM": "1"}

    def run(*a):
        r = subprocess.run(["git", *a], cwd=d, capture_output=True, env=env)
        if r.returncode:
            raise NotMeasured("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: git %s: %s" % (" ".join(a), s(r.stderr)[:200]))
    # Локальная идентичность для тестового репозитория: глобальный конфиг не нужен.
    run("-c", "user.name=t", "-c", "user.email=t@e", "init", "-q", str(d))
    f = d / "src" / "note.txt"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("alpha\nbeta\nmarker XYZQ1 here\n", encoding="utf-8")
    run("-c", "user.name=t", "-c", "user.email=t@e", "commit", "-q", "--allow-empty", "-m", "base")
    run("-c", "user.name=t", "-c", "user.email=t@e", "add", "src/note.txt")
    run("-c", "user.name=t", "-c", "user.email=t@e", "commit", "-q", "-m", "add marker XYZQ1")
    rows, n, miss, amb, n_merge, hunk = anchors(d, "HEAD~1..HEAD", "HEAD", 1)
    ok = n == 1 and miss == 0 and "src/note.txt:3" in (rows[0] if rows else "")
    print("саботаж-контроль: коммитов=%d якорь=%r строка=%s"
          % (n, rows[0].split("|")[-1].strip() if rows else "", "жив" if ok else "НЕ НАЙДЕН"))
    if not ok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: контроль не снял заведомо живой якорь - парсер мёртв")
        return 2
    # Второй контроль: заведомо битый вход обязан отказать с причиной, а не пустым списком.
    r = subprocess.run([sys.executable, "-X", "utf8", str(pathlib.Path(__file__).resolve()),
                        "--repo", str(d), "--range", "HEAD..HEAD", "--branch", "HEAD"],
                       capture_output=True)
    print("контроль отказа: rc=%d вывод=%s" % (r.returncode, s(r.stdout).strip()[:120] or s(r.stderr).strip()[:120]))
    if r.returncode != 2:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: пустой диапазон не отвергнут (rc=%d) - мера молчит на пустом "
              "входе" % r.returncode)
        return 2
    # Третий контроль: якорь обязан угасать вместе со строкой. Удаляем файл из дерева и тем же
    # коммитом просим меру против НОВОГО дерева - живой строки нет, и мера обязана вернуть rc=1
    # с «ЯКОРЯ НЕТ», а не прежний номер, подсмотренный из диффа.
    run("-c", "user.name=t", "-c", "user.email=t@e", "rm", "-q", "src/note.txt")
    run("-c", "user.name=t", "-c", "user.email=t@e", "commit", "-q", "-m", "drop file")
    r3 = subprocess.run([sys.executable, "-X", "utf8", str(pathlib.Path(__file__).resolve()),
                         "--repo", str(d), "--range", "HEAD~2..HEAD~1", "--branch", "HEAD"],
                        capture_output=True)
    out3 = s(r3.stdout).strip()
    print("контроль угасания: rc=%d %s" % (r3.returncode,
                                           out3.splitlines()[-1][:120] if out3 else s(r3.stderr)[:120]))
    if r3.returncode != 1 or "ЯКОРЯ НЕТ" not in out3:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: мёртвый якорь не отвергнут (rc=%d) - мера печатает номера "
              "из диффа, а не из дерева" % r3.returncode)
        return 2
    # Четвёртый контроль: якорь по дублированной строке обязан помечаться, а не выдаваться за
    # однозначный. В тестовом репозитории - файл с двумя идентичными строками.
    dup = d / "src" / "dup.txt"
    # Третий контроль удалил единственный файл в src/, и каталога на диске больше нет.
    dup.parent.mkdir(parents=True, exist_ok=True)
    dup.write_text("DUPLINE ZZQ9\nDUPLINE ZZQ9\n", encoding="utf-8")
    run("-c", "user.name=t", "-c", "user.email=t@e", "add", "src/dup.txt")
    run("-c", "user.name=t", "-c", "user.email=t@e", "commit", "-q", "-m", "add duplicate lines")
    r4 = subprocess.run([sys.executable, "-X", "utf8", str(pathlib.Path(__file__).resolve()),
                         "--repo", str(d), "--range", "HEAD~1..HEAD", "--branch", "HEAD"],
                        capture_output=True)
    out4 = s(r4.stdout).strip()
    print("контроль неоднозначности: rc=%d %s"
          % (r4.returncode, " | ".join(out4.splitlines()[-2:]))[:200])
    if r4.returncode != 0 or "встречается 2 раз" not in out4:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: дубль строки не помечен (rc=%d) - якорь по шаблонной строке "
              "читается как доказательство коммита" % r4.returncode)
        return 2
    # Пятый контроль: чистое удаление. Добавленных строк нет вовсе, и живой якорь всё равно
    # обязан найтись - по началу ханка в живом файле. Без этой опоры каждый коммит-удаление
    # (а их в апстриме десятки) оставался бы без якоря, и требование «у каждого коммита якорь»
    # не выполнялось бы в принципе.
    keep = d / "src" / "keep.txt"
    keep.write_text("k1\nk2\nk3\nk4\nk5\n", encoding="utf-8")
    run("-c", "user.name=t", "-c", "user.email=t@e", "add", "src/keep.txt")
    run("-c", "user.name=t", "-c", "user.email=t@e", "commit", "-q", "-m", "add keep.txt")
    keep.write_text("k1\nk2\nk4\nk5\n", encoding="utf-8")          # удаление середины
    run("-c", "user.name=t", "-c", "user.email=t@e", "commit", "-q", "-am", "drop middle line")
    keep.write_text("k1\nk2\nk4\n", encoding="utf-8")              # удаление хвоста
    run("-c", "user.name=t", "-c", "user.email=t@e", "commit", "-q", "-am", "drop tail lines")
    r5 = subprocess.run([sys.executable, "-X", "utf8", str(pathlib.Path(__file__).resolve()),
                         "--repo", str(d), "--range", "HEAD~2..HEAD", "--branch", "HEAD"],
                        capture_output=True)
    out5 = s(r5.stdout).strip()
    print("контроль чистого удаления: rc=%d %s"
          % (r5.returncode, " | ".join(out5.splitlines()[-2:]))[:200])
    if r5.returncode != 0 or out5.count("чистое удаление") != 2 or "ЯКОРЯ НЕТ" in out5:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: коммит без добавленных строк остался без якоря - §3.1 "
              "требует якорь у каждого коммита")
        return 2
    print("SELFTEST OK")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--repo")
    ap.add_argument("--range")
    ap.add_argument("--branch", default="HEAD")
    ap.add_argument("--top", type=int, default=3)
    a = ap.parse_args()
    if a.selftest:
        try:
            return selftest()
        except NotMeasured as e:
            print(str(e))
            return 2
    if not a.repo or not a.range:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нужны --repo и --range")
        return 2
    repo = pathlib.Path(a.repo)
    if not git(repo, "rev-parse", "--git-dir").stdout:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s не git-дерево" % repo)
        return 2
    try:
        rows, n, miss, amb, n_merge, hunk = anchors(repo, a.range, a.branch, a.top)
    except NotMeasured as e:
        print(str(e))
        return 2
    print("дерево=%s ветка=%s диапазон=%s коммитов=%d (мержей %d) якорей однозначных %d "
          "неоднозначных %d по ханку %d без якоря %d"
          % (repo, a.branch, a.range, n, n_merge, n - n_merge - miss - amb - hunk, amb, hunk, miss))
    for r in rows:
        print("  " + r)
    if n == 0:
        return 2
    return 1 if miss else 0


if __name__ == "__main__":
    sys.exit(main())
