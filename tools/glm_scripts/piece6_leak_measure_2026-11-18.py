"""Единая мерка вечера для носителей куска 6: leakcheck --prose + скан запрещённых кальк.

Канон - E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py; своей копии поиска нет
(память 13.11). Термины: паттерн из kit418_term_scan_2026-11-13.py, применённый точечно к
файлам этого куска, а не ко всему дереву.

Коды выхода: 0 - чисто по обеим меркам, 1 - находки, 2 - мерка не состоялась (нет входа).
"""
from __future__ import annotations

import pathlib
import re
import subprocess
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
LEAK = pathlib.Path(r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
SESSION = GLM / "2026-11-18_session"
STAND = pathlib.Path(r"C:\Projects\Strata-3060Ti")
# Цели собираем списком каталога, а не ручным перечнем: ручная таблица и есть способ,
# которым новый артефакт уходит из вечера немереным.
def discover() -> list[pathlib.Path]:
    files = sorted((p for p in SESSION.iterdir() if p.is_file()), key=lambda p: p.name)
    files += sorted(GLM.glob("scripts/piece*_2026-11-18*.py"))
    files += [STAND / "docs" / "scripts" / "research" / "bench_dialog.py",
              STAND / "docs" / "scripts" / "research" / "series_report.py"]
    # Документы этого дня ищём glob'ом, а не именем: новый артефакт 18.11 обязан попасть
    # в мерку сам, иначе «чисто» будет относиться только к части файлов.
    files += sorted(STAND.glob("docs/plan/2026-11-18-*.md"))
    files += sorted(STAND.glob("engine/docs/research/2026-11-18-*.md"))
    return files
# Минимум, без которого «чисто» ничего не значит: эти носители обязаны быть в списке.
REQUIRED = ["bench-dialog-2026-11-18.py", "series-report-2026-11-18.py", "piece6-gate1.txt",
            "piece6-gate2-live.txt", "piece6-gate3.txt", "piece6-gate4.txt",
            "piece6-gates-offline.txt", "piece6-index.json", "piece6-fixation.txt",
            "piece6-stub-record-control.txt", "piece6-stub-journal.jsonl",
            "piece6-stub-journal-nodisk.jsonl", "piece6-smoke-journal.jsonl",
            "piece6-smoke-journal-nodisk.jsonl", "dialog-llama.pre-gate2.log",
            "piece5-verification-offline.txt", "stub-server.cmd",
            "2026-11-18-q4km-pp-drop.md", "2026-11-18-q4km-pp-drop.en.md",
            "2026-11-18-q4km-pp-drop.ru.md"]
# Корень собирается из двух частей: иначе паттерн ловит собственную строку исходника.
CALQUE_ROOT = "но" + "г"
RE_CALQUE = re.compile(r"\b" + CALQUE_ROOT + r"(?!т|оть)[а-яё]*\b")
RE_CJK = re.compile(r"[\u3000-\u303f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")


def selfcheck() -> int:
    """Саботаж-контроль: скан обязан сработать на посаженном дефекте, иначе «чисто» ничего не значит."""
    bad_calque = "рабочая " + CALQUE_ROOT + "а set"
    bad_cjk = "ok " + chr(0x4E2D) + " ok"
    n1 = len(RE_CALQUE.findall(bad_calque))
    n2 = len(RE_CJK.findall(bad_cjk))
    ok_clean = not RE_CALQUE.findall(CALQUE_ROOT + "оть") and not RE_CJK.findall("чисто по-русски")
    print(f"саботаж-контроль: калька поймана={n1 == 1}, CJK пойман={n2 == 1}, "
          f"чистый вход не сработал={ok_clean}")
    return 0 if (n1 == 1 and n2 == 1 and ok_clean) else 1


def main() -> int:
    if selfcheck():
        print("ПРОВАЛ: саботаж-контроль меры не прошёл - «чисто» по файлам ничего не значит")
        return 2
    targets = discover() + [pathlib.Path(x) for x in sys.argv[1:]]
    have = {p.name for p in targets}
    absent = [n for n in REQUIRED if n not in have]
    if absent:
        print(f"ПРОВАЛ: обязательных носителей нет в каталоге сессии: {absent} - "
              f"покрытие неполное, «чисто» не выносится")
        return 2
    if not LEAK.is_file():
        print(f"ПРОВАЛ: канон {LEAK} не найден - мерка не состоялась")
        return 2
    print(f"вход: {len(targets)} файлов, байтов: {sum(p.stat().st_size for p in targets)} "
          f"(обязательных носителей проверено: {len(REQUIRED)})")
    rc_total = 0
    proc = subprocess.run([sys.executable, "-X", "utf8", str(LEAK), "--prose",
                           *[str(p) for p in targets]], capture_output=True, text=True,
                          errors="replace")
    print(f"leakcheck rc={proc.returncode}")
    for line in (proc.stdout + proc.stderr).splitlines()[-40:]:
        print("  " + line)
    if proc.returncode != 0:
        rc_total = 1
    hits = 0
    for p in targets:
        text = p.read_text(encoding="utf-8", errors="replace")
        for i, line in enumerate(text.splitlines(), 1):
            for m in RE_CALQUE.finditer(line):
                hits += 1
                print(f"  КАЛЬКА {p.name}:{i}: {m.group(0)}")
            for m in RE_CJK.finditer(line):
                hits += 1
                print(f"  CJK {p.name}:{i}: позиция {m.start()} (символ не печатаю)")
    print(f"термины/CJK: находок={hits}")
    if hits:
        rc_total = 1
    print("ИТОГ: " + ("чисто" if rc_total == 0 else "есть находки"))
    return rc_total


if __name__ == "__main__":
    sys.exit(main())
