"""Re-read factor: сколько байт процесс(ы) реально прочитали с диска за прогон против арены 16.34 ГиБ.

Методика (три фазы):
  io0 — сразу после /health (модель ещё не загружена: lazy_load);
  io1 — после лёгкого запроса (модель загружена);
  io2 — после длинного прогона.
  load = io1 - io0; run = io2 - io1; re_read = run / ARENA_BYTES.

    python re_read_factor.py <cfg-name> <chars> <port> [max_tokens]

Порт освободить заранее (слушателя 8086 убить), иначе старт упадёт.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import time
import urllib.request

import psutil

ROOT = pathlib.Path(r"C:\Projects\Strata-3060Ti")
ARENA_BYTES = int(16.34 * 1024 ** 3)
OUT = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-07_session")

name, chars, port = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
max_tokens = int(sys.argv[4]) if len(sys.argv) > 4 else 64
CFG = ROOT / "harness" / "config" / f"{name}.json"
ENGINE_LOG = ROOT / "harness" / "logs" / f"{name}.log"
SERVER_LOG = pathlib.Path(rf"E:\tmp\strata-{port}_server.log")
TMP_CFG = pathlib.Path(rf"E:\tmp\strata-{port}.json")
master = r"E:\tmp\master.txt"

text = pathlib.Path(master).read_text(encoding="utf-8", errors="replace")[:chars]
cfg = json.loads(CFG.read_text(encoding="utf-8"))
cfg["port"] = port
TMP_CFG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
log_start = ENGINE_LOG.stat().st_size if ENGINE_LOG.exists() else 0


def io_tree(pid: int) -> dict:
    """read_bytes по процессу и всем потомкам + чтение физических дисков (mmap в счётчик процесса не попадает)."""
    total_read = total_other = 0
    procs = []
    try:
        root = psutil.Process(pid)
        procs = [root] + root.children(recursive=True)
    except psutil.Error:
        procs = []
    alive = 0
    for p in procs:
        try:
            c = p.io_counters()
            total_read += c.read_bytes
            total_other += c.other_bytes
            alive += 1
        except psutil.Error:
            continue
    disk = {}
    try:
        for name, c in psutil.disk_io_counters(perdisk=True).items():
            disk[name] = {"read_bytes": c.read_bytes, "read_count": c.read_count}
    except (psutil.Error, AttributeError):
        disk = {}
    return {"read_bytes": total_read, "other_bytes": total_other, "procs": alive, "disk": disk}


def post(payload: dict, timeout: int = 3600):
    body = json.dumps(payload).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    for _ in range(120):   # 503, пока движок грузит модель
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 503:
                raise
            time.sleep(5)
    raise SystemExit("движок так и не ответил 200")


with SERVER_LOG.open("w", encoding="utf-8", errors="replace") as fh:
    proc = subprocess.Popen(
        [str(ROOT / "engine" / ".venv" / "Scripts" / "python.exe"), "-m", "serve.server",
         "--engine", "strata", "--config", str(TMP_CFG), "--port", str(port)],
        cwd=str(ROOT / "engine"), stdout=fh, stderr=subprocess.STDOUT)
try:
    for _ in range(180):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                if r.status == 200:
                    break
        except Exception:
            pass
        time.sleep(2)
    time.sleep(3)
    io0 = io_tree(proc.pid)

    t0 = time.time()
    warm = post({"model": cfg.get("model_name", name), "messages": [{"role": "user", "content": "hi"}],
                 "max_tokens": 8, "temperature": 0})
    load_s = round(time.time() - t0, 1)
    io1 = io_tree(proc.pid)

    t0 = time.time()
    resp = post({"model": cfg.get("model_name", name), "messages": [{"role": "user", "content": text}],
                 "max_tokens": max_tokens, "temperature": 0})
    run_s = round(time.time() - t0, 1)
    io2 = io_tree(proc.pid)
finally:
    proc.terminate()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()

load_bytes = max(0, io1["read_bytes"] - io0["read_bytes"])
run_bytes = max(0, io2["read_bytes"] - io1["read_bytes"])
disk_load = {k: v["read_bytes"] - io0["disk"].get(k, {}).get("read_bytes", 0) for k, v in io1["disk"].items()}
disk_run = {k: v["read_bytes"] - io1["disk"].get(k, {}).get("read_bytes", 0) for k, v in io2["disk"].items()}
disk_run_total = sum(disk_run.values())
result = {
    "cfg": name, "port": port, "chars": chars, "max_tokens": max_tokens,
    "warm_seconds": load_s, "run_seconds": run_s,
    "io0": io0, "io1": io1, "io2": io2,
    "load_bytes": load_bytes, "run_bytes": run_bytes,
    "load_gib": round(load_bytes / 1024 ** 3, 2),
    "run_gib": round(run_bytes / 1024 ** 3, 2),
    "disk_load": disk_load, "disk_run": disk_run, "disk_run_total": disk_run_total,
    "disk_run_gib": round(disk_run_total / 1024 ** 3, 2),
    "arena_gib": 16.34,
    "re_read_factor": round(run_bytes / ARENA_BYTES, 3),
    "disk_re_read_factor": round(disk_run_total / ARENA_BYTES, 3),
    "usage": (resp or {}).get("usage"),
    "finish": ((resp or {}).get("choices") or [{}])[0].get("finish_reason"),
}
print(json.dumps(result, ensure_ascii=False))
(OUT / f"re-read-{name}-{chars}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

engine_text = ENGINE_LOG.read_text(encoding="utf-8", errors="replace")[log_start:]
for line in reversed(engine_text.splitlines()):
    if "prompt" in line and "generated" in line:
        print("engine:", line.strip())
        break
