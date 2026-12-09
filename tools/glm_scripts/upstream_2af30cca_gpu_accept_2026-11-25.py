#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import subprocess
import time

import psutil

SCRIPTS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")
REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
PYTHON = REPO / "terminal/.venv/Scripts/python.exe"
MODEL = pathlib.Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")
BASELINE_EXE = pathlib.Path(r"F:/tmp/upstream-merge-prep-build/strata-q36.exe")
CANDIDATE_EXE = pathlib.Path(r"F:/tmp/upstream-2af30cca-build/strata-q36.exe")
BASELINE_ROOT = REPO / "terminal"
CANDIDATE_ROOT = pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca-candidate/terminal")


def barrier() -> dict[str, object]:
    deadline = time.time() + 300
    busy = [p for p in psutil.process_iter(["name"]) if p.info["name"] in {"strata.exe", "strata-q36.exe"}]
    while busy and time.time() < deadline:
        time.sleep(3)
        busy = [p for p in psutil.process_iter(["name"]) if p.info["name"] in {"strata.exe", "strata-q36.exe"}]
    if busy:
        raise RuntimeError("strata-процесс не завершился за 300 s; чужой прогон не прерываю")
    out = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True, encoding="utf-8")
    used = int(re.search(r"\d+", out).group())
    free = psutil.virtual_memory().available / (1 << 30)
    deadline = time.time() + 300
    while (used >= 50 or free < 20) and time.time() < deadline:
        time.sleep(3)
        out = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True, encoding="utf-8")
        used = int(re.search(r"\d+", out).group())
        free = psutil.virtual_memory().available / (1 << 30)
    if used >= 50 or free < 20:
        raise RuntimeError("RAM/VRAM barrier not met")
    return {"vramUsedMiB": used, "ramAvailableGiB": round(free, 2)}


def run(name: str, argv: list[str], cwd: pathlib.Path, session: pathlib.Path) -> dict[str, object]:
    started = time.time()
    env = dict(os.environ)
    env["PATH"] = r"F:\CUDA\cuda-13.3\bin;" + env.get("PATH", "")
    result = subprocess.run(argv, cwd=cwd, env=env, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=7200)
    log = session / f"{name}.log"
    log.write_text(result.stdout + result.stderr, encoding="utf-8", errors="replace")
    return {"name": name, "argv": argv, "rc": result.returncode, "seconds": round(time.time() - started, 2), "log": str(log)}


def smoke(session: pathlib.Path, port: int) -> list[dict[str, object]]:
    rows = []
    for name, exe, root, chars, tokens, graph in [
        ("candidate-32k", CANDIDATE_EXE, CANDIDATE_ROOT, 30000, 64, True),
        ("candidate-32k-eager", CANDIDATE_EXE, CANDIDATE_ROOT, 16000, 32, False),
    ]:
        barrier()
        argv = [str(PYTHON), "-X", "utf8", str(SCRIPTS / "run_one_160k_2026-11-20.py"), "--exe", str(exe), "--model", str(MODEL), "--port", str(port), "--ctx", "32768", "--chars", str(chars), "--super", "8", "--att", "256", "--reserve", "512", "--mtp", "0", "--prefill", "2048", "--kv-type", "q4_0", "--max-tokens", str(tokens), "--fa", "-2", "--fa-tile", "4", "--server-root", str(root), "--log", str(session / f"{name}-engine.log")]
        if graph:
            argv.append("--graph")
        rows.append(run(name, argv, REPO, session))
    return rows


def full(session: pathlib.Path, port: int) -> list[dict[str, object]]:
    rows = []
    for name, exe, root in [("baseline", BASELINE_EXE, BASELINE_ROOT), ("candidate", CANDIDATE_EXE, CANDIDATE_ROOT)]:
        barrier()
        target = session / f"{name}-full"
        argv = [str(PYTHON), "-X", "utf8", str(SCRIPTS / "integration_combo_2026-11-24.py"), "--exe", str(exe), "--model", str(MODEL), "--port", str(port), "--session", str(target), "--server-root", str(root), "--variants", "fa", "--windows", "160k,200k"]
        rows.append(run(f"{name}-full", argv, REPO, session))
    return rows


