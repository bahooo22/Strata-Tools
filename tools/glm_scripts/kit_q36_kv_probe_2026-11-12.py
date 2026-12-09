"""Пара прогонов: один и тот же набор флагов на двух бинарях комплекта, без 260k-промпта.

    python -X utf8 kit_q36_kv_probe_2026-11-12.py [--kits dist/gpu-infer-kit dist/gpu-infer-kit-kitall]

Зачем: живой smoke собранного комплекта (11.11 23:02) дал «a context of 98304 tokens does not fit:
conversation memory needs 4.37 GiB, only 2.22 GiB is free», тогда как 22:32 на прежнем комплекте
тот же набор флагов влезал («2.30 GiB of VRAM free») - флаги сверены посимвольно и совпали.
Прогон меряет не скорость, а accounting движка: сколько VRAM остаётся после модели и сколько
движок просит под диалоговую память. Ответ даёт «нужен ли 260k-промпт» до того, как под него
грузят GPU, и отличает регрессию сборки от чужого держателя памяти.
Коды: 0 оба комплекта дали сравнимые числа, 1 хоть один отказ или не разобран вывод, 2 нет входа.
"""
from __future__ import annotations

import argparse
import os
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
MODEL = pathlib.Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")
WINDOW = 98304
KV_TYPE = "q4_0"
FA_LAYER = "all"
SUPER_CHUNK = "8"
GPU_GATE_MIB = int(os.environ.get("STRATA_GPU_GATE_MIB", "300"))
ARGS = ["--native", str(MODEL), "--chunk", "128", "--batch", "1",
        "--no-graph", "--prefill", "2048", "--mtp", "0", "--draft-vocab", "8192",
        "--vram-reserve-mib", "512", "--att-mb", "256"]
# Строки accounting, которые печатает сам движок (проверено по kitlive-логам 11.11).
FREE_RE = re.compile(r"([0-9.]+) GiB of VRAM free")
NEEDS_RE = re.compile(r"needs ([0-9.]+) GiB and only ([0-9.]+) GiB is free")
ON_GPU_RE = re.compile(r"([0-9.]+) GiB on the GPU")


def parse_used(text: str) -> int | None:
    """MiB по выводу `nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader,nounits`.
    Пустой вывод - карта свободна (0), мусор - None, то есть «проверка не состоялась», а не «свободно»."""
    lines = [line for line in text.splitlines() if line.strip()]
    total = 0
    for line in lines:
        fields = [f.strip() for f in line.split(",")]
        if len(fields) != 2 or not fields[0].isdigit() or not fields[1].isdigit():
            return None
        total += int(fields[1])
    return total


def vram_used_mib() -> int | None:
    try:
        out = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory",
                              "--format=csv,noheader,nounits"],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    return parse_used(out.stdout)


def refuse_check(verdict: dict, cell: tuple, refuse: set) -> str | None:
    """Обвинение, если вердикт клетки не совпал со списком ожидаемых отказов; None - совпал.
    Пустой разбор здесь молчит намеренно: «вывод не разобран» засчитывается отдельно, и
    врать про него как про «стартовал» мера не вправе."""
    if not verdict:
        return None
    got = verdict.get("fits") is False
    want = cell in refuse
    if want and not got:
        return "должна отказывать, а стартовала: гейт пред-аллокации отключён"
    if got and not want:
        return "отказала, хотя в списке --refuse-ok её нет: непредвиденный отказ"
    return None


