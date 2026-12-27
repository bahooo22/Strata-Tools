"""newton_image.py - кадр «яблоко Ньютона» на Sakura Q8_0 + TE8 (профиль quality).

Смоук 1024x576, затем лестница 2048x1152 -> 1536x864 -> 1024x576; на первом успешном
размере добиваются остальные сиды, на прочих размерах - по одному для сравнения.
Один GPU-джоб за раз. Результаты и логи - в glm/2026-12-13_session/newton/image/.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

ENGINE = Path(r"C:/Projects/Strata-3060Ti/engine")
OUT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-13_session/newton/image")
EXE = ENGINE / "engine-image" / "strata-image.exe"
PROMPT = OUT / "prompt.txt"

sys.path.insert(0, str(ENGINE / "terminal"))
from tools.image import sakura  # noqa: E402

PROMPT_TEXT = (
    "Photorealistic cinematic still, England 1666, golden hour in an orchard: Sir Isaac Newton, "
    "a 40-year-old English scholar with long wavy grey hair, plain dark wool coat and white cravat, "
    "sits on a wooden bench under a large old apple tree, leaning back, eyes open in surprise; "
    "a ripe red apple falls through the air a few centimeters above his head, motion blur on the apple, "
    "a few leaves drifting; warm low sunlight through the leaves, volumetric rays, soft dust in the air, "
    "shallow depth of field, 85 mm lens, detailed skin and fabric, natural colors, "
    "16:9 composition with headroom above the falling apple."
)


def run(size: tuple[int, int], seed: int) -> bool:
    w, h = size
    png = OUT / f"newton_{w}x{h}_seed{seed}.png"
    rep = OUT / f"newton_{w}x{h}_seed{seed}.json"
    log = OUT / f"newton_{w}x{h}_seed{seed}.log"
    cfg = sakura.section(sakura.MODELS_DIR, EXE, profile="quality")
    cmd = [str(EXE),
           "--te", cfg["te"], "--dit", cfg["dit"], "--vae", cfg["vae"],
           "--prompt-file", str(PROMPT),
           "--width", str(w), "--height", str(h), "--seed", str(seed),
           "--steps", str(cfg["steps"]),
           "--cfg-scale", str(cfg["cfg_scale"]),
           "--negative", cfg.get("negative") or "",
           "--plan", cfg["plan"], "--te-mode", cfg["te_mode"], "--dit-mode", cfg["dit_mode"],
           "-o", str(png), "--report", str(rep)]
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([r"F:/CUDA/cuda-13.3/bin", str(EXE.parent), env.get("PATH", "")])
    env["PYTHONIOENCODING"] = "utf-8"
    t0 = time.time()
    try:
        with open(log, "w", encoding="utf-8") as f:
            r = subprocess.run(cmd, cwd=str(EXE.parent), env=env,
                               stdout=f, stderr=subprocess.STDOUT, timeout=3600)
        rc = r.returncode
    except subprocess.TimeoutExpired:
        rc = -9
    sec = time.time() - t0
    ok = rc == 0 and png.is_file() and png.stat().st_size > 0
    print(f"[{'ok' if ok else 'FAIL'}] {w}x{h} seed {seed}: rc={rc} {sec:.1f}s -> {png.name}", flush=True)
    return ok


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    PROMPT.write_text(PROMPT_TEXT, encoding="utf-8")
    seeds = [1666, 2026, 42, 777]
    ladder = [(2048, 1152), (1536, 864), (1024, 576)]
    if not run((1024, 576), seeds[0]):
        print("смоук 1024x576 не прошёл - дальше не иду", flush=True)
        return 1
    chosen = None
    for size in ladder:
        if run(size, seeds[0]):
            chosen = size
            break
    if chosen is None:
        print("ни один размер не сгенерировался", flush=True)
        return 1
    for seed in seeds[1:]:
        run(chosen, seed)
    for size in ladder:
        if size != chosen:
            run(size, seeds[0])
    print(f"готово, основной размер: {chosen[0]}x{chosen[1]}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
