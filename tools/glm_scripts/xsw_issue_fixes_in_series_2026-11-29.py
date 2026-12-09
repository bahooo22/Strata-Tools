# -*- coding: utf-8 -*-
"""Проверяет, что починки найденных issue реально лежат в пяти живых tips серии, а не только в старой ветке.

Нужно потому, что ветка аудита `fix/code-audit-and-issues` и линейка PR разошлись по хешам: серия
пересобрана (rebase + filter-branch) после приёма правки мейнтейнера `34b0f04`, и `merge-base
--is-ancestor` на tip `dedabf8` даёт «НЕТ» даже для коммитов, чьё содержимое в серии есть. Поэтому
эквивалентность мерится patch-id (`git cherry`), а фактическое наличие каждой починки - грепом по
дереву каждого tip, а не по имени коммита.

Запуск: python xsw_issue_fixes_in_series_2026-11-29.py [--selftest]
Только чтение git-объектов; ни одного write/ref.
"""
from __future__ import annotations

import subprocess
import sys

REPO = r"E:/eXample/Documents/Source/Github/Fork/xswitcher"

# Совет серии -> tip, как его видит GitHub (снимок D229 сверяется отдельно, здесь локальные refs).
TIPS = [("pr/1-daemon-rig", "dedabf8"),
        ("pr/2-packages-gui", "56d4122"),
        ("pr/3-i18n-themes", "ce97cfb"),
        ("pr/4-rig-ci-release", "5a6bc8a"),
        ("pr/5-donations", "03c041b")]

# Issue апстрима -> маркер починки (паттерн, путь). Меряется содержанием, а не сообщением коммита.
MARKERS = [
    ("#1 systemd-юнит не стартует", "Restart=always", "packaging"),
    ("#5 перевод выделенного текста", "CLIPBOARD", "src"),
    ("#5 источник выделения для Exec", "SendBuffer", "embeddedConfig"),
    ("#7 воспроизводимая сборка/пакеты", "goreleaser", "."),
    ("#11 KVM/виртуальные клавиатуры", "/dev/input/event", "src"),
    ("#12 BLE как мышь (страж)", "blelike", "stand"),
    ("#14 перенабор в чужой раскладке", "wordLayout", "src"),
    ("#6 регрессия EV_ABS", "EV_ABS", "stand"),
]


def git(*args):
    p = subprocess.run(["git", "-C", REPO] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def selftest() -> int:
    """Контрпроверка: несуществующий маркер обязан дать ноль находок, существующий - больше нуля."""
    rc, out = git("grep", "-l", "wordLayout", "pr/1-daemon-rig", "--", "src")
    hits = len([l for l in out.splitlines() if l.strip()])
    rc2, out2 = git("grep", "-l", "zz_no_such_marker_zz", "pr/1-daemon-rig", "--", "src")
    hits2 = len([l for l in out2.splitlines() if l.strip()])
    print("контрпроверка: wordLayout -> %d находок, выдуманный маркер -> %d" % (hits, hits2))
    print("итог: %s" % ("мерка различает" if hits > 0 and hits2 == 0 else "МЕРКА СЛОМАНА"))
    return 0 if hits > 0 and hits2 == 0 else 1


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--selftest" in sys.argv:
        return selftest()

    print("=== patch-id: что из ветки аудита реально отсутствует в pr/1 (minus = эквивалент есть) ===")
    for old in ("fix/code-audit-and-issues", "fix/p0-startup-and-vet"):
        rc, out = git("cherry", "-v", "pr/1-daemon-rig", old)
        lines = [l for l in out.splitlines() if l.strip()]
        minus = sum(1 for l in lines if l.startswith("- "))
        plus = sum(1 for l in lines if l.startswith("+ "))
        print("  %s: эквивалентов %d, без эквивалента %d (rc=%d)" % (old, minus, plus, rc))
        for l in lines:
            if l.startswith("+ "):
                print("     НЕТ ЭКВИВАЛЕНТА %s" % l[2:110])

    print("\n=== наличие починки в дереве каждого tip ===")
    missing = 0
    for label, pat, path in MARKERS:
        row = []
        for name, sha in TIPS:
            rc, out = git("grep", "-l", pat, sha, "--", path)
            n = len([l for l in out.splitlines() if l.strip()])
            if rc not in (0, 1):
                row.append("%s:ОТКАЗ" % name.split("-")[0])
                continue
            row.append("%s %d" % (name.split("-")[0], n))
            if n == 0:
                missing += 1
        print("  %-34s %-22s | %s" % (label, "'%s' в %s" % (pat, path), ", ".join(row)))
    print("\nитог: клетка «ноль файлов» встречается %d раз(а) из %d" % (missing, len(MARKERS) * len(TIPS)))
    print("вердикт: %s" % ("все починки видны в деревьях tips" if missing == 0
                           else "ЕСТЬ пробел - читать таблицу построчно"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