def kit_paths(kit: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    """(exe, каталог рядом с ним) для комплекта (bin/) и для голого дерева сборки."""
    for d in (kit / "bin", kit):
        if (d / "strata-q36.exe").is_file():
            return d / "strata-q36.exe", d
    return kit / "bin" / "strata-q36.exe", kit / "bin"


def run_one(kit: pathlib.Path, port: int, budget: int, window: int, kv: str, fa: str) -> tuple[dict, str]:
    exe, bindir = kit_paths(kit)
    env = dict(os.environ, PATH=str(bindir) + os.pathsep + os.environ["PATH"],
               STRATA_Q36_FA_LAYER=fa, STRATA_Q36_SUPER_CHUNK=SUPER_CHUNK)

    args = (ARGS[:2] + ["--max-context", str(window)] + ARGS[2:] + ["--kv-type", kv])
    proc = subprocess.Popen([str(exe), "--serve", "--port", str(port)] + args, cwd=str(kit), env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace")
    out, verdict = [], {}
    t0 = time.time()
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            out.append(line.rstrip())
            if (m := ON_GPU_RE.search(line)) and "after_model_gib" not in verdict:
                verdict["after_model_gib"] = float(m.group(1))
            if (m := FREE_RE.search(line)) and "vram_free_gib" not in verdict:
                verdict["vram_free_gib"] = float(m.group(1))
                verdict["fits"] = True
                break
            if (m := NEEDS_RE.search(line)) and "needs_gib" not in verdict:
                verdict.update(needs_gib=float(m.group(1)), free_after_model_gib=float(m.group(2)), fits=False)
                break
            if time.time() - t0 > budget:
                verdict["timeout"] = True
                break
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
    return verdict, "\n".join(out)


def main() -> int:
    global WINDOW, KV_TYPE, FA_LAYER
    ap = argparse.ArgumentParser()
    ap.add_argument("--kits", nargs="*", default=[str(ROOT / "dist" / "gpu-infer-kit"),
                                                  str(ROOT / "dist" / "gpu-infer-kit-kitall")])
    ap.add_argument("--grid", default="%d:%s:%s" % (WINDOW, KV_TYPE, FA_LAYER),
                    help="клетки окно:квант:fa через запятую. «Выключенный FA» - это -1: движок делает "
                         "atoi(STRATA_Q36_FA_LAYER), и off даёт 0, то есть FA на слое 0")
    ap.add_argument("--budget", type=int, default=240, help="секунд на загрузку одного движка")
    ap.add_argument("--refuse-ok", default="",
                    help="клетки, где отказ движка - ожидаемый вердикт (то же окно:квант:fa, что и в --grid); "
                         "отказ вне списка и отказ ИЗ СПИСКА, превратившийся в старт, - провал меры")
    ap.add_argument("--selftest", action="store_true", help="проверить разбор выхода и гейт занятости без GPU")
    a = ap.parse_args()
    if a.selftest:
        c = (98304, "q4_0", "-1")
        checks = [
            parse_used("1234, 2048\n5678, 512") == 2560,
            parse_used("") == 0,
            parse_used("nvidia-smi: command not found") is None,
            bool(NEEDS_RE.search("strata-q36: a context of 98304 tokens does not fit on this graphics "
                                 "card: its conversation memory needs 4.37 GiB and only 2.22 GiB is "
                                 "free after the model.")),
            bool(FREE_RE.search("2.30 GiB of VRAM free")),
            bool(ON_GPU_RE.search("18.51 GiB on the GPU")),
            # двусторонняя сверка отказов: обе стороны и «не судим пустой разбор»
            refuse_check({"fits": False}, c, {c}) is None,
            refuse_check({"fits": True}, c, {c}) is not None,
            refuse_check({"fits": False}, c, set()) is not None,
            refuse_check({}, c, {c}) is None,
            refuse_check({}, c, set()) is None,
        ]
        print("selftest: %s | проверок %d, из них зелёных %d"
              % ("ok" if all(checks) else "FAIL", len(checks), sum(checks)))
        return 0 if all(checks) else 1
    cells = []
    for item in a.grid.split(","):
        parts = item.split(":")
        w = int(parts[0])
        cells.append((w, parts[1] if len(parts) > 1 else KV_TYPE,
                      parts[2] if len(parts) > 2 else FA_LAYER))
    # Ожидаемые отказы задаются списком, а не угадываются по факту: без него намеренный контроль
    # fp32-клетки давал rc=1 при полностью верных числах (мера считала провалом любой fits=False).
    refuse = set()
    for item in a.refuse_ok.split(","):
        if not item.strip():
            continue
        parts = item.split(":")
        w = int(parts[0])
        refuse.add((w, parts[1] if len(parts) > 1 else KV_TYPE,
                    parts[2] if len(parts) > 2 else FA_LAYER))
    outside = refuse - {tuple(c) for c in cells}
    if outside:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в --refuse-ok клетки, которых нет в --grid: %s"
              % ",".join("%d:%s:%s" % c for c in sorted(outside)))
        return 2
    for kit in map(pathlib.Path, a.kits):
        if not kit_paths(kit)[0].is_file():
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет exe в %s (ни bin/, ни в корне)" % kit)
            return 2
    if not MODEL.is_file():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет модели %s" % MODEL)
        return 2
    # Occupancy - первый гейт: цифра needs, снятая с занятой карты, ничего не значит.
    used = vram_used_mib()
    if used is None:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: nvidia-smi не ответил или вывел неразобранный текст")
        return 2
    if used > GPU_GATE_MIB:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: карта занята чужим процессом (%d MiB > гейта %d MiB)" % (used, GPU_GATE_MIB))
        return 2
    print("vram gate: %d MiB занято (гейт %d)" % (used, GPU_GATE_MIB))

    bad = 0
    rows = []
    port = 8231
    for k in a.kits:
        kit = pathlib.Path(k)
        exe, bindir = kit_paths(kit)
        dll = bindir / "ggml-cuda.dll"
        print("=== %s (exe %d B, ggml-cuda.dll %d B) ==="
              % (kit.name, exe.stat().st_size, dll.stat().st_size if dll.is_file() else -1))
        for window, kv, fa in cells:
            verdict, raw = run_one(kit, port, a.budget, window, kv, fa)
            port += 1
            print("   клетка %d %s fa=%s -> %s" % (window, kv, fa, verdict or "{}"))
            for line in raw.splitlines():
                if re.search(r"GiB|does not fit|out of memory|kv|KV|type|fa|FA|att", line):
                    print("      | " + line[:190])
            if not verdict:
                print("   ПРОВАЛ МЕРЫ: движок не напечатал ни одной разбираемой строки за %d с" % a.budget)
                bad += 1
            rows.append((kit.name, window, kv, fa, verdict))
            blame = refuse_check(verdict, (window, kv, fa), refuse)
            if blame:
                print("   ПРОВАЛ МЕРЫ: клетка %d %s fa=%s - %s" % (window, kv, fa, blame))
                bad += 1
            elif verdict and verdict.get("fits") is False:
                print("   отказ ожидаемый (есть в --refuse-ok): %d %s fa=%s" % (window, kv, fa))

    print("=== свод ===")
    for name, w, q, f, v in rows:
        print("   %-22s %7d %-5s fa=%-4s %s" % (name, w, q, f, v or "{}"))
    # Линейность по окну и различие квантов - два independent способа понять, применяется ли q4_0.
    for name in dict.fromkeys(r[0] for r in rows):
        same_q = sorted({(w, v.get("needs_gib") or v.get("vram_free_gib"))
                         for n, w, q, f, v in rows if n == name and q == cells[0][1] and f == cells[0][2] and v})
        for (w1, a1), (w2, b1) in zip(same_q, same_q[1:]):
            if a1 and b1:
                print("   %s: %d->%.2f при %d->%.2f, отношение %.2f против %.2f по окну"
                      % (name, w1, a1, w2, b1, b1 / a1, w2 / w1))
    # Кванты при одинаковом окне и fa: если q4_0 и f16 дают одно число - квант не применён.
    by_cell = {}
    for name, w, q, f, v in rows:
        by_cell.setdefault((name, w, f), {})[q] = v.get("needs_gib") or v.get("vram_free_gib")
    for (name, w, f), kv_map in by_cell.items():
        vals = {q: x for q, x in kv_map.items() if x}
        if len(set(vals.values())) == 1 and len(vals) > 1:
            print("   ВНИМАНИЕ: %s окно %d fa=%s - кванты %s дают одинаковые %.2f GiB: квант не влияет на диалоговую память"
                  % (name, w, f, "/".join(vals), next(iter(vals.values()))))
    print("ПРОВАЛ: %d клетка(к) не совпали с ожидаемым вердиктом или не дали разбираемого вывода" % bad
          if bad else "ВСЕ КЛЕТКИ: числа сняты, отказы совпали со списком --refuse-ok")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
