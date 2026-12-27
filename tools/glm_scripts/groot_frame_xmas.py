"""groot_frame_xmas.py - рождественский кадр малыша Грута (Sakura Q8 + TE8, 2048x1152)."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

ENGINE = Path(r"C:/Projects/Strata-3060Ti/engine")
OUT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-13_session/groot/image")
EXE = ENGINE / "engine-image" / "strata-image.exe"
PROMPT = OUT / "prompt_xmas.txt"
PROMPT_TEXT = (
    "Photorealistic cinematic portrait of Baby Groot from Guardians of the Galaxy: a tiny tree-like "
    "humanoid with bark-textured skin, big glossy dark eyes, a small warm smile and a leafy twig crown, "
    "wearing a red knitted Santa hat and a tiny red-and-green scarf; he stands on a wooden table beside "
    "a small decorated Christmas tree with warm fairy lights, gentle snowflakes in the air, a softly "
    "blurred living-room window with winter evening lights behind, warm bokeh, shallow depth of field, "
    "85 mm lens, detailed bark and fabric, 16:9 composition."
)

sys.path.insert(0, str(ENGINE / "terminal"))
from tools.image import sakura  # noqa: E402


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    PROMPT.write_text(PROMPT_TEXT, encoding="utf-8")
    png = OUT / "groot_xmas_2048x1152_seed1666.png"
    rep = OUT / "groot_xmas_2048x1152_seed1666.json"
    log = OUT / "groot_xmas_2048x1152_seed1666.log"
    cfg = sakura.section(sakura.MODELS_DIR, EXE, profile="quality")
    cmd = [str(EXE), "--te", cfg["te"], "--dit", cfg["dit"], "--vae", cfg["vae"],
           "--prompt-file", str(PROMPT), "--width", "2048", "--height", "1152", "--seed", "1666",
           "--steps", str(cfg["steps"]), "--cfg-scale", str(cfg["cfg_scale"]),
           "--negative", cfg.get("negative") or "",
           "--plan", cfg["plan"], "--te-mode", cfg["te_mode"], "--dit-mode", cfg["dit_mode"],
           "-o", str(png), "--report", str(rep)]
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([r"F:/CUDA/cuda-13.3/bin", str(EXE.parent), env.get("PATH", "")])
    env["PYTHONIOENCODING"] = "utf-8"
    t0 = time.time()
    with open(log, "w", encoding="utf-8") as f:
        r = subprocess.run(cmd, cwd=str(EXE.parent), env=env, stdout=f, stderr=subprocess.STDOUT)
    sec = time.time() - t0
    ok = r.returncode == 0 and png.is_file() and png.stat().st_size > 0
    print(f"[{'ok' if ok else 'FAIL'}] groot_xmas 2048x1152: rc={r.returncode} {sec:.1f}s -> {png}", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
