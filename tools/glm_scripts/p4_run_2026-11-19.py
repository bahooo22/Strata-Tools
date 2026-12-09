#!/usr/bin/env python
"""p4_run_2026-11-19.py - one P4 diagnosis run: start the HTTP server, send a 20k-char prompt, stop.

The engine log keeps every P4D marker; the run log gets the HTTP outcome only.
"""
import argparse
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

import importlib.util

_spec = importlib.util.spec_from_file_location(
    "serve_launcher_2026_11_19", pathlib.Path(__file__).with_name("serve_launcher_2026-11-19.py"))
L = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(L)

MODEL = pathlib.Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")


def wait_health(port: int, timeout: float) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(5)
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--port", type=int, default=8186)
    ap.add_argument("--ctx", type=int, default=32768)
    ap.add_argument("--chars", type=int, default=20000)
    ap.add_argument("--model", default=str(MODEL))
    ap.add_argument("--log", default=r"E:/tmp/p4-diag4-engine.log")
    ap.add_argument("--nofused", action="store_true", help="STRATA_PF_FUSED=0: the int8 route in the same binary")
    ap.add_argument("--noprow", action="store_true", help="STRATA_Q36_P4_NOPROW=1: fused without the prow table")
    ap.add_argument("--x2", action="store_true", help="STRATA_Q36_P4_X2=1: double P4 buffers")
    ap.add_argument("--cmp", action="store_true", help="STRATA_Q36_P4_CMP=1: fused vs int8 in one layer")
    a = ap.parse_args()
    env_extra = {"STRATA_PF_FUSED": "0"} if a.nofused else None
    if a.noprow:
        env_extra = {**(env_extra or {}), "STRATA_Q36_P4_NOPROW": "1"}
    if a.x2:
        env_extra = {**(env_extra or {}), "STRATA_Q36_P4_X2": "1"}
    if a.cmp:
        env_extra = {**(env_extra or {}), "STRATA_Q36_P4_CMP": "1"}
    proc = L.start(a.exe, pathlib.Path(a.model), a.port, a.log, args_extra=["--super-chunk", "8"], ctx=a.ctx, env_extra=env_extra)
    try:
        if not wait_health(a.port, 900):
            print("health: no answer"); return 1
        print("health ok")
        text = ("def step(state, key):\n    return state.get(key, 0) + 1\n\n" * 400)[: a.chars]
        body = json.dumps({"model": "probe", "max_tokens": 64, "temperature": 0.0,
                           "messages": [{"role": "user", "content": text + "\nReply with one word."}]}).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{a.port}/v1/chat/completions", data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=1800) as r:
                ans = json.loads(r.read().decode("utf-8", "replace"))
            msg = ans.get("choices", [{}])[0].get("message", {}).get("content", "")
            print("answer ok:", repr(msg[:120]))
            return 0
        except urllib.error.HTTPError as e:
            print("ask failed", e.code, e.read().decode("utf-8", "replace")[:400]); return 1
        except Exception as e:
            print("ask failed", type(e).__name__, str(e)[:200]); return 1
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())
