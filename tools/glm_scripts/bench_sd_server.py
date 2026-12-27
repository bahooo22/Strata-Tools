"""Measure sd-cli (one process per request) against a long-lived sd-server on 3 back-to-back requests.

    python bench_sd_server.py            # from anywhere; results in glm/2026-12-12_session/video/server-bench.txt

Part 1: two sd-cli runs of the same clip (each process loads the weights again).
Part 2: the daemon is started (weights load on the first request), then three requests run back to back.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

W = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-12_session/video")
EXE_CLI = r"C:/Projects/Strata-3060Ti/sd.cpp/build/bin/sd-cli.exe"
DAEMON = r"C:/Projects/Strata-3060Ti/engine/terminal/tools/video/sd_server_daemon.py"
P312 = r"C:/Users/eXample/AppData/Local/Programs/Python/Python312/python.exe"
DM = r"D:/Strata/video/minimax/minimax_h3_fl2va_pruned-Q4_K_M.gguf"
VV = r"D:/Strata/video/minimax/vae/minimax_h3_video_vae_fp16.safetensors"
AV = r"D:/Strata/video/minimax/vae/minimax_h3_audio_vae_fp32.safetensors"
TE = r"C:/Strata/video/minimax/Sakura-MiniMax-H3-TextEncoder-Uncensored-Q4_K_M-14.05GiB.gguf"
PORT = 8767
BASE = f"http://127.0.0.1:{PORT}"
PROMPT = "A steam train arrives at a sunlit rural station, the camera slowly pushes in"
ARGS = dict(width=640, height=384, video_frames=25, fps=24, seed=42, output_format="webm",
            sample_params={"sample_method": "euler", "sample_steps": 4, "guidance": {"txt_cfg": 1.0}})


def env() -> dict:
    e = dict(os.environ)
    e["PATH"] = os.pathsep.join([r"F:/CUDA/cuda-13.3/bin", r"C:/Windows/System32", e.get("PATH", "")])
    e.setdefault("SD_FFMPEG_PATH", r"C:/ffmpeg/bin/ffmpeg.exe")
    return e


def cli_run(tag: str) -> float:
    out = W / f"bench-cli-{tag}.webm"
    cmd = [EXE_CLI, "--mode", "vid_gen", "--diffusion-model", DM, "--llm", TE, "--vae", VV, "--audio-vae", AV,
           "--prompt", PROMPT, "--width", "640", "--height", "384", "--video-frames", "25", "--fps", "24",
           "--steps", "4", "--cfg-scale", "1.0", "--seed", "42", "--backend", "te=cpu", "--diffusion-fa",
           "-o", str(out)]
    t0 = time.monotonic()
    with open(W / f"bench-cli-{tag}.log", "w", encoding="utf-8", errors="replace") as lf:
        rc = subprocess.call(cmd, env=env(), stdout=lf, stderr=subprocess.STDOUT)
    dt = time.monotonic() - t0
    print(f"cli #{tag}: rc={rc} {dt:.1f}s {out.stat().st_size if out.is_file() else 0} B", flush=True)
    return dt


def call(path: str, data=None, timeout=120):
    req = urllib.request.Request(BASE + path, data=(json.dumps(data).encode() if data is not None else None),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def wait_ready(deadline=120) -> bool:
    t0 = time.monotonic()
    while time.monotonic() - t0 < deadline:
        try:
            call("/sdcpp/v1/models/status", timeout=5)
            return True
        except Exception:
            time.sleep(1)
    return False


def server_run(tag: str) -> float:
    body = dict(ARGS, prompt=PROMPT)
    t0 = time.monotonic()
    created = call("/sdcpp/v1/vid_gen", body)
    jid = created["id"]
    while True:
        st = call(f"/sdcpp/v1/jobs/{jid}", timeout=30)
        if st.get("status") in ("completed", "failed", "cancelled"):
            break
        time.sleep(1.0)
    dt = time.monotonic() - t0
    ok = st.get("status") == "completed"
    size = 0
    if ok:
        import base64
        data = base64.b64decode((st.get("result") or {}).get("b64_json") or "")
        (W / f"bench-server-{tag}.webm").write_bytes(data)
        size = len(data)
    print(f"server #{tag}: {st.get('status')} {dt:.1f}s {size} B", flush=True)
    return dt


def main() -> int:
    lines = []
    f = open(W / "server-bench.txt", "w", encoding="utf-8")

    def say(s):
        print(s, flush=True)
        f.write(s + "\n")
        f.flush()

    if "--server-only" not in sys.argv:
        say("== sd-cli: one process per request (weights load every time)")
        for i in (1, 2):
            say(f"cli #{i}: {cli_run(str(i)):.1f} s")

    say("== sd-server: one process, weights stay loaded")
    proc = subprocess.Popen([P312, DAEMON, "--start"],
                            stdout=open(W / "bench-server-daemon.log", "w", encoding="utf-8", errors="replace"),
                            stderr=subprocess.STDOUT, env=env())
    try:
        if not wait_ready():
            say("sd-server did not come up")
            return 3
        for i in (1, 2, 3):
            say(f"server #{i}: {server_run(str(i)):.1f} s")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    f.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
