#!/usr/bin/env python3
"""Приёмка офлайн-части плана 15.11 одним прогоном: repack-скрипт и мера годности.

    python -X utf8 repack_ssm_acceptance_2026-11-15.py --full
    python -X utf8 repack_ssm_acceptance_2026-11-15.py --selftest
    python -X utf8 repack_ssm_acceptance_2026-11-15.py --controls
    python -X utf8 repack_ssm_acceptance_2026-11-15.py --preflight

Шаги (номера соответствуют разделу "Проверка" плана):
  1 саботаж-контроль repack_ssm_q8.py --selftest;
  2 --dry-run по живому heretic Q4_K_M: «менять нечего»;
  3 --selftest прежней меры (ssm_alpha=q5_K обязана отвергаться);
  4 мера попозиционным аргументом по ОДНОМУ файлу: вердикт зависит от файла, а не от памяти
    скрипта - healthy heretic Q4_K_M даёт ПРИМЕТ, а префикс huihui q4_k_m даёт прежний отказ
    по ролям ssm_alpha/ssm_beta (это офлайн-замена пункта «новый файл», который требует
    скачивания);
  5 снимок дисков и файлов - числа для решения о скачивании huihui q4_k_m (~19,7 ГиБ).

Полный вывод каждого шага пишется в лог рядом с артефактом, чтобы цифры в документе были
из фактического прогона.
"""
from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
GLM = HERE.parent
LOG_DIR = GLM / "2026-11-15_session"
REPACK = HERE / "repack_ssm_q8.py"
FIT = HERE / "huihui_vs_kat_fit_2026-11-15.py"
GGUF_PY = pathlib.Path(r"C:\Projects\Strata-3060Ti\llama.cpp\gguf-py")

HERETIC_Q4KM = pathlib.Path(
    r"D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf")
