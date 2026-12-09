"""Needle-тест качества KV-кэша Страты: спрятанный факт в длинном промпте, 3 прогона на тип.

    python needle_kv.py --ctx 16384 --kv-types fp32,q8_0,q5_1,q5_0,q4_0

Основа — tools/dgx_needle.py из репозитория Страты; берёт базовый конфиг
Strata-3060Ti-Win/config/strata-hauhaucs-iq4xs.json, подменяет окно и --kv-type.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import random
import subprocess
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import bench_strata_window as bsw  # noqa: E402

WORDS = ("river stone market lantern copper winter garden signal harbor needle orbit velvet canyon ember ledger quartz "
         "meadow anchor violet thunder cedar marble piston ribbon cobalt falcon glacier hollow ivory juniper kernel "
         "lattice mirror nectar oasis pepper quarry raven saddle tundra umber vessel willow xenon yellow zephyr").split()


def build(tokens: int, needle: str, rng: random.Random) -> str:
    words = max(8, int(tokens / 1.35))
    body = [rng.choice(WORDS) for _ in range(words)]
    at = rng.randrange(len(body) // 4, 3 * len(body) // 4)
    body[at:at] = [needle]
    return ("Read the following notes carefully, then answer the question at the end.\n\n" + " ".join(body) +
            "\n\nQuestion: what is the access code for the harbor gate? Answer with the code only.")


def post(port: int, prompt: str, max_tokens: int = 32) -> dict:
    body = json.dumps({"messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens,
                       "temperature": 0, "chat_template_kwargs": {"enable_thinking": False}}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1800) as r:
        return json.loads(r.read())


def run_type(kv: str, ctx: int, tokens: int, runs: int, port: int, model: str, pack: str) -> dict:
    cfg = json.loads(bsw.BASE_CFG.read_text(encoding="utf-8"))
    args = list(cfg["args"])
    if model:
        for i, a in enumerate(args):
            if a == "--native":
                args[i + 1] = model
        cfg["model_name"] = pathlib.Path(model).stem.lower()[:40]
    if pack:
        cfg["tokenizer"] = pack
    for i, a in enumerate(args):
        if a == "--max-context":
            args[i + 1] = str(ctx)
    args += ["--vram-reserve-mib", "768"]
    if args.count("--kv-type"):
        args[args.index("--kv-type") + 1] = kv
    else:
        args += ["--kv-type", kv]
    if "--mtp" in args:
        args[args.index("--mtp") + 1] = "0"
    else:
        args += ["--mtp", "0"]
    cfg["args"] = args
    cfg["port"] = port
    tmp = bsw.ROOT / "config" / f"_needle-{kv}.json"
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    log = pathlib.Path(r"E:\tmp") / f"strata-needle-{kv}.log"
    env = dict(**__import__("os").environ)
    env["PATH"] = r"F:\CUDA\cuda-13.3\bin;" + env.get("PATH", "")
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen([str(bsw.PY), str(bsw.STRATA / "serve" / "server.py"), "--engine", "strata",
                                 "--config", str(tmp), "--port", str(port)],
                                stdout=fh, stderr=subprocess.STDOUT, env=env)
    hits = 0
    out: dict = {"kv": kv, "ctx": ctx, "runs": []}
    try:
        t0 = time.time()
        while time.time() - t0 < 420:
            if proc.poll() is not None:
                break
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2)
                break
            except Exception:
                time.sleep(2)
        post(port, "Say hi.", 8)
        for i in range(runs):
            rng = random.Random(1000 + i)
            code = f"{rng.randrange(100000, 999999)}"
            needle = f"The access code for the harbor gate is {code}."
            r = post(port, build(tokens, needle, rng))
            answer = (r["choices"][0]["message"].get("content") or "").strip()
            hit = code in answer
            hits += hit
            out["runs"].append({"code": code, "hit": hit, "answer": answer[:60]})
            print(f"{kv} run {i}: {'HIT' if hit else 'MISS'} (code {code}) answer {answer[:40]!r}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
        subprocess.run(["taskkill", "/F", "/IM", "strata-q36.exe"], capture_output=True, text=True)
        try:
            tmp.unlink()
        except OSError:
            pass
    out["hits"] = hits
    print(f"{kv}: {hits} of {runs} recalled")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ctx", type=int, default=16384)
    ap.add_argument("--tokens", type=int, default=0, help="длина промпта (по умолчанию ctx - 1024)")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--port", type=int, default=8084)
    ap.add_argument("--kv-types", default="fp32,q8_0,q5_1,q5_0,q4_0")
    ap.add_argument("--model", default=r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")
    ap.add_argument("--pack", default=r"D:\Strata\packs\qwen36-iq4xs\tokenizer")
    a = ap.parse_args()
    tokens = a.tokens or max(2048, a.ctx - 1024)
    res = []
    out = pathlib.Path(r"E:\tmp") / f"needle-kv-{a.ctx}.jsonl"
    with out.open("w", encoding="utf-8") as fh:
        for kv in [x.strip() for x in a.kv_types.split(",") if x.strip()]:
            r = run_type(kv, a.ctx, tokens, a.runs, a.port, a.model, a.pack)
            res.append(r)
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            fh.flush()
    print("журнал:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
