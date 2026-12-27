#!/usr/bin/env python
"""vision_smoke_bartowski.py - start bartowski via serve.server with --vision (mmproj bf16), send a PNG '7', print the answer and the reader lines."""
import base64
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ENG = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
TERMINAL = ENG / "terminal"
EXE = TERMINAL / "engine" / "strata.exe"
VEXE = TERMINAL / "engine" / "strata-vision.exe"
CUDA = pathlib.Path(r"F:/CUDA/cuda-13.3/bin")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-15_session/grid-bartowski/vision")
sys.path.insert(0, r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")
from test_vision_e2e import png_digit7  # noqa: E402


def free_port(start=8450):
    for p in range(start, start + 30):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p)); return p
            except OSError:
                continue
    raise RuntimeError("no port")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    port = free_port()
    log = OUT / "bartowski-vision-engine.log"
    if log.exists():
        log.unlink()
    args = ["--pack", r"D:/Strata/packs/qwen4-bartowski-iq4", "--native", r"D:/Strata/qwen4/trunk-bartowski-iq4.gguf",
            "--native-dense-gguf", r"D:/Strata/qwen4/trunk-bartowski-iq4.gguf",
            "--ple-gguf", r"D:/Strata/models/bartowski/OpenUncensored_Qwen4-35B-A3B-Uncensored-IQ4_XS.gguf",
            "--expert-profile", r"C:/Projects/Strata-3060Ti/tmp/qwen4-profile.bin", "--expert-cache", "auto",
            "--mmap-experts", "--resident-cpu-experts", "--spec", "2", "--prefill", "4096", "--ple-io", "direct",
            "--max-context", "32768", "--kv", "fp16", "--vision"]
    cfg = {"exe": str(EXE), "cwd": str(EXE.parent), "args": args, "tokenizer": r"D:/Strata/packs/qwen4-bartowski-iq4/tokenizer",
           "model_name": "bartowski", "arch": "qwen4exp_q4_lite", "lib_dirs": [str(EXE.parent), str(CUDA)],
           "log": str(log), "port": port, "lazy_load": False, "min_free_vram_mib": 0,
           "vision": {"exe": str(VEXE), "mmproj": r"D:/Strata/models/bartowski/mmproj-OpenUncensored_Qwen4-35B-A3B-Uncensored-bf16.gguf",
                      "model": r"D:/Strata/models/bartowski/OpenUncensored_Qwen4-35B-A3B-Uncensored-IQ4_XS.gguf", "gpu": True}}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("vision-bw-%d.json" % port)
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, "PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    f = open(OUT / "bartowski-vision-serve.log", "wb")
    p = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "serve.server", "--engine", "strata", "--config", str(cfgp),
                          "--port", str(port)], cwd=str(TERMINAL), env=env, stdout=f, stderr=subprocess.STDOUT)
    res = {"port": port}
    try:
        t0 = time.time()
        while time.time() - t0 < 600:
            if p.poll() is not None:
                break
            try:
                urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=3); res["health"] = True; break
            except Exception:
                time.sleep(5)
        if res.get("health"):
            img = base64.b64encode(png_digit7()).decode()
            body = {"messages": [{"role": "user", "content": [
                {"type": "text", "text": "Какая цифра на картинке? Ответь одной цифрой."},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + img}}]}],
                "max_tokens": 64, "temperature": 0}
            req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=900) as r:
                j = json.load(r)
            m = (j.get("choices") or [{}])[0].get("message", {}) or {}
            res["answer"] = (m.get("content") or m.get("reasoning_content") or "")[:200]
            res["latency_s"] = round(time.time() - t0, 1)
    except Exception as e:
        res["error"] = str(e)[:300]
    finally:
        try:
            p.terminate(); p.wait(timeout=60)
        except Exception:
            p.kill()
    txt = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    res["vision_lines"] = [l for l in txt.splitlines() if "vision" in l.lower() or "warmed up" in l or "on the GPU" in l][-5:]
    (OUT / "bartowski-vision.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False)[:800])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
