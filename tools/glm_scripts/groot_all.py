"""groot_all.py - шесть i2v-клипов малыша Грута (LTX Q8 + TE Q8, DGL img2video).

Два ролика по три клипа: утренний (референс с кассетой) и рождественский (Q8-кадр в Санта-шапке).
Каждый следующий клип продолжается от последнего кадра предыдущего.
Запуск: python groot_all.py [--only morning|xmas]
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
ROOT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-13_session/groot")
FFMPEG = r"C:/ffmpeg/bin/ffmpeg.exe"
EXE = SD / "build" / "bin" / "sd-cli.exe"
SCRIPT = SD / "src" / "dgl-templates" / "ltx2" / "ltx-2-5-dev-img2video.dgl"
MODEL = r"C:/Strata/video/ltx/ltx25_uncensored_v1.1-Q8_0.gguf"
VAE = r"C:/Strata/video/ltx/vae/ltx25_video_vae_conv_bf16.safetensors"
AVAE = r"C:/Strata/video/ltx/vae/ltx25_uncensored_audio_vae.safetensors"
TE = r"D:/Strata/video/ltx/gemma4_12b_ltx25_uncensored-Q8_0.gguf"
NEG = ("human nose, human lips, human mouth, teeth, tongue, human skin, human face, "
       "eyebrows, ears, realistic human portrait")

MORNING = "morning"
XMAS = "xmas"

SHOTS = {
    MORNING: [
        ("m1_smile_wave",
         "[VISUAL] Baby Groot, a tiny tree-like humanoid made of bark and wood, with big glossy black eyes "
         "and a thin curved mouth slit in the bark, no nose and no lips, smiles and waves one hand at the "
         "camera, a cassette tape in his other hand, leaves and vines gently moving; warm morning light, "
         "the camera slowly pushes in. [SOUNDS] soft morning birds, quiet room tone."),
        ("m2_closeup_speaks",
         "[VISUAL] Close-up of Baby Groot's wooden face: big glossy black eyes and a thin curved mouth slit "
         "in the bark, no nose and no lips, no teeth; he tilts his head, blinks slowly and smiles, tiny "
         "leaves rustling. [SOUNDS] soft room tone."),
        ("m3_cassette_hug",
         "[VISUAL] Baby Groot, a bark-skinned tree child with big black eyes and a thin mouth slit, no nose "
         "and no lips, raises both arms happily, holding the cassette tape up like a gift, then hugs it to "
         "his chest; warm golden light. [SOUNDS] gentle rustle and a soft chime."),
    ],
    XMAS: [
        ("x1_santa_wave",
         "[VISUAL] Baby Groot, a tiny tree-like humanoid made of bark, wearing a red knitted Santa hat and a "
         "tiny scarf, big glossy black eyes and a thin curved mouth slit in the bark, no nose and no lips, "
         "smiles and waves, colorful Christmas lights bokeh behind him, gentle falling snow, the camera "
         "slowly pushes in. [SOUNDS] soft Christmas ambience, quiet bells."),
        ("x2_closeup_speaks",
         "[VISUAL] Close-up: Baby Groot's wooden face with big glossy black eyes and a thin curved mouth slit "
         "in the bark, no nose and no lips, no teeth; snowflakes melting on the bark, he tilts his head and "
         "smiles warmly. [SOUNDS] soft room tone."),
        ("x3_tree_hug",
         "[VISUAL] Baby Groot, bark-skinned tree child with big black eyes and a thin mouth slit, no nose and "
         "no lips, hugs a tiny decorated Christmas tree, then looks up with a happy smile; warm fairy lights "
         "around. [SOUNDS] gentle chime and rustle."),
    ],
}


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
             seed: int, strength: float) -> Path | None:
    work = ROOT / "video" / name
    work.mkdir(parents=True, exist_ok=True)
    for old in work.glob("out_*.avi"):
        old.unlink()
    out_pattern = str(work / "out_%05d.avi")
    cmd = [str(EXE), "-M", "dgl", "--script", str(SCRIPT),
           "--dgl-arg", f"model_path={MODEL}", "--dgl-arg", f"text_path={TE}",
           "--dgl-arg", f"vae_path={VAE}", "--dgl-arg", f"audio_vae_path={AVAE}",
           "--dgl-arg", f"output_path={out_pattern}",
           "--dgl-arg", f"prompt={prompt}", "--dgl-arg", f"negative_prompt={NEG}",
           "--dgl-arg", f"width={w}", "--dgl-arg", f"height={h}",
           "--dgl-arg", f"frames={frames}", "--dgl-arg", "fps=24",
           "--dgl-arg", f"steps={steps}", "--dgl-arg", "cfg_scale=3.0",
           "--dgl-arg", f"seed={seed}",
           "--dgl-arg", f"first_frame_path={init_png}", "--dgl-arg", f"strength={strength:g}"]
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
    figs = {"shot": name, "seconds": round(sec, 1), "frames": frames, "fps": 24, "size": f"{w}x{h}",
            "steps": steps, "cfg_scale": 3.0, "seed": seed, "te": "q8", "engine": "dgl",
            "strength": strength, "prompt": prompt, "negative": NEG, "rc": proc.returncode}
    (work / "figures.json").write_text(json.dumps(figs, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{'ok' if ok else 'FAIL'}] {name}: rc={proc.returncode} {sec:.1f}s -> {made}", flush=True)
    return made if ok else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=[MORNING, XMAS], default="")
    ap.add_argument("--frames", type=int, default=49)
    ap.add_argument("--steps", type=int, default=12)
    ap.add_argument("--seed", type=int, default=1666)
    ap.add_argument("--strength", type=float, default=0.45)
    ap.add_argument("--limit", type=int, default=0, help="сколько клипов всего сгенерировать (0 = все)")
    ap.add_argument("--xmas-init", default=str(ROOT / "image" / "groot_xmas_2048x1152_seed1666.png"))
    a = ap.parse_args()
    w, h = 640, 352
    films = []
    if not a.only or a.only == MORNING:
        films.append((MORNING, ROOT / "refs" / "groot_cassette.jpg"))
    if not a.only or a.only == XMAS:
        films.append((XMAS, Path(a.xmas_init)))
    clips = []
    total = 0
    for film, src in films:
        init = ROOT / "video" / f"{film}_init.png"
        prep_init(src, init, w, h)
        for name, prompt in SHOTS[film]:
            if a.limit and total >= a.limit:
                break
            made = run_shot(name, prompt, init, w, h, a.frames, a.steps, a.seed, a.strength)
            if made is None and a.frames > 25:
                made = run_shot(name, prompt, init, w, h, 25, a.steps, a.seed, a.strength)
            if made is None:
                print(f"{name}: не сгенерировался, останавливаюсь", flush=True)
                return 1
            clips.append(made)
            total += 1
            init = ROOT / "video" / f"{name}_last.png"
            last_frame(made, init)
        if a.limit and total >= a.limit:
            break
    (ROOT / "video" / "clips.txt").write_text("\n".join(str(p) for p in clips), encoding="utf-8")
    print("ALL DONE: " + ", ".join(p.parent.name for p in clips), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
