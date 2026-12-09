from pathlib import Path
import argparse
import json
import os
import random
import subprocess
import time

EXE = Path(r"F:/tmp/q35-route-selector-build/strata-q36.exe")
MODEL = Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")
PROMPTS = Path(r"E:/tmp/workflow-q35-route-selector-candidate/terminal/tools/qwen35/parity_prompts.ids")
OUT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/mtp-cli-repro")
PYTHON = Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")


def ids_for(kind: str, count: int) -> list[int]:
    if kind == "random":
        rng = random.Random(20261106)
        return [rng.randrange(100, 200000) for _ in range(count)]
    base = [int(x) for x in PROMPTS.read_text(encoding="utf-8").splitlines()[0].split(",") if x]
    return [base[i % len(base)] for i in range(count)]


def run(kind: str, count: int) -> dict[str, object]:
    name = f"{kind}-{count}"
    ids = ids_for(kind, count)
    cmd = [str(EXE), "--native", str(MODEL), "--max-context", "4096", "--chunk", "128", "--batch", "1",
           "--no-graph", "--prefill", "2048", "--att-mb", "64", "--vram-reserve-mib", "512", "--mtp", "2",
           "--kv-type", "q4_0", "--tokens", ",".join(map(str, ids)), "--n", "64"]
    env = dict(os.environ)
    env["PATH"] = r"F:\CUDA\cuda-13.3\bin;" + env.get("PATH", "")
    started = time.time()
    result = subprocess.run(cmd, cwd=EXE.parent, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    log = OUT / f"{name}.log"
    log.write_text(result.stdout + result.stderr, encoding="utf-8", errors="replace")
    return {"name": name, "rc": result.returncode, "seconds": round(time.time() - started, 2), "log": str(log), "stderrTail": result.stderr[-600:], "stdoutTail": result.stdout[-600:]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=["random", "valid", "both"], default="both")
    ap.add_argument("--counts", default="64,4096")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    kinds = ("random", "valid") if args.kind == "both" else (args.kind,)
    counts = tuple(int(value) for value in args.counts.split(","))
    rows = [run(kind, count) for kind in kinds for count in counts]
    report = {"ok": all(row["rc"] == 0 for row in rows), "rows": rows}
    (OUT / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "rows": [(row["name"], row["rc"], row["seconds"]) for row in rows]}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
