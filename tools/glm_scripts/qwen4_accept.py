#!/usr/bin/env python
"""accept_sync7f.py — приёмка кандидата 50ef0ecca: ctest parity + smoke ответов (q4lite/q36) против эталонов.

Запуск: python -X utf8 accept_sync7f.py --out DIR [--tests] [--smoke]
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
CUDA = pathlib.Path(r"F:/CUDA/cuda-13.3/bin")
CAND = pathlib.Path(r"G:/tmp/build-qwen4-reconcile")
BASE_Q4 = pathlib.Path(r"G:/tmp/build-q4lite-merge028/strata.exe")
BASE_Q36 = pathlib.Path(r"G:/tmp/build-sync3c/strata-q36.exe")

Q4_PROFILE = {
    "pack": r"D:/Strata/packs/qwen4-abiray-iq4",
    "trunk": r"D:/Strata/qwen4/trunk-abiray-iq4.gguf",
    "ple": r"D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf",
    "tokenizer": r"C:/Projects/Strata-3060Ti/tmp/qt4-tokenizer",
    "arch": "qwen4exp_q4_lite",
}
Q36 = {
    "trunk": r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf",
    "tokenizer": r"D:/Strata/packs/qwen36-iq4xs/tokenizer",
    "arch": "qwen35moe",
}
PROMPTS = [
    {"messages": [{"role": "user", "content": "Напиши функцию Python: сумма чисел Фибоначчи до n."}], "max_tokens": 256, "temperature": 0, "thinking": False},
    {"messages": [{"role": "user", "content": "Сколько будет 17*23? Ответь числом."}], "max_tokens": 64, "temperature": 0, "thinking": False},
    {"messages": [{"role": "user", "content": "Объясни одним предложением, что такое KV-кэш."}], "max_tokens": 128, "temperature": 0, "thinking": False},
]


def wait(port, secs=1500):
    t0 = time.time()
    while time.time() - t0 < secs:
        try:
            urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=3)
            return True
        except Exception:
            time.sleep(4)
    return False


def ask(port, body):
    req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1800) as r:
        j = json.load(r)
    m = (j.get("choices") or [{}])[0].get("message", {}) or {}
    return (m.get("content") or m.get("reasoning_content") or "")


def run_side(exe, kind, port, out, tag):
    prof = Q4_PROFILE if kind == "q4" else Q36
    if kind == "q4":
        args = ["--pack", prof["pack"], "--native", prof["trunk"], "--native-dense-gguf", prof["trunk"],
                "--ple-gguf", prof["ple"], "--expert-profile", r"C:/Projects/Strata-3060Ti/tmp/qwen4-profile.bin",
                "--expert-cache", "auto", "--spec", "2", "--prefill", "4096", "--ple-io", "direct",
                "--max-context", "32768", "--kv", "fp16"]
    else:
        args = ["--native", prof["trunk"], "--max-context", "32768", "--chunk", "128", "--batch", "1",
                "--prefill", "2048", "--mtp", "0"]
    cfg = {"exe": str(exe), "cwd": str(exe.parent), "args": args, "tokenizer": prof["tokenizer"],
           "model_name": tag, "arch": prof["arch"], "lib_dirs": [str(exe.parent), str(CUDA)],
           "log": str((pathlib.Path(out) / (tag + "-engine.log")).resolve()), "port": port, "lazy_load": False,
           "min_free_vram_mib": 0, "env": {"PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("accept-%s-%d.json" % (tag, port))
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, "PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}
    srv_log = open(pathlib.Path(out) / (tag + "-serve.log"), "wb")
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp),
                          "--port", str(port)], cwd=str(ROOT / "engine/terminal"), env=env,
                         stdout=srv_log, stderr=subprocess.STDOUT)
    outs = []
    try:
        if not wait(port):
            return {"tag": tag, "error": "serve did not start"}
        for i, b in enumerate(PROMPTS):
            try:
                outs.append(ask(port, b))
            except Exception as e:
                outs.append("ERR %s" % str(e)[:100])
    finally:
        p.terminate()
        try:
            p.wait(timeout=90)
        except Exception:
            p.kill()
    return {"tag": tag, "answers": outs}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--tests", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    res = {}

    if a.tests:
        r = subprocess.run(["ctest", "-R", "native_grouped_parity|iq_multi_parity|native_expert_down_ref|gemm_w16",
                            "--output-on-failure"], cwd=str(CAND), capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        (out / "ctest.log").write_text(r.stdout + r.stderr, encoding="utf-8")
        res["ctest"] = {"rc": r.returncode, "tail": (r.stdout or "").strip().splitlines()[-3:]}

    if a.smoke:
        for kind, cand_exe, base_exe in (("q4", CAND / "strata.exe", BASE_Q4),
                                         ("q36", CAND / "strata-q36.exe", BASE_Q36)):
            c = run_side(cand_exe, kind, 8311, out, "cand-" + kind)
            b = run_side(base_exe, kind, 8312, out, "base-" + kind)
            eq = c.get("answers") == b.get("answers")
            res["smoke-" + kind] = {"candidate": c, "baseline": b, "equal": eq}
            time.sleep(5)

    (out / "accept-sync7f.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: (v if not isinstance(v, dict) else {kk: vv for kk, vv in v.items() if kk in ("rc", "tail", "equal", "error")}) for k, v in res.items()}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
