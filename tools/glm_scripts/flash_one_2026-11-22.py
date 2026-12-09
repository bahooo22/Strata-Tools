"""flash_one_2026-11-22.py — один прогон Qwen3.8-Flash-Next (qwen4exp) на flash-движке.
  python -X utf8 flash_one_2026-11-22.py --chars 12000 --ctx 16384
"""
import argparse, importlib.util, json, pathlib, sys, time, urllib.request
HERE = pathlib.Path(__file__).parent
_s = importlib.util.spec_from_file_location("sl", HERE / "serve_launcher_2026-11-19.py")
L = importlib.util.module_from_spec(_s); _s.loader.exec_module(L)
def wait_health(port, timeout):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as r:
                if r.status == 200: return True
        except Exception: pass
        time.sleep(5)
    return False
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=r"F:/tmp/sync0218-build-strata/strata.exe")
    ap.add_argument("--f1", default=r"D:/Strata/models/swift-qwen38/swift-IQ3_XXS/Swift-Qwen3.8-Flash-Next-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf")
    ap.add_argument("--f2", default=r"D:/Strata/models/swift-qwen38/swift-IQ3_XXS/Swift-Qwen3.8-Flash-Next-GSQ-RCO-IQ3_XXS-00002-of-00002.gguf")
    ap.add_argument("--port", type=int, default=8193)
    ap.add_argument("--ctx", type=int, default=16384)
    ap.add_argument("--chars", type=int, default=12000)
    ap.add_argument("--log", default=r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-22_session/flash-qwen38.log")
    a = ap.parse_args()
    cfg = L.profile(a.exe, pathlib.Path(a.f1), a.port, a.log,
                    args_extra=["--ple-gguf", a.f1, "--prefill", "2048", "--kv", "q4_0", "--mmap-experts", "--expert-cache", "1024"],
                    ctx=a.ctx, arch="qwen4exp")
    cfg["args"] = ["--serve", "--native", str(a.f1), "--pack", r"D:/Strata/models/swift-qwen38/pack",
                   "--max-context", str(a.ctx), "--prefill", "2048", "--spec", "4",
                   "--ple-gguf", a.f1, "--kv", "q4_0", "--mmap-experts", "--expert-cache", "1024",
                   "--kv-grow", "--ple-row-cache", "4194304", "--ple-inflight", "512"]
    c = pathlib.Path(__import__("tempfile").gettempdir()) / f"flash-{a.port}.json"
    c.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    import subprocess, os
    fh = open(a.log, "w", encoding="utf-8", errors="replace")
    p = subprocess.Popen([str(L.PY), "-m", "serve.server", "--engine", "strata", "--config", str(c), "--port", str(a.port)],
                         cwd=str(L.CWD), stdin=subprocess.PIPE, stdout=fh, stderr=subprocess.STDOUT, env={**os.environ})
    try:
        if not wait_health(a.port, 1800):
            print("health: no answer"); return 2
        print("health ok")
        prompt = (pathlib.Path(r"E:\tmp\master.txt").read_text(encoding="utf-8", errors="replace"))[:a.chars]
        body = json.dumps({"model":"probe","max_tokens":128,"temperature":0,
                           "reasoning_budget_tokens":256,
                           "messages":[{"role":"user","content":prompt+"\nReply with one word."}]}).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{a.port}/v1/chat/completions", data=body, headers={"Content-Type":"application/json"})
        try:
            with urllib.request.urlopen(req, timeout=3600) as r:
                d = json.loads(r.read().decode("utf-8","replace"))
            print("answer:", repr(((d.get("choices") or [{}])[0].get("message") or {}).get("content","")[:80]))
        except Exception as e:
            print("ask failed", type(e).__name__, str(e)[:200]); return 1
    finally:
        p.terminate()
        try: p.wait(timeout=30)
        except Exception: p.kill()
    txt = pathlib.Path(a.log).read_text(encoding="utf-8", errors="replace")
    import re
    hits = re.findall(r"read in (\d+) ms \(([\d.]+) tok/s\), (\d+) generated in (\d+) ms \(([\d.]+) tok/s\)", txt)
    if hits:
        ms, pp, gen, gms, tg = hits[-1]
        print(f"RESULT pp={pp} tg={tg} prefill_ms={ms} gen_ms={gms} chars={len(prompt)}")
    else:
        print("pp/tg: no engine line")
    return 0
if __name__ == "__main__": sys.exit(main())
