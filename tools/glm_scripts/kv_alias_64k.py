"""Контроль парсинга --kv на штатном профиле: канон и алиас на 64k.

    python kv_alias_64k.py [--exe PATH]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import time

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
MODEL = r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=str(ROOT / "engine" / "build" / "strata-q36.exe"))
    ap.add_argument("--ctx", type=int, default=65536)
    ap.add_argument("--pp", type=int, default=32768)
    ap.add_argument("--tg", type=int, default=64)
    a = ap.parse_args()
    for name, flags in (("canon64", ["--kv-type", "q4_0"]), ("alias64", ["--kv", "q4_0"])):
        cmd = [a.exe, "--native", MODEL, "--max-context", str(a.ctx), "--chunk", "128", "--batch", "1",
               "--no-graph", "--prefill", "2048", "--mtp", "0", "--bench-pp", str(a.pp),
               "--bench-tg", str(a.tg), *flags]
        t0 = time.time()
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=3600,
                           cwd=str(ROOT / "engine"))
        out = (r.stdout or "") + (r.stderr or "")
        pp = re.search(r"bench-pp[^\n]*", out)
        tg = re.search(r"bench-tg[^\n]*", out)
        print(json.dumps({"case": name, "exe": a.exe, "rc": r.returncode,
                          "ms": round((time.time() - t0) * 1000.0),
                          "pp_line": pp.group(0)[:100] if pp else None,
                          "tg_line": tg.group(0)[:70] if tg else None,
                          "tail": [ln for ln in out.splitlines() if ln.strip()][-2:]},
                         ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
