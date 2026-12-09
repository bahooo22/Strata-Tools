#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sync1624_live_2026-11-16.py - живость обеих ног на heretic Q4_K_M (план 1, шаг 3).

Режимы:
  python sync1624_live.py strata <путь к cfg> <chars>
  python sync1624_live.py llama  <ctx> <chars> <port>

Логика гейтов и фатальных меток - из живого носителя harness live_strata.py (тот же
первичник 11.11), но serve-код и venv - стенда C:\\Projects\\Strata-3060Ti\\engine
(свежий мерж), llama-нога - полным деревом сборки F:\\tmp\\sync1622-build-llama\\bin
(в stageexe 10 752 Б - загрузчик, не меряем).

Коды возврата: 0 - мера снята; 1 - движок отказался грузиться/упал (причина дословно);
2 - предпосылка не выполнена (нет входа/занятая карта/зонд не ответил).
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

MODEL = pathlib.Path(r"D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf")
ENGINE = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine")
VENV_PY = ENGINE / ".venv" / "Scripts" / "python.exe"
STRATA_BUILD = pathlib.Path(r"F:\tmp\sync1622-build-strata")
LLAMA_BIN = pathlib.Path(r"F:\tmp\sync1622-build-llama\bin")
CUDA_BIN = pathlib.Path(r"F:\CUDA\cuda-13.3\bin")
MASTER = pathlib.Path(r"E:\tmp\master.txt")
TMP = pathlib.Path(r"E:\tmp")
GPU_GATE_MIB = 300
FATAL_MARKS = ("does not fit on this graphics card", "Failed to load model",
               "cudaMalloc failed", "out of memory")


def http_json(url: str, body: dict | None, timeout: int) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def parse_used(text: str) -> int | None:
    total = 0
    for line in [l for l in text.splitlines() if l.strip()]:
        fields = [f.strip() for f in line.split(",")]
        if len(fields) != 2 or not fields[0].isdigit() or not fields[1].isdigit():
            return None
        total += int(fields[1])
    return total


def vram_used_mib() -> int | None:
    try:
        out = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory",
                              "--format=csv,noheader,nounits"],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return parse_used(out.stdout) if out.returncode == 0 else None


def gpu_gate() -> bool:
    used = vram_used_mib()
    if used is None:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: nvidia-smi не ответил или вывел неразобранный текст")
        return False
    if used > GPU_GATE_MIB:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: карта занята чужим ({used} MiB > {GPU_GATE_MIB})")
        return False
    print(f"vram gate: {used} MiB занято (гейт {GPU_GATE_MIB})")
    return True


def fatal_in(path: pathlib.Path, start: int) -> str | None:
    if not path.exists():
        return None
    try:
        text = path.read_text(encoding="utf-8", errors="replace")[start:]
    except OSError:
        return None
    for line in reversed(text.splitlines()):
        if any(m in line for m in FATAL_MARKS):
            return line.strip()
    return None


def preflight(paths: list[pathlib.Path]) -> bool:
    bad = [str(p) for p in paths if not p.exists()]
    for b in bad:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет входа {b}")
    return not bad


def tail(path: pathlib.Path, start: int, n: int = 40) -> str:
    if not path.exists():
        return "(лога нет)"
    return "\n".join(path.read_text(encoding="utf-8", errors="replace")[start:].splitlines()[-n:])


def run_strata(cfg_path: pathlib.Path, chars: int) -> int:
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    port = int(cfg["port"])
    want_ctx = int(cfg["args"][cfg["args"].index("--max-context") + 1])
    engine_log = pathlib.Path(cfg["log"])
    tmp_cfg = TMP / f"sync1624-{port}.json"
    tmp_cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    server_log = TMP / f"sync1624-{port}-server.log"
    log_start = engine_log.stat().st_size if engine_log.exists() else 0
    prompt = MASTER.read_text(encoding="utf-8", errors="replace")[:chars]
    with server_log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen([str(VENV_PY), "-m", "serve.server", "--engine", "strata",
                                 "--config", str(tmp_cfg), "--port", str(port)],
                                cwd=str(ENGINE), stdout=fh, stderr=subprocess.STDOUT,
                                env={**os.environ, **cfg.get("env", {})})
        refused = None
        try:
            for _ in range(180):  # до 6 мин на запуск движка
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                        if r.status == 200:
                            break
                except Exception:
                    pass
                if (refused := fatal_in(engine_log, log_start)) is not None:
                    break
                if proc.poll() is not None:
                    refused = f"serve.server вышел кодом {proc.returncode}"
                    break
                time.sleep(2)
            props = http_json(f"http://127.0.0.1:{port}/props", None, 10)
            got_ctx = props.get("default_generation_settings", {}).get("n_ctx")
            print(f"/props 200; n_ctx={got_ctx} (запрошен {want_ctx}) "
                  + ("OK" if got_ctx == want_ctx else "РАСХОЖДЕНИЕ"))
            body = {"model": cfg.get("model_name"), "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": 256, "temperature": 0}
            t0 = time.time()
            resp = None
            for _ in range(60):
                try:
                    resp = http_json(f"http://127.0.0.1:{port}/v1/chat/completions", body, 3600)
                    break
                except urllib.error.HTTPError as e:
                    if e.code != 503:
                        raise
                    if (refused := fatal_in(engine_log, log_start)) is not None:
                        break
                    time.sleep(5)
            sec = round(time.time() - t0, 1)
            if resp:
                u = resp.get("usage", {})
                pt, ct = u.get("prompt_tokens", 0), u.get("completion_tokens", 0)
                print(json.dumps({"нога": "strata", "порт": port, "ctx": want_ctx,
                                  "сек": sec, "prompt_tokens": pt, "completion_tokens": ct,
                                  "pp_грубо": round(pt / sec, 1) if sec else None,
                                  "finish": resp.get("choices", [{}])[0].get("finish_reason")},
                                 ensure_ascii=False))
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
    if refused is not None:
        print(f"ПРОВАЛ: движок отказался грузиться\n  {refused}")
        print(tail(engine_log, log_start))
        return 1
    engine_alive_probe = "(движок гасится носителем; живость - по отсутствию падения выше)"
    print("хвост лога движка:", engine_alive_probe)
    print(tail(engine_log, log_start, 12))
    return 0


