"""newton_frame2.py - второй кадр Q8: Ньютон пишет в тетради (Sakura Q8 + TE8, 2048x1152)."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

ENGINE = Path(r"C:/Projects/Strata-3060Ti/engine")
OUT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-13_session/newton/image")
EXE = ENGINE / "engine-image" / "strata-image.exe"
PROMPT = OUT / "prompt_frame2.txt"
PROMPT_TEXT = (
    "Photorealistic cinematic close-up, England 1666, golden hour in an orchard: Sir Isaac Newton, "
    "a 40-year-old English scholar with long wavy grey hair, plain dark wool coat and white cravat, "
    "sits at a wooden table under a large old apple tree, holding a quill ink pen over an open leather "
    "notebook, looking down at the blank page with quiet wonder, a ripe red apple on the table beside him; "
    "warm low sunlight through the leaves, volumetric rays, soft dust in the air, shallow depth of field, "
    "detailed hands and fabric, natural colors, 16:9 composition, the page is blank with no text."
)

sys.path.insert(0, str(ENGINE / "terminal"))
from tools.image import sakura  # noqa: E402


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    PROMPT.write_text(PROMPT_TEXT, encoding="utf-8")
    png = OUT / "newton_frame2_2048x1152_seed1666.png"
    rep = OUT / "newton_frame2_2048x1152_seed1666.json"
    log = OUT / "newton_frame2_2048x1152_seed1666.log"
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
    print(f"[{'ok' if ok else 'FAIL'}] frame2 2048x1152: rc={r.returncode} {sec:.1f}s -> {png}", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
