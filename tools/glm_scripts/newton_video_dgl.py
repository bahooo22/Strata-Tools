"""newton_video_dgl.py - три i2v-шота LTX-2.5 через DGL img2video (проверенный путь V2), DiT Q8 + TE Q4.

Шот 2 продолжается от последнего кадра шота 1, шот 3 - от последнего кадра шота 2.
Запуск: python newton_video_dgl.py --image <лучший_кадр.png> [--frames 49] [--steps 12] [--te q4|q8]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SD = Path(r"C:/Projects/Strata-3060Ti/sd.cpp")
ENGINE = Path(r"C:/Projects/Strata-3060Ti/engine")
OUT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-13_session/newton/video")
FFMPEG = r"C:/ffmpeg/bin/ffmpeg.exe"
EXE = SD / "build" / "bin" / "sd-cli.exe"
SCRIPT = SD / "src" / "dgl-templates" / "ltx2" / "ltx-2-5-dev-img2video.dgl"
MODEL = r"C:/Strata/video/ltx/ltx25_uncensored_v1.1-Q8_0.gguf"
VAE = r"C:/Strata/video/ltx/vae/ltx25_video_vae_conv_bf16.safetensors"
AVAE = r"C:/Strata/video/ltx/vae/ltx25_uncensored_audio_vae.safetensors"
TE = {"q4": r"D:/Strata/video/ltx/gemma4_12b_ltx25_uncensored-Q4_K_M.gguf",
      "q8": r"D:/Strata/video/ltx/gemma4_12b_ltx25_uncensored-Q8_0.gguf"}

SHOTS = [
    ("shot1_apple_falls",
     "[VISUAL] The apple falls from the branch and lands on Newton's head; he flinches and looks up, "
     "leaves rustle; the camera slowly pushes in. [SOUNDS] a soft thud, leaves rustling, birds."),
    ("shot2_realization",
     "[VISUAL] Close-up: Newton's eyes widen; he freezes, then a slow smile of realization; "
     "the apple rolls off his head into his hand. [SOUNDS] quiet orchard ambience."),
    ("shot3_formula",
     "[VISUAL] Newton pulls a small leather notebook from his coat, uncaps an ink pen and writes quickly "
     "in the golden light; the camera tilts down to the page. [SOUNDS] pen scratching on paper."),
]


def run_ffmpeg(args: list[str]) -> None:
    r = subprocess.run([FFMPEG, "-y", "-v", "error", *args], capture_output=True)
    if r.returncode:
        raise RuntimeError("ffmpeg: " + r.stderr.decode("utf-8", "replace")[-300:])


def prep_init(src: Path, dst: Path, w: int, h: int) -> None:
    run_ffmpeg(["-i", str(src), "-vf",
                f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}",
                "-frames:v", "1", str(dst)])


def last_frame(video: Path, dst: Path) -> None:
    run_ffmpeg(["-sseof", "-0.3", "-i", str(video), "-frames:v", "1", "-update", "1", str(dst)])


def run_shot(name: str, prompt: str, init_png: Path, w: int, h: int, frames: int, steps: int,
             seed: int, te: str) -> Path | None:
    work = OUT / name
    work.mkdir(parents=True, exist_ok=True)
    for old in work.glob("out_*.avi"):
        old.unlink()
    out_pattern = str(work / "out_%05d.avi")
    cmd = [str(EXE), "-M", "dgl", "--script", str(SCRIPT),
           "--dgl-arg", f"model_path={MODEL}", "--dgl-arg", f"text_path={TE[te]}",
           "--dgl-arg", f"vae_path={VAE}", "--dgl-arg", f"audio_vae_path={AVAE}",
           "--dgl-arg", f"output_path={out_pattern}",
           "--dgl-arg", f"prompt={prompt}", "--dgl-arg", "negative_prompt=",
           "--dgl-arg", f"width={w}", "--dgl-arg", f"height={h}",
           "--dgl-arg", f"frames={frames}", "--dgl-arg", "fps=24",
           "--dgl-arg", f"steps={steps}", "--dgl-arg", "cfg_scale=3.0",
           "--dgl-arg", f"seed={seed}",
           "--dgl-arg", f"first_frame_path={init_png}", "--dgl-arg", "strength=0.75"]
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([r"F:/CUDA/cuda-13.3/bin", str(EXE.parent), env.get("PATH", "")])
    env["SD_FFMPEG_PATH"] = FFMPEG
    env["PYTHONIOENCODING"] = "utf-8"
    logf = work / "sd-cli.log"
    t0 = time.time()
    with open(logf, "w", encoding="utf-8", errors="replace") as lf:
        proc = subprocess.run(cmd, cwd=str(work), env=env, stdout=lf, stderr=subprocess.STDOUT)
    sec = time.time() - t0
    produced = sorted(p for p in work.glob("out_*.avi") if p.suffix.lower() in (".avi", ".webm", ".mp4"))
    made = produced[0] if produced else None
    ok = proc.returncode == 0 and made is not None and made.stat().st_size > 0
    if ok and made is not None:
        final = work / f"out{made.suffix.lower()}"
        if final.exists():
            final.unlink()
        made.rename(final)
        made = final
    figures = {"shot": name, "seconds": round(sec, 1), "frames": frames, "fps": 24,
               "size": f"{w}x{h}", "steps": steps, "cfg_scale": 3, "seed": seed, "te": te,
               "engine": "dgl", "prompt": prompt, "rc": proc.returncode}
    (work / "figures.json").write_text(json.dumps(figures, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{'ok' if ok else 'FAIL'}] {name}: rc={proc.returncode} {sec:.1f}s -> {made}", flush=True)
    return made if ok else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--frames", type=int, default=49)
    ap.add_argument("--steps", type=int, default=12)
    ap.add_argument("--seed", type=int, default=1666)
    ap.add_argument("--te", choices=["q4", "q8"], default="q4")
    ap.add_argument("--only", default="", help="только один шот по имени")
    ap.add_argument("--skip-done", action="store_true", help="пропустить шоты, у которых уже есть out.*")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    w, h = 640, 352
    init = OUT / "shot0_init.png"
    prep_init(Path(a.image), init, w, h)
    shots = [(n, p) for n, p in SHOTS if not a.only or n == a.only]
    if not shots:
        print("нет такого шота: " + a.only)
        return 1
    clips = []
    for name, prompt in shots:
        done = sorted((OUT / name).glob("out.*")) if (OUT / name).is_dir() else []
        if a.skip_done and done:
            made = done[0]
        else:
            made = run_shot(name, prompt, init, w, h, a.frames, a.steps, a.seed, a.te)
            if made is None and a.frames > 25:
                made = run_shot(name, prompt, init, w, h, 25, a.steps, a.seed, a.te)
        if made is None:
            print(f"{name}: не сгенерировался, останавливаюсь", flush=True)
            return 1
        clips.append(made)
        init = OUT / f"{name}_last.png"
        if not init.exists():
            last_frame(made, init)
    (OUT / "clips.txt").write_text("\n".join(str(p) for p in clips), encoding="utf-8")
    print("готово: " + ", ".join(p.name for p in clips), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
