"""Мост канона сетки (Strata-Tools/bench) к Nemotron-HTTP: подмена ctx_bench.

Использование: sys.modules['ctx_bench'] = nemotron_cb перед импортом math_bench/general_bench/heplus_runner.
"""
import json
import os
import pathlib
import socket
import subprocess
import time
import urllib.error
import urllib.request

EXE = os.environ.get("STRATA_EXE") or r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
CUDA = r"F:/CUDA/cuda-13.3/bin"
CUDA_X64 = r"F:/CUDA/cuda-13.3/bin/x64"  # cublas64_13.dll/cublasLt64_13.dll живут здесь (junction на C:)

MODELS = {"nemotron": {"engine": "nemotron"}}


def _free_port(start=8290):
    for p in range(start, start + 200):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", p))
            s.close()
            return p
        except OSError:
            s.close()
    return start


WINDOWS = {"32k": 32768, "160k": 163840, "200k": 204800}


def start_server(a, tag, out):
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    log = out / (tag + "-engine.log")
    max_ctx = WINDOWS.get(getattr(a, "window", "32k"), 8192) + 4096
    # the agent suite grows the prompt every turn (tool_result ~2.5-4.5k tokens): 10 turns at base-frac 0.9 go
    # past 204800+4096 (the 6th turn asked for 206249+256 -> HTTP 400), so leave room for the whole run
    if getattr(a, "window", "") == "200k":
        max_ctx = 245760
    args = [EXE, "--model", GGUF, "--http", str(a.port), "--max-ctx", str(max_ctx)]
    env = {**os.environ, "PATH": CUDA + os.pathsep + CUDA_X64 + os.pathsep + os.environ.get("PATH", "")}
    f = open(log, "wb")
    return subprocess.Popen(args, stdout=f, stderr=subprocess.STDOUT, env=env)


def wait_health(port, secs=1800):
    t0 = time.time()
    while time.time() - t0 < secs:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=5) as r:
                if b"ok" in r.read():
                    return True
        except Exception:
            time.sleep(2)
    return False


def ask(port, messages, gen, timeout=3600):
    body = {"messages": messages, "max_tokens": gen, "temperature": 0,
            "stop": ["<|im_end|>", "<|im_start|>"]}
    req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port,
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            j = json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError("HTTP %d: %s" % (e.code, e.read()[:300].decode("utf-8", "replace")))
    ch = (j.get("choices") or [{}])[0]
    m = ch.get("message") or {}
    text = (m.get("content") or m.get("reasoning_content") or "")
    return text, (j.get("usage") or {}), (ch.get("finish_reason") or "")
