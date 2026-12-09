#!/usr/bin/env python3
"""Приёмка шага 5: один рычаг тремя носителями плюс три саботажа.

Запускает собранный strata-q36.exe последовательно (видеокарта одна) и сверяет
эффективные значения по строкам баннера, а биты прогона — по строке `gen:` в stdout.

    python knob5_carriers_2026-11-17.py --exe C:\\Projects\\Strata-3060Ti\\engine\\build-kit-portable\\strata-q36.exe
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import random
import subprocess
import sys
import time

MODEL = r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
BOGUS = r"E:\tmp\knob5-no-such.gguf"
# Точный набор аргументов 64k из rule harness/config/strata-coder-64k.json
# (снят прогоном recommend.py --window 65536 по этой модели), без --fa/--super-chunk:
# их носитель и есть предмет приёмки.
BASE_ARGS = ["--max-context", "65536", "--chunk", "128", "--batch", "1", "--no-graph",
             "--prefill", "2048", "--mtp", "0", "--kv-type", "q4_0",
             "--vram-reserve-mib", "512", "--att-mb", "256", "--n", "12"]
TIMEOUT_S = 900


def prompt_ids(n: int = 1200) -> str:
    rng = random.Random(20261117)
    return ",".join(str(rng.randrange(1, 100000)) for _ in range(n))


def timings(err: str) -> list[str]:
    return [l.strip() for l in err.splitlines() if "tok/s" in l or "super-chunk" in l][:6]


def run(exe: str, args: list[str], env_extra: dict[str, str]) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("STRATA_Q36")}
    extra_path = [str(pathlib.Path(exe).parent), r"F:\CUDA\cuda-13.3\bin"]
    env["PATH"] = os.pathsep.join(extra_path + [env.get("PATH", "")])
    env.update(env_extra)
    t0 = time.time()
    try:
        p = subprocess.run([exe] + args, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=env, timeout=TIMEOUT_S)
        out, err, rc = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = (exc.stderr or b"").decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        rc = -1
    return {"rc": rc, "secs": round(time.time() - t0, 1), "stdout": out, "stderr": err,
            "env": dict(env_extra), "args": args, "timings": timings(err),
            "gen_line": next((l for l in out.splitlines() if l.startswith("gen:")), "")}


def cases(tokens: str) -> list[tuple[str, dict, list[str]]]:
    full = ["--model", MODEL] + BASE_ARGS + ["--tokens", tokens]
    return [
        ("R1 env", {"STRATA_Q36_FA_LAYER": "all", "STRATA_Q36_SUPER_CHUNK": "8"}, full),
        ("R2 cli", {}, full + ["--fa", "all", "--super-chunk", "8"]),
        ("R3 оба (конфликт)", {"STRATA_Q36_SUPER_CHUNK": "4"}, full + ["--fa", "all", "--super-chunk", "8"]),
        ("R4 дефолт", {}, full),
        ("R5 битое имя env", {"STRATA_Q36_SUPERCHUNK": "8", "STRATA_Q36_FA_LAYERX": "all"}, full),
        # Саботажи - с битой моделью: строка вывода печатается ДО загрузки gguf,
        # прогон завершается за секунды и коды возврата различимы (serve=1, одиночно=2).
        ("R6 флаг вне движка в serve", {}, ["--model", BOGUS, "--serve", "--no-such-knob", "7"]),
        ("R7 флаг вне движка одиночно", {}, ["--model", BOGUS, "--no-such-knob", "7"]),
    ]


def checks(results: dict[str, dict]) -> list[tuple[str, bool, str]]:
    def has(name, needle):
        return name in results and needle in results[name]["stderr"]

    def have(*names):
        return all(n in results for n in names)

    out: list[tuple[str, bool, str]] = []
    full_rc = {n: results[n]["rc"] for n in results if n.startswith(("R1", "R2", "R3", "R4", "R5"))}
    out.append(("полные прогоны R1..R5 завершились rc=0", all(v == 0 for v in full_rc.values()), full_rc))
    if have("R1 env"):
        out.append(("R1: баннер с env-источником", has("R1 env", "knob --super-chunk = 8 from env") and
                    has("R1 env", "knob --fa = -2 from env"), results["R1 env"]["rc"]))
    if have("R2 cli"):
        out.append(("R2: баннер с cli-источником", has("R2 cli", "knob --super-chunk = 8 from cli") and
                    has("R2 cli", "knob --fa = -2 from cli"), results["R2 cli"]["rc"]))
    if have("R3 оба (конфликт)"):
        out.append(("R3: конфликт — флаг побеждает и это сказано",
                    has("R3 оба (конфликт)", "--super-chunk is given, STRATA_Q36_SUPER_CHUNK=4 is ignored") and
                    has("R3 оба (конфликт)", "knob --super-chunk = 8 from cli"), results["R3 оба (конфликт)"]["rc"]))
    if have("R4 дефолт"):
        out.append(("R4: дефолты — строка defaults held", has("R4 дефолт", "knobs: defaults held"),
                    results["R4 дефолт"]["rc"]))
    if have("R5 битое имя env"):
        out.append(("R5 саботаж: битое имя env не рычаг, defaults held",
                    has("R5 битое имя env", "knobs: defaults held") and
                    not has("R5 битое имя env", "knob --super-chunk"), results["R5 битое имя env"]["rc"]))
    if have("R1 env", "R2 cli", "R3 оба (конфликт)"):
        g1, g2, g3 = (results[n]["gen_line"] for n in ("R1 env", "R2 cli", "R3 оба (конфликт)"))
        out.append(("биты R1 == R2 == R3 (один эффект тремя носителями)", bool(g1) and g1 == g2 == g3, g1[:60]))
    if have("R4 дефолт", "R5 битое имя env"):
        g4, g5 = (results[n]["gen_line"] for n in ("R4 дефолт", "R5 битое имя env"))
        out.append(("биты R4 == R5 (оба по умолчанию)", bool(g4) and g4 == g5, g4[:60]))
    if have("R1 env", "R4 дефолт"):
        out.append(("биты R1 != R4 (рычаг действительно меняет эффект)",
                    results["R1 env"]["gen_line"] != results["R4 дефолт"]["gen_line"], "различие"))
    if have("R6 флаг вне движка в serve"):
        out.append(("R6 саботаж: serve-флаг вне движка — ignoring, не usage",
                    has("R6 флаг вне движка в serve", "ignoring --no-such-knob 7 (not an option of this engine)") and
                    not has("R6 флаг вне движка в serve", "usage: strata-q36") and
                    results["R6 флаг вне движка в serve"]["rc"] == 1, results["R6 флаг вне движка в serve"]["rc"]))
    if have("R7 флаг вне движка одиночно"):
        out.append(("R7 саботаж: тот же флаг одиночно — usage и rc=2",
                    has("R7 флаг вне движка одиночно", "usage: strata-q36") and
                    not has("R7 флаг вне движка одиночно", "ignoring") and
                    results["R7 флаг вне движка одиночно"]["rc"] == 2,
                    results["R7 флаг вне движка одиночно"]["rc"]))
    if have("R5 битое имя env", "R6 флаг вне движка в serve", "R7 флаг вне движка одиночно"):
        out.append(("саботаж R5 vs R6 vs R7 различимы (три разных сигнала)",
                    results["R5 битое имя env"]["rc"] == 0 and results["R6 флаг вне движка в serve"]["rc"] == 1 and
                    results["R7 флаг вне движка одиночно"]["rc"] == 2, "0 / 1 / 2"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--out", default=r"E:\tmp\knob5-carriers.json")
    ap.add_argument("--only", default="",
                    help="повторить только кейсы с такими началами имён (через запятую); "
                         "проверки по отсутствующим кейсам пропускаются")
    a = ap.parse_args()
    exe = a.exe
    if not pathlib.Path(exe).is_file():
        print(f"нет бинарника: {exe}", file=sys.stderr)
        return 2
    wanted = [s.strip() for s in a.only.split(",") if s.strip()]
    toks = prompt_ids()
    results: dict[str, dict] = {}
    for name, env_extra, args in cases(toks):
        if wanted and not any(name.startswith(w) for w in wanted):
            continue
        label = "полный прогон" if "--tokens" in args else "короткий"
        print(f"-> {name} ({label}, env={len(env_extra)}, args={len(args)})", flush=True)
        results[name] = run(exe, args, env_extra)
        print(f"   rc={results[name]['rc']} за {results[name]['secs']} с, gen={results[name]['gen_line'][:48] or '—'}",
              flush=True)
        for l in results[name]["timings"]:
            print(f"   | {l}", flush=True)
    verdict = checks(results)
    print("\n== приёмка ==")
    fails = 0
    for label, ok, detail in verdict:
        print(f"  {'OK  ' if ok else 'FAIL'} {label}  [{detail}]")
        fails += 0 if ok else 1
    pathlib.Path(a.out).write_text(json.dumps({"exe": exe, "results": results,
                                               "verdict": [{"check": c, "ok": ok, "detail": str(d)}
                                                           for c, ok, d in verdict],
                                               "fails": fails}, ensure_ascii=False, indent=1),
                                   encoding="utf-8", newline="\r\n")
    print(f"\nпровалено проверок: {fails}; машинный вид: {a.out}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
