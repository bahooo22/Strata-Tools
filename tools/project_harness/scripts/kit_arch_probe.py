#!/usr/bin/env python3
"""Часть 4.3: предельная цена каждой архитектуры CUDA в сборке.

Общий прогон multi-arch даёт только суммарное время; из него нельзя сказать, сколько стоит
именно sm_120. Здесь берём настоящие команды компиляции из compile_commands.json выбранного
каталога сборки, вырезаем из них все флаги архитектуры и подставляем один арх, затем
компилируем тот же файл в отбрасываемый объектник и меряем время. Файлы берутся самые тяжёлые
(по размеру исходника среди CUDA-трансляций), поэтому цифра — верхняя оценка вклада архы,
а не среднее по дереву.

    python harness\\scripts\\kit_arch_probe.py --build engine\\build-kit --archs 86;89;120 ^
        --out dist\\gpu-infer-kit\\arch-probe-strata.json --top 3

Коды возврата: 0 — промерено по всем архам; 1 — хотя бы одна компиляция упала;
2 — проверка не состоялась (нет compile_commands.json, нет CUDA-файлов, пустой список архов).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

# Флаги архитектуры, которые ставит CMake: --generate-code=arch=compute_86,code=[compute_86,sm_86]
# и его же короткая форма -gencode arch=compute_86,code=sm_86.
RE_GENCODE = re.compile(r"(?:--generate-code=|-gencode\s+)\S+")


def load_commands(build_dir: Path) -> list[dict]:
    cc = build_dir / "compile_commands.json"
    if not cc.is_file():
        return []
    data = json.loads(cc.read_text(encoding="utf-8", errors="replace"))
    return [e for e in data if e.get("command") or e.get("arguments")]


def command_text(entry: dict) -> str:
    if entry.get("command"):
        return entry["command"]
    return subprocess.list2cmdline(entry["arguments"])


def cuda_units(entries: list[dict]) -> list[tuple[dict, int]]:
    out = []
    for e in entries:
        src = Path(e["file"])
        if src.suffix not in (".cu", ".cpp") or not src.is_file():
            continue
        argv = win_argv(command_text(e))
        if not argv or "nvcc" not in Path(argv[0]).name.lower():
            continue
        out.append((e, src.stat().st_size))
    out.sort(key=lambda kv: -kv[1])
    return out


def win_argv(cmd: str) -> list[str]:
    """Разбор строки команды по правилам, которые описаны в MSDN «Parsing C Command-Line
    Arguments» - ровно так же Windows строит argv для CreateProcess и ровно так же его собирает
    subprocess.list2cmdline. Правило для серии из k обратных слэшей, за которой стоит кавычка:

      k чётное  -> k/2 слэшей в токен, кавычка СУЩЕСТВЕННАЯ (открывает или закрывает цитирование);
      k нечётное -> k//2 слэшей плюс ЛИТЕРАЛЬНАЯ кавычка в токене, цитирование не меняется.

    Прежняя упрощённая версия это правило теряла и на `-DSTRATA_VERSION=\\"0.1.59.1\\"` выдавала
    токен с хвостовым слэшем вместо кавычек; nvcc отвечал `fatal: Stray '"' character`, и весь
    прогон падал за нулевое время. Нужен именно этот разбор, потому что вызываем компилятор
    списком аргументов без оболочки, а значит токен обязан дойти до nvcc тем же, чем он был в
    команде CMake: '-Xcompiler=" /EHsc"' остаётся одним токеном с пробелом внутри,
    а '\\\"' превращается в настоящую кавычку внутри токена."""
    argv: list[str] = []
    i, n = 0, len(cmd)
    while True:
        while i < n and cmd[i] in " \t":
            i += 1
        if i >= n:
            break
        parts: list[str] = []
        in_q = False
        while i < n:
            c = cmd[i]
            if c == "\\":
                j = i
                while j < n and cmd[j] == "\\":
                    j += 1
                k = j - i
                if j < n and cmd[j] == '"':
                    parts.append("\\" * (k // 2))
                    if k % 2:
                        parts.append('"')
                    else:
                        in_q = not in_q
                    i = j + 1
                    continue
                parts.append("\\" * k)
                i = j
                continue
            if c == '"':
                in_q = not in_q
                i += 1
                continue
            if c in " \t" and not in_q:
                break
            parts.append(c)
            i += 1
        argv.append("".join(parts))
    return argv


def one_arch_argv(cmd: str, arch: str) -> list[str]:
    """Аргументы команды без архитектурных флагов, плюс ровно один выбранный арх.
    '-gencode' ставится парой токенов ('-gencode' и 'arch=...,code=...'), поэтому после
    голого '-gencode' выбрасывается и следующий аргумент: иначе в команде осталась прежняя
    архитектура, и прогон молча мерил бы две архитектуры вместо одной."""
    kept: list[str] = []
    skip_next = False
    for t in win_argv(cmd):
        if skip_next:
            skip_next = False
            continue
        if t == "-gencode":
            skip_next = True
            continue
        if RE_GENCODE.fullmatch(t):
            continue
        kept.append(t)
    flag = f"--generate-code=arch=compute_{arch},code=sm_{arch}"
    return kept[:1] + [flag] + kept[1:]


def set_out(argv: list[str], obj: Path) -> list[str]:
    """Меняем выходной объектник на временный прогона, не трогая остальное."""
    out = list(argv)
    for i, tok in enumerate(out):
        if tok == "-o" and i + 1 < len(out):
            out[i + 1] = str(obj)
            return out
        if tok.startswith("-o") and len(tok) > 2:
            out[i] = "-o" + str(obj)
            return out
    out += ["-o", str(obj)]
    return out


def selftest() -> int:
    """Саботаж-контроль: если вырезание флагов не сработает, прогон компилировал бы все три
    архы подряд, и мера «цена архитектуры» врала бы молча. Отдельный класс отказа — кривой
    разбор строки команды: он не врёт медленно, а роняет компилятор сразу, поэтому его ловят
    контроли win_argv на входах, где ответ зависит от правила про слэши перед кавычкой."""
    fixed = ('"F:\\CUDA\\bin\\nvcc.exe" -DSTRATA=1 --generate-code=arch=compute_86,code=[compute_86,sm_86] '
             '--generate-code=arch=compute_89,code=[compute_89,sm_89] -Xcompiler=" /EHsc" '
             '-c kernel.cu -o "build\\kernel.cu.obj"')
    argv = one_arch_argv(fixed, "120")
    joined = " ".join(argv)
    ok1 = ("compute_86" not in joined and "compute_89" not in joined and
           "--generate-code=arch=compute_120,code=sm_120" in joined)
    print(f"{'PASS' if ok1 else 'FAIL'} прежние архи вырезаны, осталась одна: {joined[:100]}")
    # кавычки CRT: '-Xcompiler=" /EHsc"' обязан остаться ОДНИМ токеном с пробелом внутри
    ok2 = any(t == "-Xcompiler= /EHsc" for t in argv)
    print(f"{'PASS' if ok2 else 'FAIL'} токен с пробелом внутри кавычек разобран целиком: "
          f"{[t for t in argv if 'EHsc' in t]}")
    short = one_arch_argv('nvcc.exe -c a.cu -gencode arch=compute_86,code=sm_86 -o a.obj', "89")
    ok3 = "compute_86" not in " ".join(short) and "compute_89,code=sm_89" in " ".join(short)
    print(f"{'PASS' if ok3 else 'FAIL'} короткая форма -gencode тоже вырезается: {short}")
    moved = set_out(["nvcc.exe", "-c", "a.cu", "-o", "a.obj"], Path("p.tmp.obj"))
    ok4 = moved[-2:] == ["-o", "p.tmp.obj"]
    print(f"{'PASS' if ok4 else 'FAIL'} выходной файлик подменён: {moved}")

    # Разбор слэшей перед кавычкой по MSDN: 2n слэшей -> n слэшей + существенная кавычка,
    # 2n+1 -> n слэшей + литеральная кавычка.
    got = win_argv(r'nvcc.exe -DVER=\"0.1.59.1\" -c a.cu')
    ok5 = got == ['nvcc.exe', '-DVER="0.1.59.1"', '-c', 'a.cu']
    print(f"{'PASS' if ok5 else 'FAIL'} экранированная кавычка \\\\\" стала символом токена: {got}")
    esc_in = r'a \\"b c\\" d'
    ok6 = win_argv(esc_in) == ["a", "\\b c\\", "d"]
    print(f"{'PASS' if ok6 else 'FAIL'} слэши перед кавычкой разобраны по MSDN: "
          f"вход {esc_in!r} -> {win_argv(esc_in)}")
    empty_in = 'a "" b'
    ok7 = win_argv(empty_in) == ["a", "", "b"]
    print(f"{'PASS' if ok7 else 'FAIL'} пустой аргумент в кавычках остался токеном: "
          f"вход {empty_in!r} -> {win_argv(empty_in)}")
    # round-trip: то, что мы собрали списком, subprocess обязана передать компилятору теми же
    # токенами; расхождение = компилятор получит другой командной строкой, чем CMake.
    toks = [r'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3\bin\nvcc.exe', '-DVER="0.1.59.1"', "-Xcompiler= /EHsc",
            r"-IC:\Projects\engine\include", "-c", "iq_kernels.cu", "-o", r"a b\c.obj"]
    back = win_argv(subprocess.list2cmdline(toks))
    ok8 = back == toks
    print(f"{'PASS' if ok8 else 'FAIL'} токены проходят разбор/кодирование без потерь: "
          f"{[t for t, u in zip(back, toks) if t != u]}")
    return 0 if all([ok1, ok2, ok3, ok4, ok5, ok6, ok7, ok8]) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", required=True, type=Path, help="каталог сборки с compile_commands.json")
    ap.add_argument("--archs", required=True, help="список через точку с запятой: 86;89;120")
    ap.add_argument("--out", type=Path, required=True, help="куда положить JSON с замером")
    ap.add_argument("--top", type=int, default=3, help="сколько самых тяжёлых файлов мерить")
    ap.add_argument("--selftest", action="store_true", help="проверить разбор и вырезание на фиктивной команде")
    a = ap.parse_args()

    if a.selftest:
        return selftest()

    archs = [x.strip() for x in a.archs.split(";") if x.strip()]
    if not archs:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: пустой список архитектур", file=sys.stderr)
        return 2
    entries = load_commands(a.build)
    if not entries:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в {a.build} нет compile_commands.json "
              "(нужен -DCMAKE_EXPORT_COMPILE_COMMANDS=ON)", file=sys.stderr)
        return 2
    all_units = cuda_units(entries)
    units = all_units[: a.top]
    if not units:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в compile_commands.json нет ни одной CUDA-трансляции",
              file=sys.stderr)
        return 2
    # nvcc обязан вызвать host-компилятор, и без среды MSVC он отказывает мгновенно. Это не
    # «цена архитектуры», а отсутствие прогона: rc=1 на нулевом времени выглядит как замер и
    # молча врёт, поэтому среда проверяется ДО и требует rc=2. build_kit.ps1 поднимает vcvars64,
    # руками прогон имеет смысл только из cmd-обёртки с тем же vcvars64.bat.
    if not (shutil.which("cl") or shutil.which("cl.exe") or os.environ.get("INCLUDE")):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет среды MSVC (cl.exe не в PATH и INCLUDE пуст) - "
              "запускать harness\\scripts\\build_kit.ps1 либо cmd /c vcvars64.bat перед прогоном",
              file=sys.stderr)
        return 2

    print(f"каталог сборки: {a.build}")
    print(f"файлов меряется: {len(units)} из {len(all_units)} CUDA-трансляций, архы {archs}")
    rows = []
    rc_total = 0
    for entry, size in units:
        src = Path(entry["file"])
        cwd = str(Path(entry.get("directory") or a.build))
        base = command_text(entry)
        for arch in archs:
            argv = set_out(one_arch_argv(base, arch), a.build / f"probe_{src.stem}_{arch}.obj")
            obj = Path(argv[argv.index("-o") + 1])
            t0 = time.monotonic()
            try:
                p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=3600)
                rc, err = p.returncode, (p.stderr or "") + "\n" + (p.stdout or "")
            except OSError as exc:
                rc, err = 127, f"не удалось вызвать компилятор: {exc}"
            secs = round(time.monotonic() - t0, 1)
            if obj.exists():
                obj.unlink()
            if rc != 0:
                rc_total = 1
                tail = [l for l in err.strip().splitlines() if l][-3:]
                print(f"  FAIL sm_{arch} {src.name}: rc={rc} :: " + " / ".join(tail))
            else:
                print(f"  sm_{arch} {src.name}: {secs} с ({size} байт исходника)")
            rows.append({"file": src.name, "arch": arch, "seconds": secs, "rc": rc,
                         "src_bytes": size, "argv_head": argv[:3]})
    totals = {arch: round(sum(r["seconds"] for r in rows if r["arch"] == arch), 1) for arch in archs}
    print("сумма по архам: " + ", ".join(f"sm_{k} {v} с" for k, v in totals.items()))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"build": str(a.build), "archs": archs, "totals_s": totals,
                                 "units": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"замер: {a.out}")
    return rc_total


if __name__ == "__main__":
    sys.exit(main())