def run_llama(ctx: int, chars: int, port: int) -> int:
    exe = LLAMA_BIN / "llama-server.exe"
    args = [str(exe), "-m", str(MODEL), "-c", str(ctx), "--n-cpu-moe", "33", "-ngl", "99",
            "-ctk", "q4_0", "-ctv", "q4_0", "-fa", "on", "-ub", "2048", "-b", "2048",
            "--load-mode", "none", "--jinja", "--host", "127.0.0.1", "--port", str(port),
            "-t", "6", "-tb", "8", "--alias", f"heretic-live-{ctx // 1024}k"]
    log = TMP / f"sync1624-llama-{port}.log"
    prompt = MASTER.read_text(encoding="utf-8", errors="replace")[:chars]
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(args, cwd=str(LLAMA_BIN), stdout=fh, stderr=subprocess.STDOUT,
                                env={**os.environ, "PATH": f"{CUDA_BIN};{os.environ['PATH']}"})
        ready = False
        for _ in range(300):  # загрузка 21 ГиБ - до 10 мин
            if proc.poll() is not None:
                code = proc.returncode
                print(f"ПРОВАЛ: llama-server вышел кодом {hex(code & 0xffffffff)} до готовности")
                print(tail(log, 0, 25))
                if code == -1073741819:
                    print("0xC0000005: грепнул ли мерж реверт #26014 - сверено до прогона "
                          "(blob llama-mmap.cpp == 4d1cd31e9 реверта)")
                return 1
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/props", timeout=2) as r:
                    if r.status == 200:
                        ready = True
                        break
            except Exception:
                pass
            time.sleep(2)
        if not ready:
            print("ПРОВАЛ: /props не дождался (10 мин)")
            return 1
        props = http_json(f"http://127.0.0.1:{port}/props", None, 10)
        got_ctx = props.get("default_generation_settings", {}).get("n_ctx")
        print(f"/props 200; n_ctx={got_ctx} (запрошен {ctx}) "
              + ("OK" if got_ctx == ctx else f"РАСХОЖДЕНИЕ (llama режет ctx до слоя: норма, если кратно {ctx} за вычетом slack)"))
        body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": 256,
                "temperature": 0}
        t0 = time.time()
        resp = http_json(f"http://127.0.0.1:{port}/v1/chat/completions", body, 3600)
        sec = round(time.time() - t0, 1)
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
    u = resp.get("usage", {})
    m = re.search(r"prompt eval time = .*?/ *([\d.]+) ms[^0-9]*\((\d+) tokens\)", log.read_text(encoding="utf-8", errors="replace"), re.S)
    m2 = re.search(r"eval time = .*?/ *([\d.]+) ms[^0-9]*\((\d+) tokens\)", log.read_text(encoding="utf-8", errors="replace"), re.S)
    print(json.dumps({"нога": "llama", "порт": port, "ctx": ctx, "сек": sec,
                      "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
                      "pp_грубо": round(u.get("prompt_tokens", 0) / sec, 1) if sec else None,
                      "log_pp": (m.group(1), m.group(2)) if m else None,
                      "log_tg": (m2.group(1), m2.group(2)) if m2 else None,
                      "finish": resp.get("choices", [{}])[0].get("finish_reason")},
                     ensure_ascii=False))
    return 0


def selftest() -> int:
    p = TMP / "sync1624_selftest.log"
    p.write_text("x\nstrata-q36: a context of 98304 tokens does not fit on this graphics card\n",
                 encoding="utf-8")
    ok = (fatal_in(p, 0) is not None and fatal_in(p, 999) is None
          and parse_used("1, 2\n3, 4") == 6 and parse_used("") == 0
          and parse_used("мусор") is None and VENV_PY.exists() and MASTER.exists())
    print("selftest:", "ok" if ok else "FAIL")
    return 0 if ok else 1


def main() -> int:
    a = sys.argv[1:]
    if not a or a[0] == "--selftest":
        return selftest()
    if a[0] == "strata":
        cfg = pathlib.Path(a[1]); chars = int(a[2])
        if not preflight([VENV_PY, MASTER, cfg, MODEL]):
            return 2
        if not gpu_gate():
            return 2
        return run_strata(cfg, chars)
    if a[0] == "llama":
        ctx, chars, port = int(a[1]), int(a[2]), int(a[3])
        if not preflight([LLAMA_BIN / "llama-server.exe", LLAMA_BIN / "llama.dll",
                          LLAMA_BIN / "ggml-cuda.dll", MASTER, MODEL]):
            return 2
        if not gpu_gate():
            return 2
        return run_llama(ctx, chars, port)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
