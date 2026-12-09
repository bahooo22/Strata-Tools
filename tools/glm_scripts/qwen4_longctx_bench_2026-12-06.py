#!/usr/bin/env python
"""qwen4_longctx_bench_2026-12-06.py - the "real" long-context run: a ~190k-token prompt with a needle, 256 tokens out.

One request per model: the needle sits at the middle of the prompt, the answer should contain it; pp/tg come from
the engine's line, TTFT is estimated as latency - completion/tg.  Mode qwen4 (pack/trunk/ple) or q36 (native
GGUF through the q36 engine), same protocol for both.

  python qwen4_longctx_bench_2026-12-06.py --mode qwen4 --pack P --trunk T --ple G --tag lc-abiray --out DIR
  python qwen4_longctx_bench_2026-12-06.py --mode q36 --exe ...strata-q36.exe --arch qwen35moe --tokenizer ... --trunk KAT.gguf --tag lc-kat --out DIR
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

CUDA = pathlib.Path(r"F:/CUDA/cuda-13.3/bin")
ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/wt-dflash2-q4")
TOKENIZER = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/qt4-tokenizer")
MASTER = pathlib.Path(r"E:\tmp\master.txt")
LINE = re.compile(r"prompt\s+(\d+)\s+tokens.*?read in\s+\d+\s*ms\s*\(([\d.]+)\s*tok/s\).*?(\d+)\s+generated in\s+\d+\s*ms\s*\(([\d.]+)\s*tok/s\)")
WORD = "ЛАМПА"


def wait_health(port, secs=1500):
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
    ap.add_argument("--mode", choices=("qwen4", "q36"), default="qwen4")
    ap.add_argument("--pack", default="")
    ap.add_argument("--trunk", required=True)
    ap.add_argument("--ple", default="")
    ap.add_argument("--exe", default=r"G:/tmp/build-q4lite-df2/strata.exe")
    ap.add_argument("--arch", default="qwen4exp_q4_lite")
    ap.add_argument("--tokenizer", default=str(TOKENIZER))
    ap.add_argument("--ctx", type=int, default=204800)
    ap.add_argument("--kv", default="q4_0")
    ap.add_argument("--chunk", type=int, default=2048)
    ap.add_argument("--spec", type=int, default=2)
    ap.add_argument("--gen", type=int, default=256)
    ap.add_argument("--prompt-tokens", type=int, default=190000)
    ap.add_argument("--chars-per-token", type=float, default=2.6)
    ap.add_argument("--port", type=int, default=8190)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--drafting", default="")
    ap.add_argument("--draft-pack", default="")
    ap.add_argument("--env", action="append", default=[])
    ap.add_argument("--extra", action="append", default=[])
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log = out / (a.tag + "-engine.log")
    if log.is_file():
        log.unlink()
    if a.mode == "q36":
        args = ["--native", a.trunk, "--max-context", str(a.ctx), "--chunk", "128", "--batch", "1",
                "--prefill", str(a.chunk), "--mtp", "0"] + list(a.extra)
    else:
        args = ["--pack", a.pack, "--native", a.trunk, "--native-dense-gguf", a.trunk, "--ple-gguf", a.ple,
                "--expert-profile", r"C:/Projects/Strata-3060Ti/tmp/qwen4-profile.bin", "--expert-cache", "auto",
                "--spec", str(a.spec), "--prefill", str(a.chunk), "--ple-io", "direct", "--max-context", str(a.ctx), "--kv", a.kv] + list(a.extra)
    env_extra = {"PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}
    for e in a.env:
        k, _, v = e.partition("=")
        env_extra[k] = v
    cfg = {"exe": a.exe, "cwd": str(pathlib.Path(a.exe).parent), "args": args,
           "tokenizer": a.tokenizer if pathlib.Path(a.tokenizer).is_dir() else "", "model_name": a.tag,
           "arch": a.arch, "lib_dirs": [str(pathlib.Path(a.exe).parent), str(CUDA)], "log": str(log),
           "port": a.port, "lazy_load": False, "min_free_vram_mib": 0, "env": env_extra}
    if a.drafting:
        cfg["drafting"] = a.drafting
    if a.draft_pack:
        cfg["draft_model"] = a.draft_pack
        cfg["dflash2"] = {"pack": a.draft_pack, "family": "qwen4", "tap": "block-input"}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("q4long-%d.json" % a.port)
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, **{k: v for k, v in env_extra.items() if k != "PATH"}}
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp),
                          "--port", str(a.port)], cwd=str(ROOT / "terminal"), env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rec = {"tag": a.tag, "mode": a.mode, "ctx": a.ctx, "kv": a.kv, "prompt_tokens_target": a.prompt_tokens, "drafting": a.drafting}
    try:
        if not wait_health(a.port):
            rec["error"] = "serve did not start"
            print(json.dumps(rec, ensure_ascii=False))
            return 2
        master = MASTER.read_text(encoding="utf-8", errors="replace") if MASTER.is_file() else "The quick brown fox jumps. "
        total_chars = int(a.prompt_tokens * a.chars_per_token)
        text = (master * (1 + total_chars // max(len(master), 1)))[:total_chars]
        mid = len(text) // 2
        text = text[:mid] + "\n\nКОДОВОЕ СЛОВО В ТЕКСТЕ: " + WORD + "\n\n" + text[mid:]
        prompt = ("Перед тобой длинный технический журнал. Найди в нём кодовое слово и ответь ровно одним словом, "
                  "затем одной строкой укажи, в каком месте текста оно стояло.\n\n" + text)
        body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": a.gen, "temperature": 0}
        data = json.dumps(body).encode()
        req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % a.port, data=data,
                                     headers={"Content-Type": "application/json"})
        t1 = time.time()
        with urllib.request.urlopen(req, timeout=3600) as r:
            resp = json.load(r)
        lat = time.time() - t1
        ch = (resp.get("choices") or [{}])[0]
        text_out = (ch.get("message") or {}).get("content") or ""
        usage = resp.get("usage") or {}
        rec.update({"latency_s": round(lat, 1), "usage": usage, "answer_head": text_out[:200].replace("\n", " "),
                    "needle_found": (WORD.lower() in text_out.lower())})
    finally:
        p.terminate()
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
        time.sleep(3)
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    m = LINE.search(text)
    if m:
        rec.update({"prompt_tokens": int(m.group(1)), "pp_tok_s": float(m.group(2)),
                    "generated": int(m.group(3)), "tg_tok_s": float(m.group(4))})
        if rec.get("latency_s") and rec.get("tg_tok_s"):
            rec["ttft_s_est"] = round(rec["latency_s"] - rec.get("generated", 0) / rec["tg_tok_s"], 1)
    with (out / "longctx-raw.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps({k: rec.get(k) for k in ("tag", "prompt_tokens", "pp_tok_s", "tg_tok_s", "latency_s", "ttft_s_est", "needle_found")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
