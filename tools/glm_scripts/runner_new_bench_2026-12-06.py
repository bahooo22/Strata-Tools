#!/usr/bin/env python
"""runner_new_bench_2026-12-06.py - поднять сервер (qwen4 или q36) и прогнать MBPP + GSM8K через new_bench.

  python runner_new_bench_2026-12-06.py --mode qwen4 --model abiray --limit 100 --port 8184 --out DIR
  python runner_new_bench_2026-12-06.py --mode q36 --model kat --limit 100 --port 8184 --out DIR
"""
import argparse, json, os, pathlib, subprocess, sys, tempfile, time, urllib.request

CUDA = pathlib.Path(r"F:/CUDA/cuda-13.3/bin")
ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
BENCH = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/new_bench_2026-12-06.py")
QWEN4 = {
    "exe": r"G:/tmp/build-q4lite-merge028/strata.exe",
    "pack": r"D:/Strata/packs/qwen4-abiray-iq4", "trunk": r"D:/Strata/qwen4/trunk-abiray-iq4.gguf",
    "ple": r"D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf",
    "heretic_pack": r"D:/Strata/packs/qwen4-heretic-iq4", "heretic_trunk": r"C:/qwen4/trunk-heretic-iq4.gguf",
    "heretic_ple": r"D:/Strata/models/mondk/Qwen4-35B-A3B-Heretic-IQ4_XS.gguf",
}
Q36 = {
    "exe": r"G:/tmp/build-f73230/strata-q36.exe", "tokenizer": r"D:/Strata/packs/qwen36-iq4xs/tokenizer",
    "kat": r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf",
    "huihui": r"D:/Strata/models/Huihui/Huihui-Qwen3.6-35B-A3B-Claude-4.7-Opus-abliterated.i1-IQ4_XS.gguf",
}


def wait_health(port, secs=1200):
    t0 = time.time()
    while time.time() - t0 < secs:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(5)
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("qwen4", "q36"), required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--port", type=int, default=8184)
    ap.add_argument("--ctx", type=int, default=32768)
    ap.add_argument("--gen-mbpp", type=int, default=1024)
    ap.add_argument("--gen-gsm8k", type=int, default=1024)
    ap.add_argument("--tag", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    tag = a.tag or ("%s-%s" % (a.model, a.mode))
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    log = out / (tag + "-serve.log")
    if a.mode == "qwen4":
        exe = pathlib.Path(QWEN4["exe"])
        pack, trunk, ple = QWEN4["pack"], QWEN4["trunk"], QWEN4["ple"]
        if a.model == "heretic":
            pack, trunk, ple = QWEN4["heretic_pack"], QWEN4["heretic_trunk"], QWEN4["heretic_ple"]
        args = ["--pack", pack, "--native", trunk, "--native-dense-gguf", trunk, "--ple-gguf", ple,
                "--expert-profile", r"C:/Projects/Strata-3060Ti/tmp/qwen4-profile.bin", "--expert-cache", "auto",
                "--spec", "2", "--prefill", "4096", "--ple-io", "direct", "--max-context", str(a.ctx), "--kv", "fp16"]
        cfg = {"exe": str(exe), "cwd": str(exe.parent), "args": args, "tokenizer": r"C:/Projects/Strata-3060Ti/tmp/qt4-tokenizer",
               "model_name": tag, "arch": "qwen4exp_q4_lite", "lib_dirs": [str(exe.parent), str(CUDA)], "log": str(log),
               "port": a.port, "lazy_load": False, "min_free_vram_mib": 0,
               "env": {"PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}}
    else:
        exe = pathlib.Path(Q36["exe"])
        trunk = Q36[a.model]
        args = ["--native", trunk, "--max-context", str(a.ctx), "--chunk", "128", "--batch", "1",
                "--prefill", "2048", "--mtp", "0"]
        cfg = {"exe": str(exe), "cwd": str(exe.parent), "args": args, "tokenizer": Q36["tokenizer"],
               "model_name": tag, "arch": "qwen35moe", "lib_dirs": [str(exe.parent), str(CUDA)], "log": str(log),
               "port": a.port, "lazy_load": False, "min_free_vram_mib": 0,
               "env": {"PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("newbench-%d.json" % a.port)
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, "PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp), "--port", str(a.port)],
                         cwd=str(ROOT / "terminal"), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rc = 0
    try:
        if not wait_health(a.port):
            print("PRECHECK: serve did not start")
            return 2
        for suite, gen in (("mbpp", a.gen_mbpp), ("gsm8k", a.gen_gsm8k)):
            r = subprocess.call([sys.executable, str(BENCH), "--suite", suite, "--limit", str(a.limit),
                                 "--port", str(a.port), "--max-new", str(gen), "--tag", "%s-%s" % (tag, suite), "--out", str(out)])
            rc = rc or r
    finally:
        p.terminate()
        try: p.wait(timeout=60)
        except subprocess.TimeoutExpired: p.kill()
        time.sleep(3)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
