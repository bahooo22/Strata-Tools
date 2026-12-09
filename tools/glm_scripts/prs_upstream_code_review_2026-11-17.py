"""Сверка кодом по трём спорным маркерам: апстрим Strata мог закрыть наши PR СВОИМ кодом.

    python -X utf8 prs_upstream_code_review_2026-11-17.py

Причина: `git grep -c` по имени даёт два ложных вердикта сразу. Ограничение путём прячет
переезд файла (ложный ноль), а поиск по всему дереву ловит чужие одноимённые идентификаторы
(ложное «взяли»). Поэтому здесь печатается САМА СТРОКА из апстрима и из нашего дерева, а
вердикт формулируется по содержимому.

Меряет три пары:
  Strata#5044  `n_refused`        - учёт отказов батча в апстриме или это другой счётчик?
  Strata#5467  `mma.m16n8k16`     - наш FA-промпт в префилле или чужой kernel с той же инструкцией?
  Strata#5595  `STRATA_D_FMTS`    - какой набор форматов у апстрима: есть fmt 12 (Q4_K) или нет?

Только чтение git: ни дерева, ни индекса, ни движка.
"""
from __future__ import annotations

import pathlib
import re
import subprocess
import sys

ENGINE = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine")
OURS = "refs/heads/main"
UP = "upstream/main"
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def git(*args: str) -> tuple[int, str]:
    proc = subprocess.run(["git", "-C", str(ENGINE), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=300)
    out = (proc.stdout or "").strip()
    return proc.returncode, (out if proc.returncode == 0 else out or (proc.stderr or "").strip())


def grep_lines(ref: str, marker: str, paths: list[str]) -> tuple[list[tuple[str, str]], bool]:
    """`git grep -n` по ref. Формат строки вывода: `<rev>:<путь>:<номер>:<текст>` -
    префикс с rev и имя ветки со слэшами ломают наивный split, поэтому режут
    первые два поля от начала, а текст берётся целиком из остатка.
    Идентификатор ищется по границам слова: `n_refused` без `-w` ловит чужое `acquisition_refused`.
    Второе поле - состоялась ли мера (rc 0 = есть находки, 1 = находок нет, прочее = отказ)."""
    word = ["-w"] if IDENT.fullmatch(marker) else []
    rc, out = git("grep", "-n", "-F", *word, "-e", marker, ref, "--", *paths)
    if rc not in (0, 1):
        return [], False
    rows = []
    for ln in out.splitlines():
        parts = ln.split(":", 3)
        if len(parts) == 4:
            rows.append((parts[1], f"{parts[2]}: {parts[3].strip()}"))
    return rows, True


def fmts(text: str) -> list[int]:
    """Форматы из `X(6) X(12)` / `{6, 12}` - только из вызова макроса, не любые цифры в строке."""
    nums = [int(x) for x in re.findall(r"X\s*\(\s*(\d{1,2})\s*\)", text)]
    if not nums:
        nums = [int(x) for x in re.findall(r"\b(\d{1,2})\b", text) if int(x) <= 20]
    return sorted(set(nums))


def one(label: str, marker: str, paths: list[str], limit: int = 8) -> int:
    print(f"\n=== {label} (маркер {marker!r})")
    bad = 0
    for ref, side in ((UP, "апстрим"), (OURS, "наш main")):
        rows, ok = grep_lines(ref, marker, paths)
        if not ok:
            print(f"  {side}: МЕРКА НЕ СОСТОЯЛАСЬ (grep отказал, а не «находок нет»)")
            bad += 1
            continue
        print(f"  {side}: строк {len(rows)}, файлов {len({p for p, _ in rows})}")
        for path, rest in rows[:limit]:
            print(f"    {path[:52]:52} {rest[:150]}")
    return bad


def pr5467_context() -> int:
    print("\n--- Strata#5467: контекст инструкции в src/prefill/kernels.cu")
    bad = 0
    for ref, side in ((UP, "апстрим"), (OURS, "наш main")):
        rc, out = git("show", f"{ref}:src/prefill/kernels.cu")
        body = out.splitlines() if rc == 0 else []
        if rc != 0:
            print(f"  {side}: файл не читается (rc={rc}) - {out[:120]}")
            bad += 1
            continue
        print(f"  {side}: файл строк {len(body)}")
        for i, ln in enumerate(body):
            if "mma.m16n8k16" in ln:
                for j in range(max(0, i - 6), min(len(body), i + 3)):
                    print(f"    {j + 1:>5} {body[j].strip()[:150]}")
                break
    return bad


def pr5595_verdict() -> int:
    print("\n--- Strata#5595: набор форматов D_FMTS по файлам")
    bad = 0
    for ref, side in ((UP, "апстрим"), (OURS, "наш main")):
        rows, ok = grep_lines(ref, "STRATA_D_FMTS", ["*"])
        if not ok:
            print(f"  {side}: МЕРКА НЕ СОСТОЯЛАСЬ")
            bad += 1
            continue
        seen = set()
        for path, rest in rows:
            nums = fmts(rest)
            if not nums or (path, rest) in seen:
                continue
            seen.add((path, rest))
            print(f"  {side} {path[:48]:48} fmts {nums} -> {'12 ЕСТЬ' if 12 in nums else '12 нет'}")
        if not seen:
            print(f"  {side}: строки с вызовом макроса не найдены (только упоминания)")
    return bad


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    _, tip = git("rev-parse", "--short", UP)
    _, ourtip = git("rev-parse", "--short", OURS)
    print(f"носитель: только чтение git | апстрим {tip} | наш {ourtip}")
    bad = one("Strata#5044 - учёт отказов батча", "n_refused", ["*.py", "*.cu", "*.cuh", "*.mjs"])
    bad += one("Strata#5467 - FA по mma.m16n8k16", "mma.m16n8k16", ["*.cu", "*.cuh"])
    bad += one("Strata#5595 - down-эксперты Q4_K", "STRATA_D_FMTS", ["*.cu", "*.cuh", "*.cpp", "*.h"])
    bad += pr5467_context() + pr5595_verdict()
    print(f"\nитог: отказов меры {bad}")
    return 0 if bad == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
