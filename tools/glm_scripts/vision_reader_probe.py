#!/usr/bin/env python
"""vision_reader_probe.py - run strata-vision on one PNG and time ENC (CPU or GPU).

python -X utf8 vision_reader_probe.py --exe PATH --mmproj PATH [--gpu] [--repeat 3] [--timeout 240]
"""
import argparse
import base64
import json
import os
import pathlib
import struct
import subprocess
import sys
import threading
import time
import zlib

CUDA = r"F:/CUDA/cuda-13.3/bin"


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--mmproj", required=True)
    ap.add_argument("--gpu", action="store_true")
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--timeout", type=float, default=240)
    ap.add_argument("--png", default="", help="use this picture instead of the generated 96x96 seven")
    ap.add_argument("--work", default=r"E:/Temp/vision-probe")
    a = ap.parse_args()
    work = pathlib.Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    png = pathlib.Path(a.png) if a.png else work / "seven96.png"
    if not a.png:
        png.write_bytes(png_digit7())
    args = [a.exe, "--mmproj", a.mmproj, "--max-tokens", "1024"]
    if a.gpu:
        args.append("--gpu")
    env = {**os.environ, "PATH": CUDA + os.pathsep + os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8"}
    t0 = time.time()
    p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8", errors="replace", env=env, cwd=str(work))
    err_lines = []
    def pump():
        for line in p.stderr:
            err_lines.append(line.rstrip())
    th = threading.Thread(target=pump, daemon=True)
    th.start()
    res = {"exe": a.exe, "gpu": a.gpu, "ready": None, "reps": [], "errors": [], "stderr_tail": []}

    def read_until(prefix, timeout):
        end = time.time() + timeout
        while time.time() < end:
            line = p.stdout.readline()
            if not line:
                return None
            line = line.rstrip()
            if line.startswith("ERR"):
                res["errors"].append(line)
                return None
            if line.startswith(prefix):
                return line
        return None

    try:
        ready = read_until("READY", min(a.timeout, 240))
        res["ready"] = ready
        res["load_s"] = round(time.time() - t0, 1)
        if ready:
            for i in range(a.repeat):
                out = work / ("seven%d.sve" % i)
                t1 = time.time()
                p.stdin.write("ENC %s %s\n" % (png, out))
                p.stdin.flush()
                line = read_until("OK", a.timeout)
                res["reps"].append({"ok": line, "ms": round((time.time() - t1) * 1000, 1),
                                    "file": str(out) if out.exists() else None,
                                    "bytes": out.stat().st_size if out.exists() else 0})
        p.stdin.write("QUIT\n")
        p.stdin.flush()
    except Exception as e:
        res["errors"].append(str(e)[:300])
    finally:
        try:
            p.wait(timeout=30)
        except Exception:
            p.kill()
    res["stderr_tail"] = err_lines[-6:]
    res["total_s"] = round(time.time() - t0, 1)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
