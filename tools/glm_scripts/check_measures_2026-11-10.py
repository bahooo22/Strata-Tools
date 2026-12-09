r"""Гейт мерок сведения: компилируемость скриптов и их самоконтроли одним прогоном.

    python -X utf8 check_measures_2026-11-10.py
    python -X utf8 check_measures_2026-11-10.py --skip-grid

Зачем: за вечер мерки правятся по нескольку раз, а проверять их приходилось отдельными
однострочниками — и ровно так и родился дефект, из-за которого вся серия A/B упала с "no such
group": парсинг строки движка правили в одном скрипте и не переглянули второй. Гейт собирает
самоконтроли в один вызов: компиляция, разбор строки движка на эталоне и саботаже, самоконтроль
сведения сетки, затем полный снимок покрытия.

Самоконтроль каждой мерки обязателен с саботажем: зелёный результат без подбитого входа означает
лишь «функция не упала».
"""
from __future__ import annotations

import argparse
import os
import pathlib
import py_compile
import subprocess
import sys
import time

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SCRIPTS = GLM / "scripts"
PY = sys.executable
# Окружение подпроцесса — с наследованием: ENV без os.environ роняет сокет-провайдер Windows
# (WinError 10106), и проверка «порты свободны» падает не из-за GPU, а из-за меня.
ENV = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}

# Что обязано компилироваться: сами мерки плюс скрипты, которые их вызывают.
COMPILE = ["harness_ports.py", "grid_coverage_2026-11-10.py", "evolution_data_2026-11-10.py",
           "evolution_report_2026-11-10.py", "ab_read_2026-11-10.py",
           "ab_ud_profile_2026-11-10.py", "finish_strata_2026-11-10.py",
           "run_tail_chain_2026-11-10.py", "run_grid_q3_2026-11-10.py",
           "run_llama_gaps_2026-11-10.py", "check_measures_2026-11-10.py",
           "prompt_chars_audit_2026-11-10.py", "llama_binary_audit_2026-11-10.py",
           "model_quant_audit_2026-11-10.py"]

CHECKS = [("самоконтроль парсера A/B", ["ab_ud_profile_2026-11-10.py", "--selftest"]),
          ("самоконтроль сведения сетки", ["evolution_data_2026-11-10.py", "--selftest"]),
          ("сверка данных эволюции", ["evolution_data_2026-11-10.py", "--check"]),
          # selftest меряет полноту списка портов; занятость карты для гейта мерки — норма, иначе
          # «красный гейт» совпадал бы с «идёт прогон» и переставал бы что-то значить
          ("целостность списка портов", ["harness_ports.py", "--selftest"]),
          # обе меры ловят класс дефектов, из-за которого строка сетки выглядела свойством движка:
          # в одной оси ряды двух квантов и форковый бинарь, записанный в стоковую строку
          ("один квант в одной оси", ["model_quant_audit_2026-11-10.py"]),
          ("сток и форк не перепутаны", ["llama_binary_audit_2026-11-10.py", "--bins"])]
GRID = ("полное покрытие сетки", ["grid_coverage_2026-11-10.py"])


def run(title: str, args: list[str]) -> tuple[bool, float, str]:
    t0 = time.time()
    proc = subprocess.run([PY, *args], cwd=str(SCRIPTS), env=ENV, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    out = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode == 0, time.time() - t0, out.strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-grid", action="store_true", help="не переснимать покрытие целиком")
    a = ap.parse_args()

    bad = 0
    for name in COMPILE:
        try:
            py_compile.compile(str(SCRIPTS / name), doraise=True)
        except py_compile.PyCompileError as e:
            print(f"[FAIL] сборка байт-кода {name}: {e.msg.splitlines()[-1] if e.msg else e}")
            bad += 1
    print(f"[компиляция] файлов {len(COMPILE)}, провалов {bad}")

    checks = list(CHECKS)
    if not a.skip_grid:
        checks.append(GRID)
    for title, args in checks:
        ok, secs, out = run(title, args)
        print(f"\n===== {title}: {'ок' if ok else 'ПРОВАЛ'} ({secs:.0f} с) =====")
        print(out if ok else out[-4000:])
        if not ok:
            bad += 1
    print(f"\n[гейт мерок] {'зелёный' if not bad else f'красный, провалов: {bad}'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
