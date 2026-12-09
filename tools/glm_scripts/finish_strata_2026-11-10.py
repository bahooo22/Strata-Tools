"""Хвост Strata-очереди: чем закрыться до llama. Всё подряд, один GPU-прогон за раз.

    python -X utf8 finish_strata_2026-11-10.py            # все шаги
    python -X utf8 finish_strata_2026-11-10.py --only 1,2

Порядок не произволен:

  1. паритет СБОРОК «engine/build против build-q3» на 4k-гейте IQ4_XS. Нужен потому, что строка
     HauhauCS IQ4_XS опубликована 08.11 на engine/build (strata-q36 a4479be5, strata_kq.dll
     ad070768), а ud и heretic идут на build-q3 (e55dd49c / 8af8c7e9) — и exe, и DLL разные.
     Без этой меры «для IQ4_XS сборки одинаковы» было бы моим предположением, а не замером.
  2. A/B выравнивания профиля 128k (почему у ud 128k 524 pp против 1100 на 96k).
  3. A/B слотов на 96k (почему q3 всё ещё медленнее q4: 1240 против 1386 на 64k).

Выводы по 2 и 3 читаются из JSONL вручную и только потом превращаются в профили: автоматом
выбирать победителя здесь значит решить вопрос до анализа.

Праздность GPU меряется по всем портам из harness/config (плюс API-точки serve), а не по списку
руками: шаг 3 основной очереди (heretic) сидит на 8097-8101, и запуск на «свободных» 8105/8082 не
мешал бы лишь на бумаге. Новый профиль с новым портом попадает в гейт сам, без правки скрипта.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import pathlib
import subprocess
import sys

# Тот же класс дефекта, что в очереди: decode="utf-8" при cp1251-выводе подпроцесса превращает
# русские строки журнала в U+FFFD, и артефакт нельзя ни прочитать, ни процитировать.
ENV = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SCRIPTS = GLM / "scripts"
sys.path.insert(0, str(SCRIPTS))
import harness_ports as hp  # noqa: E402  — единый список наблюдаемых портов
SESSION = GLM / f"{dt.date.today():%Y-%m-%d}_session"
STRATA = pathlib.Path(r"C:\Projects\Strata-3060Ti")
BUILD = STRATA / "engine" / "build" / "strata-q36.exe"
BUILD_Q3 = STRATA / "engine" / "build-q3" / "strata-q36.exe"
GEN = SCRIPTS / "gen_compare.py"
SHA = SCRIPTS / "sha_steps.py"
AB = SCRIPTS / "ab_ud_profile_2026-11-10.py"
PY = sys.executable
VOCAB = 248320   # словарь KAT IQ4_XS, той модели, на которой снят гейт


def busy_ports() -> list[int]:
    """Наблюдаемые порты — из единого модуля `harness_ports.py`.

    Список руками здесь уже однажды устарел (новые профили hauhaucs 80k/128k, 8111/8112), а
    пропущенный порт в гейте праздности — это не опечатка в комментарии, а два сервера на одном
    GPU одновременно. Номера держит модуль, который читает harness/config; править список в трёх
    скриптах больше не нужно.
    """
    return hp.known_ports()


def idle() -> list[int]:
    return hp.live()


def sh(cmd: list[str], log) -> int:
    print("$", " ".join(str(c) for c in cmd), flush=True)
    proc = subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=ENV)
    for line in (proc.stdout or "").splitlines():
        if line.strip():
            print(line, flush=True)
            log.write(line + "\n")
    for line in (proc.stderr or "").splitlines()[-5:]:
        if line.strip():
            print("  stderr:", line.strip(), flush=True)
    log.flush()
    return proc.returncode


def parity(log) -> int:
    """Один и тот же 4k-гейт на двух сборках, сравнение логов по SHA каждого шага."""
    a = pathlib.Path(rf"E:\tmp\parity-iq4xs-build-{dt.date.today():%Y-%m-%d}.floats")
    b = pathlib.Path(rf"E:\tmp\parity-iq4xs-buildq3-{dt.date.today():%Y-%m-%d}.floats")
    for exe, out in ((BUILD, a), (BUILD_Q3, b)):
        rc = sh([PY, GEN, "run", "--exe", str(exe), "--out", str(out),
                 "--n", "2", "--tokens", "4096"], log)
        if rc:
            print(f"[FAIL] съёмка {exe.name}: rc={rc}")
            return rc
    log.write("\n=== sha_steps: build против build-q3 ===\n")
    rc = sh([PY, SHA, str(a), str(b), "--vocab", str(VOCAB)], log)
    print("[паритет сборок] rc=", rc, "(0 = бит-в-бит, 1 = расхождение)", sep="")
    return rc


def ab(set_name: str, log) -> int:
    return sh([PY, AB, "--set", set_name], log)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="номера шагов: 1=паритет сборок, 2=align, 3=slots")
    a = ap.parse_args()
    want = {s.strip() for s in a.only.split(",") if s.strip()}
    live = idle()
    if live:
        print(f"[GATE] GPU занят: слушаются порты {live}; хвост очереди не запущен")
        return 2
    log_path = SESSION / f"finish-strata-{dt.date.today():%Y-%m-%d}.log"
    rc_all = 0
    with log_path.open("a", encoding="utf-8") as log:
        steps = [("1", "паритет сборок IQ4_XS 4k", parity),
                 ("2", "A/B выравненного профиля 128k", lambda l: ab("align", l)),
                 ("3", "A/B слотов на 96k", lambda l: ab("slots", l))]
        for no, title, fn in steps:
            if want and no not in want:
                continue
            print(f"\n===== хвост {no}: {title} =====", flush=True)
            log.write(f"\n===== {dt.datetime.now():%F %T} шаг {no}: {title} =====\n")
            rc = fn(log)
            rc_all |= rc
            print(f"===== хвост {no}: rc={rc} =====", flush=True)
            if rc and no == "1":
                print("[STOP] без паритета сборок строка HauhauCS в одной сетке не держится")
                return rc_all
    print(f"\n[хвост] rc={rc_all}, лог: {log_path}")
    return rc_all


if __name__ == "__main__":
    sys.exit(main())
