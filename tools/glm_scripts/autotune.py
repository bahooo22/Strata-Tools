"""Универсальные рекомендации параметров для q36 (Страта) и llama.cpp по VRAM/RAM/окну.

    python autotune.py --engine llama --ctx 131072 --model-gib 17.9
    python autotune.py --engine strata --ctx 81920 --model-gib 17.9 --kv q4_0 --write

Рекомендация — из замеров 02–03.11.2026 (KAT IQ4_XS, 3060 Ti 8 ГБ) и формулы KV; это
отправная точка, а не гарантия: проверять одним прогоном. Для практики брать
min(формула, проверенный профиль): 80k 28, 96k 30, 128k 30; формула даёт верхнюю границу.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
KV_BYTES = {  # bytes per value by KV type (GGML block sizes)
    "f32": 4.0, "f16": 2.0, "bf16": 2.0, "q8_0": 34 / 32, "q4_0": 18 / 32, "q4_1": 20 / 32,
    "q5_0": 22 / 32, "q5_1": 24 / 32, "iq4_nl": 18 / 32,
}


def vram_mib() -> tuple[int, int]:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout.strip().splitlines()[0]
        used, total = [int(x) for x in out.split(",")]
        return used, total
    except Exception:
        return 0, 0


def ram_mib() -> int:
    class MS(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MS(); m.dwLength = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return int(m.ullAvailPhys // (1 << 20))


def kv_gib(ctx: int, kv: str, layers: int = 40, n_kv_heads: int = 2, head_dim: int = 256) -> float:
    per_tok = layers * n_kv_heads * head_dim * 2 * KV_BYTES.get(kv, KV_BYTES["q4_0"])
    return ctx * per_tok / (1 << 30)


def llama_ub(ctx: int) -> int:
    if ctx <= 20480:
        return 4096
    if ctx <= 32768:
        return 4096
    return 2048


def ncmoe_for(model_gib: float, free_vram_mib: int, kv: str, ctx: int, n_layers: int = 41) -> int:
    """Слоёв на CPU: модель минус то, что влезает в VRAM после KV и буферов.

    Это верхняя граница: для практики брать min(формула, проверенный профиль) —
    80k 28, 96k 30, 128k 30.
    """
    kv_g = kv_gib(ctx, kv)
    room = max(0.0, free_vram_mib / 1024.0 - kv_g - 0.9)   # 0.9 GiB: compute buffers/staging
    per_layer = model_gib / n_layers
    on_gpu = int(room / per_layer)
    return max(0, min(n_layers - 1, n_layers - on_gpu))


def strata_chunk(ctx: int, free_vram_mib: int) -> int:
    if free_vram_mib < 3500:
        return 512
    if free_vram_mib < 5500:
        return 1024
    return 1024 if ctx <= 131072 else 512


def strata_reserve(model_gib: float, ctx: int, free_vram_mib: int) -> int:
    if model_gib > 22:          # Q5-класс: staging не влезает при 768
        return 1200
    return 1024 if ctx >= 98304 else 768


def recommend(engine: str, ctx: int, model_gib: float, kv: str,
               free_vram_mib: int, free_ram_mib: int, cores: int) -> dict:
    """Рекомендация по переданным числам: без запросов к GPU, без печати и без записи."""
    kv_g = kv_gib(ctx, kv)
    rec: dict[str, object] = {
        "engine": engine, "ctx": ctx, "kv": kv, "model_gib": model_gib,
        "free_vram_mib": free_vram_mib, "free_ram_mib": free_ram_mib,
        "cores": cores, "kv_gib": round(kv_g, 2),
    }
    if engine == "llama":
        rec.update({"ub": llama_ub(ctx), "ncmoe": ncmoe_for(model_gib, free_vram_mib, kv, ctx),
                    "fa": "on", "threads": max(1, cores - 2)})
    else:
        rec.update({"chunk": strata_chunk(ctx, free_vram_mib),
                    "reserve_mib": strata_reserve(model_gib, ctx, free_vram_mib),
                    "mtp": 0 if ctx >= 81920 else 2})
    return rec


def report_path(day: str) -> pathlib.Path:
    return ROOT / "harness" / "reports" / f"autotune-{day}.md"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["llama", "strata"], required=True)
    ap.add_argument("--ctx", type=int, required=True)
    ap.add_argument("--model-gib", type=float, default=17.9)
    ap.add_argument("--kv", default="q4_0")
    ap.add_argument("--vram-gib", type=float, default=0)
    ap.add_argument("--ram-gib", type=float, default=0)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true", help="машинный вывод: один объект JSON в stdout")
    ap.add_argument("--check", action="store_true", help="только рекомендация, файл не пишется (даже с --write)")
    a = ap.parse_args()

    used, total = vram_mib()
    free = int((a.vram_gib * 1024) - used) if a.vram_gib > 0 else max(0, total - used)
    if used > 512 and not a.json:
        print(f"# GPU занят ({used} MiB used): рекомендации посчитаны по остатку VRAM; "
              "для стартовых значений запускать на свободной GPU", file=sys.stderr)
    ram_free = int(a.ram_gib * 1024) if a.ram_gib > 0 else ram_mib()
    cores = os.cpu_count() or 4
    rec = recommend(a.engine, a.ctx, a.model_gib, a.kv, free, ram_free, cores)

    if a.json:
        print(json.dumps(rec, ensure_ascii=False))
    else:
        print(" ".join(f"{k}={v}" for k, v in rec.items()))

    out = report_path(time.strftime("%Y%m%d"))
    if a.check:
        print(f"check: файл не записан, путь был бы {out}", file=sys.stderr)
        return 0
    if a.write:
        out.write_text("# Autotune\n\n" + "\n".join(f"- {k}: {v}" for k, v in rec.items()) + "\n",
                       encoding="utf-8")
        print("written:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
