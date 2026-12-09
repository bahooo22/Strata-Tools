#!/usr/bin/env python3
"""Расхождение тега релиза от tip ветки - чем именно, а не «что-то differs».

Мера приёмки ассета (kit_release_asset_gate_2026-11-13.py) говорит «вне .github/workflows
различаются <файлы>», но не объясняет, велико ли расхождение и какие коммиты в него легли.
Здесь - три числа: коммиты между тегом и tip, файлы с +N/-M и разбивка по назначению путей.
Разбивка нужна потому, что пути packaging/kit/README*.md лежат ВНУТРИ архива: если они
отстают от тега, значит скачанный комплект несёт тексты не того дерева, на которое указывает
тег. Это не косметика, а содержимое поставки.

Использование:
    python -X utf8 kit434_tag_tip_delta_2026-11-13.py [тег]
    (по умолчанию kit-2026-11-13)

Коды: 0 - вне .github/workflows различий нет, тег и tip несут одно содержимое комплекта;
1 - различия вне workflows есть (печатать список и коммиты); 2 - проверка не состоялась
(нет тега локально или в origin, нет tip, git отказал).
"""
import subprocess
import sys

REPO_DIR = r"C:\Projects\Strata-3060Ti\engine"
# Пути, которые pack_kit раскладывает в архив: их расхождение с тегом меняет поставку.
IN_ARCHIVE_PREFIXES = ("packaging/kit/",)


def git(*args):
    p = subprocess.run(["git", "-C", REPO_DIR] + list(args),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: git %s отказал: %s"
              % (" ".join(args), p.stderr.strip()[:200]))
        raise SystemExit(2)
    return p.stdout


def git_soft(*args):
    """Отказ по rev-parse --verify - это «ссылки нет», штатный случай, а не сбой меры:
    прежняя редакция поднимала его в «проверка не состоялась» (замер 13.11, 15:39Z, rc=2
    на отсутствующем локальном теге), и различить «тега нет» с «git не работает» было нечем."""
    p = subprocess.run(["git", "-C", REPO_DIR] + list(args),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout.strip()


def resolve(ref):
    rc, out = git_soft("rev-parse", "--verify", ref + "^{commit}")
    return out if rc == 0 and out else None


def main(argv):
    tag = argv[0] if argv else "kit-2026-11-13"
    tag_sha = resolve("refs/tags/" + tag) or resolve("refs/remotes/origin/tags/" + tag)
    if not tag_sha:
        # локального отражения тега может не быть - берём с origin одной командой ls-remote
        listing = git("ls-remote", "origin", "refs/tags/" + tag)
        parts = [ln.split()[0] for ln in listing.splitlines() if ln.strip()]
        if not parts:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: тега %s нет ни локально, ни в origin" % tag)
            raise SystemExit(2)
        tag_sha = parts[0]
        print("  тег взят из origin ls-remote (локального отражения нет)")
    tip = resolve("refs/remotes/origin/main")
    if not tip:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: origin/main не разрешился - сверять расхождение нечем")
        raise SystemExit(2)
    print("тег %s  = %s" % (tag, tag_sha[:8]))
    print("origin/main = %s" % tip[:8])
    if tag_sha == tip:
        print("ИТОГ: тег стоит на tip - расхождения нет")
        raise SystemExit(0)

    behind = [ln for ln in git("log", "--oneline", "%s..%s" % (tag_sha, tip)).splitlines() if ln.strip()]
    ahead = [ln for ln in git("log", "--oneline", "%s..%s" % (tip, tag_sha)).splitlines() if ln.strip()]
    print("коммитов от тега до tip: %d, от tip к тегу: %d (нестыковка истории, если не 0)"
          % (len(behind), len(ahead)))
    for ln in behind:
        print("  + %s" % ln)

    rows = []
    for ln in git("diff", "--numstat", tag_sha, tip).splitlines():
        f = ln.split("\t")
        if len(f) == 3:
            rows.append((f[0], f[1], f[2]))
    outside = [r for r in rows if not r[2].startswith(".github/workflows/")]
    print("файлов различается: %d, из них вне .github/workflows: %d" % (len(rows), len(outside)))
    for add, dele, path in rows:
        mark = "workflows" if path.startswith(".github/workflows/") else "ВНИМАНИЕ"
        print("  [%s] %s +%s/-%s" % (mark, path, add, dele))
    in_archive = [r for r in outside
                  if r[2].startswith(IN_ARCHIVE_PREFIXES) or r[2] == "START.bat"]
    print("из вне-workflows путей лежат внутри архива: %d" % len(in_archive))
    for add, dele, path in in_archive:
        print("  в архиве: %s +%s/-%s" % (path, add, dele))
    if outside:
        print("ИТОГ: находка - тег отстаёт от tip на содержимое вне CI-файлов; "
              "собственный текст комплекта в выпущенном архиве не равен тексту на теге")
        raise SystemExit(1)
    print("ИТОГ: различия только в .github/workflows/ - содержимое архива тегу соответствует")
    raise SystemExit(0)


main(sys.argv[1:])
