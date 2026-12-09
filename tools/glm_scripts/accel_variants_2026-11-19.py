#!/usr/bin/env python
"""accel_variants_2026-11-19.py - one-point A/B of the acceleration knobs on the 160k cell.

Variants (env):
  base       : STRATA_Q36_SUPER_CHUNK=8
  super16    : SUPER_CHUNK=16
  nt256      : PF_FUSED_NT=256
  ws         : PF_FUSED_WS=1
  tile128    : PF_FUSED_TILE=128
  att128     : --att-mb 128
  all        : super16 + nt256 + ws
Each variant: one serve, one 139k-token prompt, 128 tokens generated; pp/tg from the engine's own line.
The stand gate: refuses while port 8186 is listening (a running point) and refuses G: models.
Exit: 0 done; 1 setup; 2 no successful variant; 3 stand busy.
"""
import argparse
import json
import pathlib
import subprocess
import sys
import time

LEADER = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/model_leaderboard_2026-11-19.py")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-19_session/accel-variants")
MODEL = r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
MASTER = pathlib.Path(r"E:\tmp\master.txt")

VARIANTS = {
    "base":    {"env": {}, "att": 256},
    "super16": {"env": {"STRATA_Q36_SUPER_CHUNK": "16"}, "att": 256},
    "nt256":   {"env": {"STRATA_PF_FUSED_NT": "256"}, "att": 256},
    "ws":      {"env": {"STRATA_PF_FUSED_WS": "1"}, "att": 256},
    "tile128": {"env": {"STRATA_PF_FUSED_TILE": "128"}, "att": 256},
    "att128":  {"env": {}, "att": 128},
    "all":     {"env": {"STRATA_Q36_SUPER_CHUNK": "16", "STRATA_PF_FUSED_NT": "256", "STRATA_PF_FUSED_WS": "1"}, "att": 256},
}


def load_leader():
    import importlib.util
    spec = importlib.util.spec_from_file_location("leader", str(LEADER))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def busy() -> bool:
    r = subprocess.run(["netstat", "-ano"], capture_output=True, text=True)
    return any(":8186" in ln and "LISTENING" in ln for ln in r.stdout.splitlines())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=r"F:\tmp\accel-all\strata-q36.exe")
    ap.add_argument("--variants", nargs="*", default=["base", "super16", "nt256", "ws", "tile128", "all"])
    ap.add_argument("--port", type=int, default=8193)
    ap.add_argument("--chars", type=int, default=440000)
    ap.add_argument("--tokens", type=int, default=128)
    ap.add_argument("--tag", default=time.strftime("%H%M"))
    a = ap.parse_args()
    if busy():
        print("STAND BUSY: port 8186 is listening - refuse (a point is running)")
        return 3
    if not pathlib.Path(a.exe).is_file():
        print(f"нет exe: {a.exe}"); return 1
    if not MASTER.is_file():
        print(f"нет master: {MASTER}"); return 1
    L = load_leader()
    OUT.mkdir(parents=True, exist_ok=True)
    model = MODEL
    if model.upper().startswith("G:"):
        print("G: model — refuse"); return 1
    prompt = MASTER.read_text(encoding="utf-8", errors="replace")[: a.chars]
    rows = []
    for v in a.variants:
        spec = VARIANTS.get(v)
        if not spec:
            print(f"unknown variant {v}"); continue
        log = OUT / f"{a.tag}-{v}.log"
        print(f"== {v} ==", flush=True)
        # the engine's own serve line takes --att-mb; the rest goes through env
        class A:  # tiny shim for L.run_serve's signature
            pass
        proc = None
        try:
            args = [str(a.exe), "--serve", "--native", model, "--max-context", "163840", "--chunk", "128",
                    "--batch", "1", "--no-graph", "--prefill", "2048", "--mtp", "0", "--draft-vocab", "8192",
                    "--kv-type", "q4_0", "--vram-reserve-mib", "512", "--att-mb", str(spec["att"])]
            import os, importlib.util
            lp = pathlib.Path(__file__).with_name("serve_launcher_2026-11-19.py")
            lspec = importlib.util.spec_from_file_location("serve_launcher", str(lp))
            lmod = importlib.util.module_from_spec(lspec)
            lspec.loader.exec_module(lmod)
            env = {"STRATA_Q36_FA_LAYER": "all", **spec["env"]}
            t0 = time.time()
            proc = lmod.start(a.exe, model, a.port, log, env_extra=env, att_mb=spec["att"], ctx=163840)
            ok = L.wait_health(a.port, proc, timeout_s=600)
            if not ok:
                rows.append({"variant": v, "rc": 2, "error": "serve не поднялся"}); continue
            L.ask(a.port, prompt, a.tokens, 3600)
            sp = L.parse_speed(log)
            rec = {"variant": v, "rc": 0, "pp": sp.get("pp"), "tg": sp.get("tg"),
                   "note": f"{time.time() - t0:.0f} s", "log": str(log)}
            rows.append(rec)
            print(json.dumps(rec, ensure_ascii=False), flush=True)
            (OUT / f"{a.tag}-raw.jsonl").open("a", encoding="utf-8").write(json.dumps(rec, ensure_ascii=False) + "\n")
        finally:
            if proc is not None:
                L.stop(proc)
    ok = [r for r in rows if r.get("rc") == 0 and r.get("pp")]
    if not ok:
        print("ни один вариант не измерен"); return 2
    base = next((r for r in ok if r["variant"] == "base"), None)
    lines = ["| вариант | pp | tg | к base |", "|---|---:|---:|---:|"]
    for r in ok:
        rel = f"{r['pp'] / base['pp']:.3f}" if base and base.get("pp") else "-"
        lines.append(f"| {r['variant']} | {r['pp']} | {r['tg']} | {rel} |")
    out = OUT / f"{a.tag}-report.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines)); print(f"report: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
