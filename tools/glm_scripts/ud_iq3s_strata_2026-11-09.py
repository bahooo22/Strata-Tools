r"""UD-IQ3_S в Страте: профили, smoke, сетка по окнам и иглы против общей модели HauhauCS IQ4_XS.

    python ud_iq3s_strata_2026-11-09.py --check       # только префлайт: exe, GGUF, профили, эталон
    python ud_iq3s_strata_2026-11-09.py --build       # worktree рабочей копии + сборка strata-q36
    python ud_iq3s_strata_2026-11-09.py --profiles    # пишет профили strata-<slug>-<okno>.json
    python ud_iq3s_strata_2026-11-09.py --smoke       # один короткий запрос на каждый файл
    python ud_iq3s_strata_2026-11-09.py --run         # сетка 64k..160k + иглы 96k/128k

Почему нужна сборка: в UD-IQ3_S квант gate/up — Q2_K (type 10), а в heretic Q4_K_M down-эксперты
— Q4_K (type 12); в main-списки STRATA_GU_FMTS/STRATA_D_FMTS оба числа вносились отдельными
коммитами. Рабочая копия Strata-3060Ti\engine-all (ветка all-build-2026-11-09) = main dbc484a2 + оба
коммита, и префлайт меряет это по факту в дереве (X(10) в GU и X(12) в D), а не по имени ветки:
основное дерево Strata-3060Ti\engine и чужая работа не трогаются.

Эталон — общая модель того же размера HauhauCS IQ4_XS, а не KAT: KAT-Coder кодовая, сравнивать с
ней иглы UD (общая) нечестно. Точки HauhauCS в Страте НЕ переснимаются: их берут из первичников
glm/2026-11-08_session (grid-hauhaucsiq4xs-*.jsonl), и там есть 64k/96k/160k. Где точки нет — в
сводке будет «нет точки», а не выдуманное число.

Профили выводятся из эталонного шаблона того же окна (hauhaucs-iq4xs, а где его нет — kat-iq4xs):
меняются только путь модели, exe, cwd, lib_dirs, model_name и log; chunk/batch/prefill/mtp/kv/
reserve/att-mb/port/гейты остаются как у эталона, иначе pp и tg станут несопоставимы.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import pathlib
import subprocess
import sys

STRATA = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
HARNESS = STRATA / "harness"
CONFIG = HARNESS / "config"
WT = STRATA / "engine-all"
# 10.11: консолидированный main (ac346145 + 60b3aca9) собран в engine/build-q3 с правкой Q2_K-MMQ;
# прогоны меряют ИМЕННО его, а не старый engine-all/build (перенесённый кэш компилировал E:/tmp).
BUILDQ3 = STRATA / "engine" / "build-q3"
MAIN = STRATA / "engine"
EXE = BUILDQ3 / "strata-q36.exe"
LLAMA_GGML = STRATA / "llama.cpp"
VENV_PY = STRATA / "engine" / ".venv" / "Scripts" / "python.exe"
CMAKE = STRATA / "engine" / ".venv" / "Lib" / "site-packages" / "cmake" / "data" / "bin" / "cmake.exe"
VS_DIR = r"F:\Program Files\Microsoft Visual Studio\18\Professional"
CUDA_DIR = r"F:\CUDA\cuda-13.3"
BRANCH = "all-build-2026-11-09"
UD = r"D:\Strata\models\Qwen3.6-35B-A3B-UD-IQ3_S.gguf"
HERETIC = r"D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf"
# slug -> путь GGUF; шаблоны по приоритету: профиль эталонной общей модели того же окна, а где
# его нет — kat-профиль. Шаблон даёт chunk/batch/mtp/kv/reserve эталона, чтобы pp/tg остались
# сопоставимы; меняется только модель, exe, cwd, lib_dirs, model_name и log
MODELS = {"ud-iq3s": UD, "heretic-q4km": HERETIC}
TEMPLATES = ("strata-hauhaucs-iq4xs", "strata-kat-iq4xs")
KERNELS = MAIN / "src" / "kernels" / "cuda" / "iq_kernels.cu"
MMQ = MAIN / "src" / "prefill" / "moe_mmq.cu"
GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SESSION = GLM / f"{dt.date.today():%Y-%m-%d}_session"
PREV = GLM / "2026-11-08_session"
WINDOWS = ["64k", "80k", "96k", "128k", "160k"]
NEEDLE = {"96k": 78000, "128k": 117000}
GRID = HARNESS / "scripts" / "grid_run.py"
LIVE = HARNESS / "scripts" / "live_strata.py"
NEEDLE_RUN = GLM / "scripts" / "needle_run.py"


def sh(cmd: list[str], cwd: pathlib.Path | None = None, echo: bool = True) -> int:
    if echo:
        print(" ".join(str(c) for c in cmd), flush=True)
    return subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None).returncode


def profiles(slug: str, needed: list[str]) -> list[str]:
    return [f"strata-{slug}-{w}" for w in needed]


def write_profiles() -> int:
    rc = 0
    for slug, model in MODELS.items():
        if not pathlib.Path(model).exists():
            print(f"[FAIL] нет файла модели {model}")
            rc = 1
            continue
        for w in WINDOWS:
            dst = CONFIG / f"strata-{slug}-{w}.json"
            # База — УЖЕ существующий профиль этой модели и окна, а не шаблон: в нём живут
            # подобранные tokenizer, port, гейты RAM/VRAM и args. Шаблон — только когда своего
            # профиля ещё нет (иначе перегенерация молча сносит тюнинг соседней модели).
            if dst.exists():
                src, base = dst, "свой профиль"
            else:
                src = next((CONFIG / f"{t}-{w}.json" for t in TEMPLATES
                            if (CONFIG / f"{t}-{w}.json").exists()), None)
                base = f"шаблон {src.stem}" if src else None
                if not src:
                    print(f"[FAIL] нет шаблона ни одного из {TEMPLATES} для окна {w}")
                    rc = 1
                    continue
            cfg = json.loads(src.read_text(encoding="utf-8"))
            args = cfg["args"]
            args[args.index("--native") + 1] = model
            cfg["exe"] = str(EXE)
            cfg["cwd"] = str(STRATA / "engine")
            cfg["lib_dirs"] = [str(BUILDQ3), CUDA_DIR + r"\bin"]
            cfg["model_name"] = f"{slug}-{w}"
            if src != dst:
                cfg["log"] = str(HARNESS / "logs" / f"strata-{slug}-{w}.log")
            dst.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"[OK] {dst.name}: база={base} port={cfg['port']} tok={cfg['tokenizer']} "
                  f"mtp={args[args.index('--mtp') + 1]} "
                  f"reserve={args[args.index('--vram-reserve-mib') + 1]} MiB")
    return rc


def check() -> int:
    """Префлайт меряет факт в дереве: fmt 10 в GU и fmt 12 в D, Q2_K в MMQ-маршруте, exe, модели, профили."""
    import re
    print("=== префлайт ===")
    rc = 0
    for slug, model in MODELS.items():
        have = pathlib.Path(model).exists()
        print(f"GGUF {slug}: {'есть' if have else 'НЕТ'} - {model}")
        rc |= 0 if have else 1
    head = subprocess.run(["git", "-C", str(MAIN), "log", "--oneline", "-3"],
                          capture_output=True, text=True).stdout.strip()
    print(f"дерево {MAIN} (main):\n{head or 'НЕТ ДЕРЕВА'}")
    rc |= 0 if head else 1
    k = KERNELS.read_text(encoding="utf-8", errors="replace") if KERNELS.exists() else ""

    def fmts(name: str) -> set:
        m = re.search(r"#define\s+" + name + r"\([^)]*\)\s*(X\([^\n]*)", k)
        return {int(x) for x in re.findall(r"X\((\d+)\)", m.group(1))} if m else set()

    for want, name in ((10, "STRATA_GU_FMTS"), (12, "STRATA_D_FMTS")):
        got = fmts(name)
        ok = want in got
        print(f"fmt {want} в {name}: {'есть' if ok else 'НЕТ'} ({len(got)} fmt)")
        rc |= 0 if ok else 1
    # фикс 10.11: Q2_K в whiteliste supported() + обе ветки Context::run + dq_q2_k. Без него
    # глобальный И в q36_engine выключает MMQ на всех 41 слое и q3 идёт через native-dq.
    m = MMQ.read_text(encoding="utf-8", errors="replace") if MMQ.exists() else ""
    n_q2k = m.count("GGML_TYPE_Q2_K")
    print(f"GGML_TYPE_Q2_K в moe_mmq.cu: {n_q2k} упом."
          f"{'' if n_q2k >= 3 else ' - НЕТ фиксированного маршрута'}")
    rc |= 0 if n_q2k >= 3 else 1
    print(f"dq_q2_k в iq_kernels.cu: {'есть' if 'dq_q2_k' in k else 'НЕТ'}")
    rc |= 0 if "dq_q2_k" in k else 1
    fresh = EXE.exists() and KERNELS.exists() and EXE.stat().st_mtime > KERNELS.stat().st_mtime
    print(f"exe новее источников: {'да' if fresh else 'НЕТ - пересобрать'}")
    rc |= 0 if fresh else 1
    print(f"exe {EXE.name}: {'есть' if EXE.exists() else 'нет - нужен --build'}")
    rc |= 0 if EXE.exists() else 1
    names = [p for slug in MODELS for p in profiles(slug, WINDOWS)]
    have = sum(1 for n in names if (CONFIG / f"{n}.json").exists())
    print(f"профилей: {have}/{len(names)}" + ("" if have == len(names) else " - нужен --profiles"))
    ref = sorted(PREV.glob("grid-*.jsonl"))
    print(f"первичников Страты 08.11 для эталона: {len(ref)} в {PREV.name}")
    return rc


def build() -> int:
    if not WT.exists():
        print(f"=== worktree {WT} из {BRANCH} ===", flush=True)
        if sh(["git", "-C", str(STRATA / "engine"), "worktree", "add", str(WT), BRANCH]):
            return 1
    head = subprocess.run(["git", "-C", str(WT), "log", "--oneline", "-1"], capture_output=True, text=True)
    print("head worktree:", head.stdout.strip(), flush=True)
    if not head.stdout.strip():
        print(f"[FAIL] {WT} не git-дерево ({BRANCH}) — сборка была бы не из той копии")
        return 1
    bat = SESSION / f"build-q4kdown-{dt.date.today():%Y-%m-%d}.bat"
    bat.write_text(
        "@echo off\r\n"
        f'call "{VS_DIR}\\VC\\Auxiliary\\Build\\vcvars64.bat" || exit /b 1\r\n'
        f'set "PATH={CUDA_DIR}\\bin;{STRATA}\\engine\\.venv\\Scripts;%PATH%"\r\n'
        f'"{CMAKE}" -S "{WT}" -B "{WT}\\build" -G Ninja -DCMAKE_BUILD_TYPE=Release '
        f'-DSTRATA_ENABLE_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=86 '
        f'-DCMAKE_CUDA_COMPILER={CUDA_DIR}\\bin\\nvcc.exe '
        f'-DSTRATA_BUILD_TESTS=OFF -DSTRATA_GGML_DIR="{LLAMA_GGML}" || exit /b 2\r\n'
        f'"{CMAKE}" --build "{WT}\\build" --target strata strata-q36 -j 4 || exit /b 3\r\n',
        encoding="ascii")
    print("=== сборка ветки ===", flush=True)
    return subprocess.run(["cmd", "/c", str(bat)]).returncode


def smoke() -> int:
    """По одному короткому запросу на файл: грузится ли квант, прежде чем гонять 5 окон."""
    rc = 0
    for slug in MODELS:
        cfg = f"strata-{slug}-64k"
        p = CONFIG / f"{cfg}.json"
        if not p.exists():
            print(f"[FAIL] нет профиля {cfg} — нужен --profiles")
            rc |= 1
            continue
        port = json.loads(p.read_text(encoding="utf-8"))["port"]
        print(f"=== smoke {cfg} port={port} ===", flush=True)
        rc |= sh([VENV_PY, LIVE, cfg, "2048", "4000", str(port)], cwd=HARNESS)
    return rc


def run_grid() -> int:
    rc = 0
    for slug in MODELS:
        print(f"=== сетка Страта {slug}, 64k..160k ===", flush=True)
        rc |= sh([VENV_PY, GRID, "--family", slug, "--windows", ",".join(WINDOWS), "--passes", "1"],
                 cwd=HARNESS)
    return rc


def run_needle() -> int:
    rc = 0
    for slug in MODELS:
        for w in ("96k", "128k"):
            cfg = f"strata-{slug}-{w}"
            port = json.loads((CONFIG / f"{cfg}.json").read_text(encoding="utf-8"))["port"]
            out = SESSION / f"needle-strata-{slug}-{w}-{dt.date.today():%Y-%m-%d}.jsonl"
            print(f"=== иглы Страта {slug} {w} ({NEEDLE[w]} токенов), port={port} ===", flush=True)
            rc |= sh([sys.executable, NEEDLE_RUN, "--cfg", cfg, "--tokens", str(NEEDLE[w]),
                      "--port", str(port), "--positions", "mid,end", "--runs", "2", "--out", str(out)])
    return rc


def reference() -> dict:
    """Эталон — общая HauhauCS IQ4_XS из первичников 08.11: окно -> pp/tg, и hit игл по токенам."""
    pp: dict[str, str] = {}
    hits: dict[str, str] = {}
    for f in glob.glob(str(PREV / "grid-*.jsonl")):
        if "ud" in pathlib.Path(f).name:
            continue
        for line in pathlib.Path(f).read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            src = r.get("src")
            if isinstance(src, str) and "hauhaucs" in r.get("cfg", "").lower():
                try:
                    d = json.loads(src)
                except json.JSONDecodeError:
                    continue
                if d.get("pp"):
                    pp[r["window"]] = f"{d.get('pp')} pp / {d.get('tg')} tg"
    for f in glob.glob(str(PREV / "*needle*.jsonl")) + glob.glob(str(PREV.parent / "*_session/*needle*hauhaucs*.jsonl")):
        tally: dict[str, list[int]] = {}
        for line in pathlib.Path(f).read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not r.get("position") or "hauhaucs" not in str(r.get("engine", "")).lower():
                continue
            t = tally.setdefault(str(r.get("tokens")), [0, 0])
            t[1] += 1
            t[0] += 1 if r.get("hit") else 0
        for tokens, (hit, total) in tally.items():
            hits[tokens] = f"{hit}/{total} из {pathlib.Path(f).name}"
    return {"pp": pp, "needle": hits}


def summarize() -> None:
    ref = reference()
    print("\n=== сводка: Страта против общей модели HauhauCS IQ4_XS ===")
    for slug in MODELS:
        files = sorted(glob.glob(str(SESSION / f"grid-{slug.replace('-', '')}-*.jsonl")))
        print(f"{slug}: журнал сетки {[pathlib.Path(f).name for f in files] or 'НЕ СОЗДАН'}")
        for f in files:
            for line in pathlib.Path(f).read_text(encoding="utf-8").splitlines():
                r = json.loads(line)
                if "rc" in r:
                    print(f"  {r['window']:>5} rc={r['rc']}")
                    continue
                src = r.get("src", "")
                if src.startswith("{"):
                    d = json.loads(src)
                    print(f"  {r['window']:>5} {slug}: {d.get('pp')} pp / {d.get('tg')} tg "
                          f"за {d.get('seconds')} c ({d.get('prompt_n')} ток) "
                          f"| hauhaucs={ref['pp'].get(r['window'], 'нет точки')}")
        for w in ("96k", "128k"):
            out = SESSION / f"needle-strata-{slug}-{w}-{dt.date.today():%Y-%m-%d}.jsonl"
            if not out.exists():
                print(f"  иглы {w}: журнал не создан")
                continue
            recs = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines() if x.strip()]
            hit = sum(1 for r in recs if r.get("hit"))
            print(f"  иглы {w} ({NEEDLE[w]} ток): {hit}/{len(recs)} "
                  f"| hauhaucs={ref['needle'].get(str(NEEDLE[w]), 'нет точки')}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--profiles", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--summarize", action="store_true")
    a = ap.parse_args()
    SESSION.mkdir(parents=True, exist_ok=True)
    rc = 0
    if a.check or not any((a.build, a.profiles, a.smoke, a.run, a.summarize)):
        rc |= check()
    if a.profiles:
        rc |= write_profiles()
    if a.build:
        rc |= build()
    if a.smoke:
        if not EXE.exists():
            print("[FAIL] exe рабочей копии не собран — smoke был бы отказом загрузчика, а не замером")
            return 1
        rc |= smoke()
    if a.run:
        lack = [n for slug in MODELS for n in profiles(slug, WINDOWS)
                if not (CONFIG / f"{n}.json").exists()]
        if not EXE.exists() or lack:
            print(f"[FAIL] нет exe или профилей ({len(lack)}) — прогон отменён, нужен --profiles")
            return 1
        rc |= run_grid()
        rc |= run_needle()
    if a.summarize or a.run:
        summarize()
    print(f"\n[done] rc={rc}", flush=True)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
