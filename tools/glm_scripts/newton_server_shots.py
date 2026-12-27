"""newton_server_shots.py - шоты 2-3 через долгоживущий sd-server (LTX Q8 + TE Q8, i2v).

Сервер грузит модель один раз; каждый шот - POST /sdcpp/v1/vid_gen с init_image, затем polling.
Запуск: python newton_server_shots.py [--shots shot2_realization,shot3_formula]
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

SD = Path(r"C:/Projects/Strata-3060Ti/sd.cpp")
OUT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-13_session/newton/video")
FFMPEG = r"C:/ffmpeg/bin/ffmpeg.exe"
EXE = SD / "build" / "bin" / "sd-server.exe"
MODEL = r"C:/Strata/video/ltx/ltx25_uncensored_v1.1-Q8_0.gguf"
TE = r"D:/Strata/video/ltx/gemma4_12b_ltx25_uncensored-Q8_0.gguf"
VAE = r"C:/Strata/video/ltx/vae/ltx25_video_vae_conv_bf16.safetensors"
AVAE = r"C:/Strata/video/ltx/vae/ltx25_uncensored_audio_vae.safetensors"
BASE = "http://127.0.0.1:8767"

SHOTS = {
    "shot2_realization": (
        "[VISUAL] Close-up: Newton's eyes widen; he freezes, then a slow smile of realization; "
        "the apple rolls off his head into his hand. [SOUNDS] quiet orchard ambience."),
    "shot3_formula": (
        "[VISUAL] Newton pulls a small leather notebook from his coat, uncaps an ink pen and writes quickly "
        "in the golden light; the camera tilts down to the page. [SOUNDS] pen scratching on paper."),
}


def call(path: str, data: dict | None = None, timeout: float = 60):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(BASE + path, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def server_up() -> bool:
    try:
        call("/sdcpp/v1/models/status", timeout=5)
        return True
    except Exception:
        return False


def start_server() -> subprocess.Popen | None:
    if server_up():
        print("sd-server уже слушает", flush=True)
        return None
    log = OUT / "sd-server.log"
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([r"F:/CUDA/cuda-13.3/bin", str(EXE.parent), env.get("PATH", "")])
    env["SD_FFMPEG_PATH"] = FFMPEG
    cmd = [str(EXE), "--listen-ip", "127.0.0.1", "--listen-port", "8767",
           "--diffusion-model", MODEL, "--vae", VAE, "--audio-vae", AVAE, "--llm", TE,
           "--backend", "te=cpu", "--diffusion-fa"]
    print("+ " + " ".join(cmd), flush=True)
    with open(log, "w", encoding="utf-8", errors="replace") as lf:
        return subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=str(EXE.parent), env=env)


def wait_server(timeout: float = 1800) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        if server_up():
            print(f"sd-server готов за {time.time() - t0:.0f} с", flush=True)
            return True
        time.sleep(10)
    return False


def last_frame(video: Path, dst: Path) -> None:
    r = subprocess.run([FFMPEG, "-y", "-v", "error", "-sseof", "-0.3", "-i", str(video),
                        "-frames:v", "1", "-update", "1", str(dst)], capture_output=True)
    if r.returncode:
        raise RuntimeError("ffmpeg: " + r.stderr.decode("utf-8", "replace")[-300:])


def run_shot(name: str, init_png: Path, frames: int, steps: int, seed: int) -> Path:
    work = OUT / name
    work.mkdir(parents=True, exist_ok=True)
    prompt = SHOTS[name]
    body = {"prompt": prompt, "width": 640, "height": 352, "video_frames": frames, "fps": 24,
            "seed": seed, "output_format": "webm",
            "sample_params": {"sample_method": "euler", "sample_steps": steps,
                              "guidance": {"txt_cfg": 3.0}},
            "init_image": base64.b64encode(init_png.read_bytes()).decode(), "strength": 0.75}
    t0 = time.time()
    created = call("/sdcpp/v1/vid_gen", body, timeout=120)
    jid = created.get("id") or created.get("job_id")
    if not jid:
        raise RuntimeError(f"нет job id: {created}")
    print(f"{name}: job {jid}", flush=True)
    while True:
        state = call(f"/sdcpp/v1/jobs/{jid}", timeout=60)
        st = state.get("status")
        if st in ("completed", "failed", "cancelled"):
            break
        time.sleep(3)
    if state.get("status") != "completed":
        raise RuntimeError(f"{name}: {state.get('status')}: {state.get('error')}")
    data = base64.b64decode((state.get("result") or {}).get("b64_json") or "")
    if not data:
        raise RuntimeError(f"{name}: пустой результат")
    out = work / "out.webm"
    out.write_bytes(data)
    dur = time.time() - t0
    figs = {"shot": name, "seconds": round(dur, 1), "frames": frames, "fps": 24, "size": "640x352",
            "steps": steps, "cfg_scale": 3.0, "seed": seed, "te": "q8", "engine": "sd-server-i2v",
            "prompt": prompt, "bytes": len(data)}
    (work / "figures.json").write_text(json.dumps(figs, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[ok] {name}: {dur:.1f} с -> {out} ({len(data)} B)", flush=True)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", default="shot2_realization,shot3_formula")
    ap.add_argument("--frames", type=int, default=49)
    ap.add_argument("--steps", type=int, default=12)
    ap.add_argument("--seed", type=int, default=1666)
    ap.add_argument("--no-start", action="store_true")
    a = ap.parse_args()
    names = [n.strip() for n in a.shots.split(",") if n.strip()]
    proc = None if a.no_start else start_server()
    if not wait_server():
        tail = ""
        log = OUT / "sd-server.log"
        if log.is_file():
            tail = "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-12:])
        print("sd-server не поднялся\n" + tail, flush=True)
        return 1
    init = OUT / "shot1_apple_falls_last.png"
    clips = []
    for name in names:
        made = run_shot(name, init, a.frames, a.steps, a.seed)
        clips.append(made)
        init = OUT / f"{name}_last.png"
        last_frame(made, init)
    (OUT / "clips_server.txt").write_text("\n".join(str(p) for p in clips), encoding="utf-8")
    print("готово: " + ", ".join(p.name for p in clips), flush=True)
    if proc is not None:
        print(f"sd-server оставлен работать (pid {proc.pid}), лог {OUT / 'sd-server.log'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
