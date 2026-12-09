"""Состояние съёмочного вечера 16.11 одним прогоном.

Печатает: (1) покрытие рамки 50 клеток по артефакту JSONL с медианами повторов,
(2) разбивку записей по метке `tag`, (3) последние N записей, (4) хвосты журналов
очередей, (5) живые процессы стенда и свободную RAM/VRAM, (6) заполнение окон по `fill`.
Только читает.

Запуск:  python -X utf8 glm/scripts/queue_state_2026-11-16.py [--tail 12]
Коды:    0 - меры сняты, 2 - артефакт или журнал не читаются (проверка не состоялась).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys

SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session")
ART = SESS / "grid16-2026-11-16.jsonl"
FAMS = ["heretic-q4km", "heretic-q5km", "kat-iq4xs", "huihui-q5km", "kat-q5km"]
WINS = ["64k", "80k", "96k", "128k", "160k"]
LEGS = ["strata", "llama"]
PROC_MARKS = ["grid16_run_2026-11-16.py", "live_strata.py", "needle_run.py",
              "llama-server", "strata-q36.exe", "queue_step1_step2", "queue_step3plus"]


def median(vals: list[float]) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def load_records() -> tuple[list[dict], int]:
    if not ART.is_file():
        return [], 0
    rows, bad = [], 0
    for i, line in enumerate(ART.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            bad += 1
            print(f"  !! строка {i} артефакта не разобрана: {line[:80]}")
    return rows, bad


def report_records(rows: list[dict], bad: int) -> int:
    print(f"=== артефакт: {ART.name} ===")
    print(f"записей: {len(rows)}  неразобранных строк: {bad}")
    by_tag: dict[str, int] = {}
    for r in rows:
        by_tag[str(r.get("tag") or "без метки")] = by_tag.get(str(r.get("tag") or "без метки"), 0) + 1
    print("по меткам: " + ", ".join(f"{k}={v}" for k, v in sorted(by_tag.items())))

    # Для клетки решает ПОСЛЕДНЯЯ запись ключа (семантика --report), повторы - медианой.
    cells: dict[tuple[str, str, str], list[dict]] = {}
    for r in rows:
        key = (str(r.get("family")), str(r.get("leg")), str(r.get("window")))
        cells.setdefault(key, []).append(r)

    filled = 0
    for fam in FAMS:
        for leg in LEGS:
            parts = []
            for w in WINS:
                recs = cells.get((fam, leg, w)) or []
                ok = [r for r in recs if r.get("rc") == 0]
                if not ok:
                    code = recs[-1].get("rc") if recs else "нет записи"
                    parts.append(f"{w}: нет {code}")
                    continue
                pp = median([float(r["pp"]) for r in ok if r.get("pp") is not None])
                tg = median([float(r["tg"]) for r in ok if r.get("tg") is not None])
                x = len(ok)
                fills = [r.get("fill") for r in ok if r.get("fill") is not None]
                ftxt = f" f{median([float(v) for v in fills]):.2f}" if fills else ""
                parts.append(f"{w}: {pp:.1f}/{tg:.1f}x{x}{ftxt}"
                             if pp is not None and tg is not None else f"{w}: ?x{x}")
                filled += 1
            print(f"{fam:<14} {leg:<7} " + "  ".join(parts))
    print(f"клеток с мерой rc=0: {filled}/50")

    tune = [r for r in rows if r.get("tag") == "tune" or r.get("tag") == "ladder"]
    if tune:
        print(f"\n=== подбор/лесенка: {len(tune)} записей ===")
        for r in tune[-40:]:
            print(f"  {r.get('tag')} {r.get('family')} {r.get('leg')} {r.get('window')} "
                  f"rc={r.get('rc')} pp={r.get('pp')} tg={r.get('tg')} "
                  f"hot={r.get('hot_seconds')} fill={r.get('fill')} note={str(r.get('note'))[:60]}")
    return filled


def report_tail(n: int) -> None:
    rows, bad = load_records()
    if not rows:
        print("ЧТЕНИЕ НЕ СОСТОЯЛОСЬ: артефакт пуст или отсутствует")
        return
    print(f"\n=== последние {n} записей ===")
    for r in rows[-n:]:
        print(f"  {r.get('ts')} {r.get('family')}/{r.get('leg')}/{r.get('window')} "
              f"tag={r.get('tag')} rc={r.get('rc')} pp={r.get('pp')} tg={r.get('tg')} "
              f"sec={r.get('seconds')} fill={r.get('fill')}")


def report_queues(patterns: tuple[str, ...]) -> None:
    print("\n=== журналы очередей ===")
    logs = sorted(SESS.glob("queue*.log"), key=lambda p: p.stat().st_mtime)
    logs += sorted(SESS.glob("stage*.log"), key=lambda p: p.stat().st_mtime)
    if not logs:
        print("  журналов очередей не найдено")
        return
    for p in logs[-6:]:
        raw = p.read_bytes()
        # Журналы очередей, написанные редиректом PowerShell 5.1 (`*>>`), лежат в UTF-16LE:
        # по байтам это NUL между каждой буквой, и errors="replace" даёт кашу вместо причин.
        if raw[:2] == b"\xff\xfe" or (len(raw) > 2 and raw[1] == 0 and raw[3] == 0):
            text = raw.decode("utf-16-le", errors="replace").lstrip("\ufeff")
        else:
            text = raw.decode("utf-8", errors="replace")
        lines = text.splitlines()
        print(f"  {p.name} ({len(lines)} строк, mtime {__import__('datetime').datetime.fromtimestamp(p.stat().st_mtime):%H:%M:%S})")
        for ln in lines[-5:]:
            print(f"    | {ln[:150]}")


def report_live() -> None:
    print("\n=== живые процессы стенда ===")
    # Метки держит ОТДЕЛЬНЫЙ файл-вход, а не `-Command "$m=@(...)"`: дочерний powershell носит
    # собственный запрос в CommandLine и совпадал с ним, так что мерка печатала свой же зонд
    # как живой процесс стенда (замер 14:16, PID 13564).
    ps = pathlib.Path(__file__).resolve().parent / "stand_probe_rows_2026-11-16.ps1"
    out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                          "-File", str(ps)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    hits = [l.strip() for l in out.stdout.splitlines() if l.strip() and "|" in l]
    if out.returncode != 0 or any("НЕ СОСТОЯЛСЯ" in l for l in out.stdout.splitlines()):
        print(f"  зонд процессов не состоялся (rc={out.returncode}): {out.stderr.strip()[:200]}")
    for l in hits:
        print(f"  {l}")
    if not hits:
        print("  совпадений нет - стенд свободен")
    g = shutil.which("nvidia-smi")
    if g:
        r = subprocess.run([g, "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True)
        print(f"  VRAM free: {r.stdout.strip() or 'нет данных'} MiB (rc={r.returncode})")
    else:
        print("  nvidia-smi не найден - VRAM не мерена")
    vm = subprocess.run(["powershell", "-NoProfile", "-Command",
                         "[math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB,1)"],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(f"  RAM free: {vm.stdout.strip() or 'нет данных'} ГиБ (rc={vm.returncode})")


def report_fill(rows: list[dict]) -> int:
    """Заполнение окна по семейству: `fill` есть только у записей Страта-ноги (prompt_tokens/ctx).

    Мерка снята 16.11 ради одного вопроса: годится ли абсолютный порог заполнения. Ответ - нет:
    у законных точек рамки fill 0.85-0.99, потому что плотность знаков на токен у токенизаторов
    разная. Заодно печатается, сколько клеток прежнее правило (>= 0.95) объявило бы бракованными.
    """
    groups: dict[tuple[str, str], dict[str, list[float]]] = {}
    for r in rows:
        if r.get("rc") != 0 or r.get("fill") is None:
            continue
        groups.setdefault((str(r.get("family")), str(r.get("leg"))), {}) \
            .setdefault(str(r.get("window")), []).append(float(r["fill"]))
    if not groups:
        print("ЧТЕНИЕ НЕ СОСТОЯЛОСЬ: записей с полем fill нет")
        return 2
    old_bad = old_all = abs_bad = abs_all = 0
    print(f"{'семейство/нога':<26} " + "  ".join(f"{w:>6}" for w in WINS) + "   минимум")
    for (fam, leg), per_win in sorted(groups.items()):
        meds = {w: median(v) for w, v in per_win.items()}
        old_bad += sum(1 for f in meds.values() if f < 0.95)
        old_all += len(meds)
        abs_bad += sum(1 for f in meds.values() if f < 0.80)
        abs_all += len(meds)
        row = "  ".join(f"{meds[w]:>6.3f}" if w in meds else "     -" for w in WINS)
        line = f"{fam + '/' + leg:<26} {row}   {min(meds.values()):.3f}"
        outside = sorted((w for w in meds if w not in WINS), key=lambda x: int(x[:-1]))
        print(line + "".join(f"   {w}={meds[w]:.3f}" for w in outside))
    print(f"клеток с fill ниже прежнего абсолютного 0.95: {old_bad} из {old_all}")
    print(f"клеток с fill ниже санитарного 0.80: {abs_bad} из {abs_all}")
    return 0


def selftest_fill() -> int:
    """Контроль разбора fill на синтетике: rc!=0 и запись без поля не считаются, медиана - по всем."""
    rows = [{"rc": 0, "fill": 0.9, "family": "a", "leg": "strata", "window": "64k"},
            {"rc": 0, "fill": 0.7, "family": "a", "leg": "strata", "window": "64k"},
            {"rc": 0, "family": "a", "leg": "strata", "window": "80k"},
            {"rc": 1, "fill": 0.1, "family": "a", "leg": "strata", "window": "80k"},
            {"rc": 0, "fill": 0.99, "family": "b", "leg": "llama", "window": "64k"}]
    groups: dict[tuple[str, str], dict[str, list[float]]] = {}
    for r in rows:
        if r.get("rc") != 0 or r.get("fill") is None:
            continue
        groups.setdefault((str(r.get("family")), str(r.get("leg"))), {}) \
            .setdefault(str(r.get("window")), []).append(float(r["fill"]))
    kept = sum(len(vals) for inner in groups.values() for vals in inner.values())
    ok = (groups == {("a", "strata"): {"64k": [0.9, 0.7]}, ("b", "llama"): {"64k": [0.99]}}
          and abs(median(groups[("a", "strata")]["64k"]) - 0.8) < 1e-9 and kept == 3)
    print("selftest fill:", "ok" if ok else "FAIL", "| групп", len(groups),
          "| записей после гейтов", kept)
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tail", type=int, default=12)
    ap.add_argument("--what", default="all",
                    choices=["all", "cells", "tail", "queues", "live", "fill"])
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest_fill()
    if a.what in ("all", "cells"):
        rows, bad = load_records()
        filled = report_records(rows, bad)
        if not rows:
            print("ЧТЕНИЕ НЕ СОСТОЯЛОСЬ: артефакт пуст или отсутствует")
            return 2
        if filled == 0:
            return 2
    if a.what in ("all", "fill"):
        rows, _ = load_records()
        rc = report_fill(rows)
        if a.what == "fill":
            return rc
    if a.what in ("all", "tail"):
        report_tail(a.tail)
    if a.what in ("all", "queues"):
        report_queues(PROC_MARKS)
    if a.what in ("all", "live"):
        report_live()
    return 0


if __name__ == "__main__":
    sys.exit(main())