def repeat200k_reverse(session: pathlib.Path, port: int) -> list[dict[str, object]]:
    rows = []
    for name, exe, root in [("candidate", CANDIDATE_EXE, CANDIDATE_ROOT), ("baseline", BASELINE_EXE, BASELINE_ROOT)]:
        barrier()
        target = session / f"{name}-200k-repeat2"
        argv = [str(PYTHON), "-X", "utf8", str(SCRIPTS / "integration_combo_2026-11-24.py"), "--exe", str(exe), "--model", str(MODEL), "--port", str(port), "--session", str(target), "--server-root", str(root), "--variants", "fa", "--windows", "200k"]
        rows.append(run(f"{name}-200k-repeat2", argv, REPO, session))
    return rows


def quality(session: pathlib.Path) -> list[dict[str, object]]:
    barrier()
    argv = [str(PYTHON), "-X", "utf8", str(SCRIPTS / "kv_quality_2026-11-24.py"), "--run", "--exe", str(CANDIDATE_EXE), "--model", str(MODEL), "--kv", "q4_0", "--fdec", "0", "--out", str(session / "kv-quality")]
    return [run("kv-quality", argv, REPO, session)]


def quality_general(session: pathlib.Path) -> list[dict[str, object]]:
    barrier()
    argv = [str(PYTHON), "-X", "utf8", str(SCRIPTS / "hard_suite_2026-11-22.py"), "--model", "kat-iq4xs", "--profile", "general", "--exe", str(CANDIDATE_EXE), "--port", "8186", "--ctx", "32768", "--tag", "upstream-2af30cca", "--out", str(session / "quality-general-32k"), "--server-root", str(CANDIDATE_ROOT)]
    return [run("quality-general-32k", argv, REPO, session)]


def resources(session: pathlib.Path) -> list[dict[str, object]]:
    barrier()
    argv = [str(PYTHON), "-X", "utf8", str(SCRIPTS / "upstream_2af30cca_resource_accept_2026-11-25.py")]
    return [run("resources-32k", argv, REPO, session)]


def mtp_route(session: pathlib.Path) -> list[dict[str, object]]:
    rows = []
    for name, exe, root in [("baseline", BASELINE_EXE, BASELINE_ROOT), ("candidate", CANDIDATE_EXE, CANDIDATE_ROOT)]:
        barrier()
        argv = [str(PYTHON), "-X", "utf8", str(SCRIPTS / "run_one_160k_2026-11-20.py"), "--exe", str(exe), "--model", str(MODEL), "--port", "8186", "--ctx", "32768", "--chars", "80000", "--master", "E:/tmp/master.txt", "--super", "8", "--att", "256", "--reserve", "512", "--mtp", "2", "--prefill", "2048", "--kv-type", "q4_0", "--max-tokens", "64", "--fa", "-2", "--fa-tile", "4", "--server-root", str(root), "--log", str(session / f"{name}-mtp2-route-engine.log"), "--graph", "--no-thinking"]
        rows.append(run(f"{name}-mtp2-route", argv, REPO, session))
    return rows


def mtp(session: pathlib.Path) -> list[dict[str, object]]:
    barrier()
    argv = [str(PYTHON), "-X", "utf8", str(SCRIPTS / "mtp_accept.py"), "--exe-base", str(BASELINE_EXE), "--exe-test", str(CANDIDATE_EXE), "--n", "64", "--tokens", "4096", "--mtp", "2", "--out", str(session / "mtp-accept")]
    return [run("mtp-accept", argv, REPO, session)]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["smoke", "full", "repeat200k-reverse", "quality", "quality-general", "resources", "mtp-route", "mtp", "all"], default="all")
    parser.add_argument("--session", type=pathlib.Path, default=pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca/gpu-acceptance"))
    parser.add_argument("--port", type=int, default=8186)
    args = parser.parse_args()
    args.session.mkdir(parents=True, exist_ok=True)
    rows = []
    if args.mode in {"smoke", "all"}:
        rows += smoke(args.session, args.port)
    if args.mode in {"full", "all"}:
        rows += full(args.session, args.port)
    if args.mode == "repeat200k-reverse":
        rows += repeat200k_reverse(args.session, args.port)
    if args.mode in {"quality", "all"}:
        rows += quality(args.session)
    if args.mode in {"quality-general", "all"}:
        rows += quality_general(args.session)
    if args.mode in {"resources", "all"}:
        rows += resources(args.session)
    if args.mode in {"mtp-route", "all"}:
        rows += mtp_route(args.session)
    if args.mode == "mtp":
        rows += mtp(args.session)
    report = {"ok": all(row["rc"] == 0 for row in rows), "mode": args.mode, "runs": rows}
    (args.session / f"summary-{args.mode}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "runs": len(rows)}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
