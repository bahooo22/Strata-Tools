"""Один прогон llama-server (апстрим/форк llama.cpp) на промпте master.txt, окно 160k.

Зачем: Q0.3 плана - сравнить Страту с llama.cpp на одном и том же тексте и окне.
Промпт берётся как у run_one_160k: E:\\tmp\\master.txt первые --chars знаков.
pp/tg снимаются из строк llama_perf_context_print лога.

  python -X utf8 run_llama_160k_2026-11-22.py --exe G:/Research/llama/build-upstream/bin/llama-server.exe \
      --model D:/Strata/models/katcoder/KAT-...-IQ4_XS.gguf --ncmoe 40 --tag ncmoe40
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

SESSION = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-22_session")
OUT = SESSION / "llama-compare"

PP_TG = re.compile(r"prompt eval time\s*=\s*([\d.]+) ms /\s*(\d+) tokens.*?([\d.]+) tokens per second")
EVAL = re.compile(r"(?<!prompt )eval time\s*=\s*([\d.]+) ms /\s*(\d+) runs.*?([\d.]+) tokens per second")


def wait_health(port: int, proc: subprocess.Popen, timeout: float) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(3)
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--port", type=int, default=8190)
    ap.add_argument("--ctx", type=int, default=163840)
    ap.add_argument("--chars", type=int, default=440000)
    ap.add_argument("--ngl", type=int, default=99)
    ap.add_argument("--ncmoe", type=int, default=40)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--kv", default="q4_0")
    ap.add_argument("--kv-on-gpu", action="store_true", help="не ставить -nkvo")
    ap.add_argument("--batch", type=int, default=2048)
    ap.add_argument("--ubatch", type=int, default=512)
    ap.add_argument("--max-tokens", type=int, default=128)
    ap.add_argument("--timeout", type=float, default=3600)
    ap.add_argument("--master", default="E:/tmp/master.txt")
    ap.add_argument("--tag", required=True)
    a = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    log = OUT / f"{a.tag}.log"
    exe = pathlib.Path(a.exe)
    if not exe.is_file():
        print(f"нет exe: {exe}")
        return 1
    prompt = pathlib.Path(a.master).read_text(encoding="utf-8", errors="replace")[: a.chars]

    cmd = [str(exe), "-m", a.model, "-c", str(a.ctx), "-ngl", str(a.ngl), "-t", str(a.threads),
           "--n-cpu-moe", str(a.ncmoe), "--batch-size", str(a.batch), "--ubatch-size", str(a.ubatch),
           "-fa", "on", "--cache-type-k", a.kv, "--cache-type-v", a.kv,
           "--host", "127.0.0.1", "--port", str(a.port), "--no-warmup", "-np", "1"]
    if not a.kv_on_gpu:
        cmd += ["-nkvo"]
    print("cmd:", " ".join(cmd), flush=True)
    t0 = time.time()
    with open(log, "w", encoding="utf-8", errors="replace") as f:
        proc = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT)
        try:
            if not wait_health(a.port, proc, min(a.timeout, 1800)):
                print(f"server не поднялся (rc={proc.poll()}), log: {log}")
                tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-15:]
                print("\n".join(l[:200] for l in tail))
                return 2
            print("health ok", flush=True)
            body = json.dumps({"model": "probe", "max_tokens": a.max_tokens, "temperature": 0.0,
                               "messages": [{"role": "user", "content": prompt + "\nReply with one word."}]}).encode()
            req = urllib.request.Request(f"http://127.0.0.1:{a.port}/v1/chat/completions", data=body,
                                         headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=a.timeout) as r:
                    ans = json.loads(r.read().decode("utf-8", "replace"))
                txt = (ans.get("choices") or [{}])[0].get("message", {}).get("content", "")
                print("answer:", repr((txt or "")[:100]), flush=True)
            except urllib.error.HTTPError as e:
                print("ask failed", e.code, e.read().decode("utf-8", "replace")[:400])
                return 3
            except Exception as e:
                print("ask failed", type(e).__name__, str(e)[:200])
                return 3
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except Exception:
                proc.kill()
    text = log.read_text(encoding="utf-8", errors="replace")
    pp = PP_TG.findall(text)
    tg = EVAL.findall(text)
    rec = {"tag": a.tag, "model": a.model, "ctx": a.ctx, "chars": len(prompt), "ncmoe": a.ncmoe,
           "kv": a.kv, "kv_on_gpu": a.kv_on_gpu,
           "pp_ms": float(pp[-1][0]) if pp else None, "pp": float(pp[-1][2]) if pp else None,
           "pp_tokens": int(pp[-1][1]) if pp else None,
           "tg_ms": float(tg[-1][0]) if tg else None, "tg": float(tg[-1][2]) if tg else None,
           "tg_runs": int(tg[-1][1]) if tg else None,
           "seconds": round(time.time() - t0, 1)}
    with (OUT / "raw.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print("RESULT", json.dumps(rec, ensure_ascii=False))
    return 0 if rec["pp"] else 4


if __name__ == "__main__":
    sys.exit(main())
