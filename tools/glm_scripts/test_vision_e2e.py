#!/usr/bin/env python
"""test_vision_e2e.py - START-HERE with pictures: fork_setup abiray on a free port, one PNG with a digit, one chat."""
import base64
import json
import os
import pathlib
import socket
import struct
import subprocess
import sys
import time
import urllib.request
import zlib

WT = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/wt-upstream-1215")
CAND = pathlib.Path(r"F:/tmp/build-upstream-1215/strata.exe")
CUDA = pathlib.Path(r"F:/CUDA/cuda-13.3/bin")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-13_session/qwen4")


def free_port(start=8095):
    for p in range(start, start + 30):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    raise RuntimeError("no port")


def png_digit7(w=96, h=96):
    px = [[(255, 255, 255)] * w for _ in range(h)]
    def setp(x, y):
        if 0 <= x < w and 0 <= y < h:
            for dx in (0, 1, 2):
                for dy in (0, 1, 2):
                    if 0 <= x + dx < w and 0 <= y + dy < h:
                        px[y + dy][x + dx] = (0, 0, 0)
    for x in range(20, 76):
        setp(x, 18)
    for i in range(0, 55):
        setp(74 - i * 9 // 10, 20 + i)
    raw = b"".join(b"\x00" + bytes(c for p in row for c in p) for row in px)
    def chunk(t, d):
        c = t + d
        return struct.pack(">I", len(d)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")


def wait_health(port, proc, secs=900):
    t0 = time.time()
    while time.time() - t0 < secs:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(5)
    return False


def post(port, body=None, timeout=900):
    req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port,
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:500].decode("utf-8", "replace")


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--context", type=int, default=0)
    ap.add_argument("--port", type=int, default=8095)
    ap.add_argument("--tag", default="")
    ap.add_argument("--png", default="", help="send this file instead of the generated 96x96 seven")
    ap.add_argument("--question", default="Какая цифра на картинке? Ответь одной цифрой.")
    a = ap.parse_args()
    port = free_port(a.port)
    OUT.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", ""),
           "STRATA_FORK_STRATA_EXE": str(CAND), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    log = open(OUT / ("vision-e2e-serve%s.log" % a.tag), "wb")
    cmd = [sys.executable, "-X", "utf8", "fork_setup.py", "--model", "abiray", "--port", str(port)]
    if a.context > 0:
        cmd += ["--context", str(a.context)]
    p = subprocess.Popen(cmd, cwd=str(WT / "terminal"), env=env, stdout=log, stderr=subprocess.STDOUT)
    res = {"port": port, "context": a.context, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        res["health"] = wait_health(port, p)
        if res["health"]:
            img = base64.b64encode(pathlib.Path(a.png).read_bytes() if a.png else png_digit7()).decode()
            body = {"messages": [{"role": "user", "content": [
                {"type": "text", "text": a.question},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + img}}]}],
                "max_tokens": 64, "temperature": 0}
            t0 = time.time()
            st, j = post(port, body)
            res["chat_status"] = st
            if isinstance(j, dict):
                m = (j.get("choices") or [{}])[0].get("message", {}) or {}
                res["answer"] = (m.get("content") or m.get("reasoning_content") or "")[:300]
            else:
                res["answer"] = j
            res["latency_s"] = round(time.time() - t0, 1)
    except Exception as e:
        res["error"] = str(e)[:400]
    finally:
        p.terminate()
        try:
            p.wait(timeout=90)
        except Exception:
            p.kill()
        time.sleep(3)
    logf = pathlib.Path(os.environ.get("TEMP", r"E:/Temp")) / ("strata-fork-abiray-%d.log" % port)
    text = logf.read_text(encoding="utf-8", errors="replace") if logf.is_file() else ""
    res["engine_vision_lines"] = [ln for ln in text.splitlines() if "vision" in ln.lower() or "ERR image" in ln][-8:]
    (OUT / ("vision-e2e%s.json" % a.tag)).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False)[:1200])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
