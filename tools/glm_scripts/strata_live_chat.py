"""Приёмка живого чата Strata: один настоящий запрос через OpenAI-API, с пробами памяти и таймингами.

Пишет в stdout: сколько грузилась модель, свободная RAM в минимуме прогона, текст ответа,
usage и last_timings из /v1/status (имена как у llama.cpp).

Запуск:
    .venv\\Scripts\\python.exe E:\\...\\glm\\scripts\\strata_live_chat.py [--port 8090] [--tokens 64]
"""
from __future__ import annotations

import argparse
import ctypes
import json
import threading
import time

import requests

STOP = threading.Event()
SAMPLES: list[tuple[float, float, float]] = []      # (t, free GiB, used VRAM MiB)


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def free_ram_gib() -> float:
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys / 2**30


def vram_used_mib() -> float:
    try:
        out = json.loads(subprocess_nvidia())
    except Exception:  # noqa: BLE001 - нет nvidia-smi в PATH: пробы не считается
        return -1.0
    return float(out)


def subprocess_nvidia() -> str:
    import subprocess
    r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                       capture_output=True, text=True, timeout=10)
    return "[" + r.stdout.strip().splitlines()[0] + "]"


def sampler() -> None:
    while not STOP.wait(2.0):
        SAMPLES.append((round(time.monotonic() - T0, 1), round(free_ram_gib(), 2), round(vram_used_mib(), 0)))


T0 = time.monotonic()
threading.Thread(target=sampler, daemon=True).start()

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=8090)
ap.add_argument("--tokens", type=int, default=64)
a = ap.parse_args()
base = f"http://127.0.0.1:{a.port}"

for _ in range(30):
    try:
        h = requests.get(f"{base}/health", timeout=2).json()
        break
    except requests.RequestException:
        time.sleep(1)
else:
    raise SystemExit(f"сервер на {base} не отвечает")
print(f"[{(time.monotonic() - T0):5.1f} s] /health: loaded={h['loaded']} ctx={h['max_context']} model={h['model']}")

prompt = ("Ответь одним коротким абзацем: что делает KV-кэш в трансформере и почему он растёт "
          "с длиной контекста?")
payload = {"model": h["model"], "messages": [{"role": "user", "content": prompt}],
           "max_tokens": a.tokens, "temperature": 0.7}

t_req = time.monotonic()
r = requests.post(f"{base}/v1/chat/completions", json=payload, timeout=1800)
wall = time.monotonic() - t_req
print(f"[{wall:5.1f} s] HTTP {r.status_code}")
if r.status_code != 200:
    print(r.text[:400])
    raise SystemExit(1)

j = r.json()
text = j["choices"][0]["message"]["content"]
print(f"ответ ({len(text)} символов): {text}")
print("usage:", json.dumps(j.get("usage"), ensure_ascii=False))

st = requests.get(f"{base}/v1/status", timeout=10).json()
print("last_timings:", json.dumps(st.get("last_timings"), ensure_ascii=False))
print(f"стена запроса: {wall:.1f} s (включая загрузку модели)")
low = min(s[1] for s in SAMPLES) if SAMPLES else -1
peak_vram = max(s[2] for s in SAMPLES) if SAMPLES else -1
print(f"минимум свободной RAM за прогон: {low:.2f} ГиБ, максимум занятой VRAM: {peak_vram:.0f} МиБ")
STOP.set()
with open(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-10-30_session\logs"
          r"\strata-live-chat-samples.json", "w", encoding="utf-8") as fh:
    json.dump(SAMPLES, fh, ensure_ascii=False)
print(f"проб памяти: {len(SAMPLES)} шт. записано")