KAT_Q5_SSM_Q8 = pathlib.Path(
    r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_S-ssm-q8.gguf")
HUIHUI_Q4KM_PREFIX = pathlib.Path(
    r"E:\tmp\huihui_probe\prefixes\huihui-qwen3.6-35b-a3b-claude-4.7-opus-abliterated-q4_k_m.gguf.prefix")
HUIHUI_Q4KM_BYTES = 21_166_758_752          # размер из headers.json прогона
DELTA_F32 = 13_516_800                      # q4_k -> f32 по 60 тензорам ssm_alpha/ssm_beta
DELTA_Q8 = 1_966_080                        # q4_k -> q8_0 по тем же 60 тензорам

results: list = []
log_lines: list = []


def run_step(name: str, argv, expect_rc: int, markers: list[str], must_be_absent: list[str]
             ) -> bool:
    print(f"\n=== {name}")
    print(f"    команда: {' '.join(str(x) for x in argv)}")
    p = subprocess.run([str(x) for x in argv], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    log_lines.append(f"### {name}\n$ {' '.join(str(x) for x in argv)}\nrc={p.returncode}\n{out}\n")
    print(out.rstrip())
    ok = p.returncode == expect_rc
    why = [] if ok else [f"rc={p.returncode}, ждали {expect_rc}"]
    for m in markers:
        if m not in out:
            ok = False
            why.append(f"нет маркера «{m}»")
    for m in must_be_absent:
        if m in out:
            ok = False
            why.append(f"не должно быть маркера «{m}»")
    print(f"    {'OK  ' if ok else 'FAIL'} rc={p.returncode} "
          f"{'; '.join(why) if why else 'маркеры на месте'}")
    results.append((name, ok, p.returncode, why))
    return ok


def selftest_steps(py: str) -> None:
    run_step("1 саботаж-контроль repack_ssm_q8.py --selftest",
             [py, "-X", "utf8", REPACK, "--selftest"], 0,
             ["случаев=5 пройдено=5", "OK   саботаж-контроль"], ["FAIL саботаж-контроль"])
    run_step("3 --selftest прежней меры годности",
             [py, "-X", "utf8", FIT, "--selftest"], 0,
             ["отвергнута, как надо"], ["ПРОВАЛ МЕРЫ"])


def control_steps(py: str) -> None:
    if not HERETIC_Q4KM.is_file():
        print(f"[НЕТ ФАЙЛА] {HERETIC_Q4KM} - контроль dry-run не состоялся")
        results.append(("2 --dry-run по живому heretic Q4_K_M", False, None, ["файла нет"]))
        return
    run_step("2 --dry-run по живому heretic Q4_K_M (менять нечего)",
             [py, "-X", "utf8", REPACK, str(HERETIC_Q4KM), "", "--dry-run"], 0,
             ["менять нечего"], ["ОТКАЗ", "записалось"])
    if not HUIHUI_Q4KM_PREFIX.is_file():
        print(f"[НЕТ ФАЙЛА] {HUIHUI_Q4KM_PREFIX} - контроль 4 не состоялся")
        results.append(("4 вердикт по одному файлу", False, None, ["префикса нет"]))
        return
    run_step("4a мера позиционным аргументом: здоровый файл -> ПРИМЕТ",
             [py, "-X", "utf8", FIT, str(HERETIC_Q4KM)], 0,
             ["входы взяты позиционным аргументом: 1", "СТРАТА: ПРИМЕТ"], ["НЕ ПРИМЕТ"])
    run_step("4b мера позиционным аргументом: huihui q4_k_m -> прежний отказ по ssm",
             [py, "-X", "utf8", FIT, str(HUIHUI_Q4KM_PREFIX)], 0,
             ["НЕ ПРИМЕТ", "f32-путь: ssm_alpha.weight", "f32-путь: ssm_beta.weight",
              "входы взяты позиционным аргументом: 1"], ["СТРАТА: ПРИМЕТ"])


def preflight() -> None:
    print("\n=== 5 префлайт: что лежит и сколько свободно")
    print(f"    python: {sys.executable}")
    print(f"    gguf-py: {GGUF_PY} {'есть' if GGUF_PY.is_dir() else 'НЕТ - rc=2 у скрипта'}")
    models = pathlib.Path(r"G:\Strata+Llama\Models")
    for label, p in (("heretic Q4_K_M (D:)", HERETIC_Q4KM),
                     ("KAT Q5 ssm-q8 (D:)", KAT_Q5_SSM_Q8),
                     ("префикс huihui q4_k_m", HUIHUI_Q4KM_PREFIX),
                     ("huihui q5_k_m (G:)",
                      models / "huihui-qwen3.6-35b-a3b-claude-4.7-opus-abliterated-q5_k_m.gguf"),
                     ("KAT Q5_K_M (G:)",
                      models / "KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_M.gguf"),
                     ("KAT Q5 ssm-q8 (G:, копия)",
                      models / "KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-Q5_K_S-ssm-q8.gguf")):
        size = f"{p.stat().st_size:,} Б" if p.exists() else "нет"
        print(f"    {label:24s} {size}  {p}")
    for drive in ("C:\\", "D:\\", "E:\\", "F:\\", "G:\\"):
        try:
            u = shutil.disk_usage(drive)
            print(f"    диск {drive} свободно {u.free / 2**30:,.1f} ГиБ из {u.total / 2**30:,.0f} ГиБ")
        except OSError as exc:
            print(f"    диск {drive}: {exc}")
    print("    дельта репака в f32 у обоих q5_k-оригиналов одинакова: 60 тензоров [2048, 32] "
          f"Q5_K -> F32 = {DELTA_F32:+,} Б")
    print("    префикс huihui q4_k_m оставлен в списке как прежний контроль шага 4, "
          "объектом вечера он больше не является")


def main() -> int:
    args = sys.argv[1:] or ["--full"]
    py = sys.executable
    if "numpy" not in str(pathlib.Path(py).parent) and "engine" not in str(pathlib.Path(py)).lower():
        print(f"[WARN] запуск не из venv стенда: {py} - numpy может отсутствовать")
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    if "--preflight" in args or "--full" in args:
        preflight()
    if "--selftest" in args or "--full" in args:
        selftest_steps(py)
    if "--controls" in args or "--full" in args:
        control_steps(py)
    log = LOG_DIR / "repack-ssm-acceptance-2026-11-15.log"
    log.write_text("\n".join(log_lines) or "прогонов не было\n", encoding="utf-8")
    print(f"\nлог: {log} ({log.stat().st_size:,} Б)")
    print("\n=== ИТОГ")
    bad = 0
    for name, ok, rc, why in results:
        print(f"{'OK  ' if ok else 'FAIL'} {name}  rc={rc}"
              + (f"  ({'; '.join(why)})" if why else ""))
        bad += 0 if ok else 1
    print(f"шагов={len(results)} пройдено={len(results) - bad}")
    if not results:
        if "--full" in args:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ни один шаг не запущен")
            return 2
        print("префлайт без шагов: ничего не проверялось, только снимок дисков и файлов")
        return 0
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
