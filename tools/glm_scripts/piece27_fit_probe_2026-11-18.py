#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""piece27_fit_probe: чем именно легально снимать пару холодный/тёплый на D: SSD.

Находка 18.11 07:30 (носители `abort0732-llama-server.log`, `abort0732-ssd-cw-1.err.txt`):
пара `ssd-cw` снимала не то. Первая же строка серверного лога -
`common_fit_params: failed to fit params to free device memory: n_gpu_layers already set by user
to 99, abort`: heretic-Q5_K_M (23,06 ГиБ) не влезает в 8 ГиБ VRAM, и скорость промпта падала
53,95 -> 32,78 ток/с (рабочий профиль llama 96k по памяти стенда - pp ~866-900). За 33 минуты
снято 0,70 одного заполнения; прогон пары стоил бы ~3 часа GPU и дал бы ещё одну нечитаемую пару.
Второе: измеряемый exe - `engine/third_party/llama.cpp/build/bin/llama-server.exe`, загрузчик
29.10 03:14 из gitignored-дерева, тогда как `llama_commit` носителя считается от `ROOT/llama.cpp`.
Штатный носитель сборки - `C:\\Projects\\Strata-3060Ti\\bin\\` (17.11 19:00).

Скрипт делает три вещи и НЕ считает дельт:
1) контролирует, что прогон пары остановлен (CIM по python/llama-server/strata-q36 + порт 8898);
2) печатает состав `bin/` (какие dll рядом с загрузчиком и их даты);
3) для каждого кандидата (модель, ctx, ncmoe, ub) поднимает сервер, ждёт `/health`, читает `/props`
   и печатает строки загрузки: влезло ли (`failed to fit`), сколько слоёв уехало на GPU, размер KV.
   Это occupancy-гейт: без него выбор конфигурации - гадание.

Коды: 0 - есть хотя бы одна легальная конфигурация, 1 - легальных нет, 2 - проверка не состоялась.
"""
import datetime
import json
import os
import pathlib
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = r"C:\Projects\Strata-3060Ti"
BIN = os.path.join(ROOT, "bin", "llama-server.exe")
TMP = r"E:\tmp"
PORT = 8899  # свой порт: 8898 занят штатными серверами, не пересекаемся
UA = {"User-Agent": "fit-probe-2026-11-18"}
# Легальность пары = измеренный prefill. Рабочее семейство IQ4_XS на 96k/128k даёт pp 866-900
# (память стенда 09.11), а отказавший прогон 18.11 - 33-54. Границу ставлю посередине разрыва:
# ниже 400 ток/с прогон считает состояние памяти, а не код, и в сравнение не годится.
PP_LEGAL_MIN = 400

# Кандидаты: модели с D: SSD (приказ 18.11 - только SSD).
CANDIDATES = [
    {"label": "KAT-IQ4_XS 96k ncmoe30 ub8192",
     "model": "D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf",
     "ctx": 98304, "ncmoe": 30, "ub": 8192},
    {"label": "KAT-IQ4_XS 96k ncmoe32 ub4096",
     "model": "D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf",
     "ctx": 98304, "ncmoe": 32, "ub": 4096},
]
MARKS = ("fit params", "offloaded", "load_time", "KV buffer", "kv", "n_ctx", "init: n_slots",
         "model loaded", "registered", "using", "tensor overrides", "physical device",
         "compute buffer", "mmap")


def sh(args, timeout=60):
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def hm(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%d.%m %H:%M:%S")


def liveness():
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='python.exe' OR Name='llama-server.exe' OR "
          "Name='strata-q36.exe'\" | Where-Object { $_.CommandLine -match "
          "'piece8_ssd_coldwarm|bench_dialog.py' -or $_.Name -eq 'llama-server.exe' "
          "-or $_.Name -eq 'strata-q36.exe' } | "
          "Select-Object ProcessId,Name,CommandLine | ConvertTo-Json -Compress")
    rc, out = sh(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps])
    if rc:
        return None
    text = out.strip()
    if not text:
        return []
    try:
        data = json.loads(text) if text.startswith("[") else [json.loads(text)]
    except json.JSONDecodeError as e:
        print("  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: CIM-JSON не разобран (%s): %s" % (e, text[:120]))
        return None
    return [(str(r.get("ProcessId")), r.get("Name"), (r.get("CommandLine") or "")[:110]) for r in data]


def port_free(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1)
    busy = s.connect_ex(("127.0.0.1", port)) == 0
    s.close()
    return not busy


def get_json(path, port, limit=10):
    for _ in range(limit):
        try:
            req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), headers=UA)
            with urllib.request.urlopen(req, timeout=5) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except (urllib.error.URLError, OSError, json.JSONDecodeError):
            time.sleep(2)
    return None


def health(port, proc, limit=300):
    """Ждём `/health`. Ошибку программы (TypeError и т.п.) НЕ глотаем: прежний `except Exception`
    превращал собственный дефект меры в «сервер не поднялся за 420 с» (18.11, urlopen без headers)."""
    t0 = time.time()
    last = ""
    while time.time() - t0 < limit:
        if proc.poll() is not None:
            return False, "сервер умер (rc=%s) через %.0f с" % (proc.returncode, time.time() - t0)
        try:
            req = urllib.request.Request("http://127.0.0.1:%d/health" % port, headers=UA)
            with urllib.request.urlopen(req, timeout=3) as r:
                body = r.read().decode("utf-8", "replace")
            if '"ok"' in body:
                return True, "%.0f с, ответ %s" % (time.time() - t0, body[:60])
            last = body[:60]
        except (urllib.error.URLError, OSError) as e:
            last = "%s: %s" % (type(e).__name__, e)
        time.sleep(2)
    return False, "таймаут %d с, последний ответ/ошибка: %s" % (limit, last)


def pp_probe(port, fill_tokens):
    """Замер prefill на живом сервере: /completion с промптом из master.txt.

    Нужен именно замер, а не текст лога: `failed to fit params ... abort` 18.11 оказался в логе и
    у легальной конфигурации (сервер поднялся за 6,9 с), то есть по строке лога конфигурацию
    судить нельзя. Мерило легальности - скорость промпта в токенах в секунду.
    """
    master = os.path.join(TMP, "master.txt")
    if not os.path.isfile(master):
        return None, "нет %s" % master
    text = open(master, encoding="utf-8", errors="replace").read()
    body = json.dumps({"prompt": text[:max(2000, int(fill_tokens * 4))], "n_predict": 1,
                       "cache_prompt": False, "temperature": 0}).encode("utf-8")
    t0 = time.time()
    try:
        req = urllib.request.Request("http://127.0.0.1:%d/completion" % port, data=body,
                                     headers={"Content-Type": "application/json", **UA},
                                     method="POST")
        with urllib.request.urlopen(req, timeout=1800) as r:
            ans = json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        return None, "POST /completion не удался: %s: %s" % (type(e).__name__, str(e)[:120])
    tm = ans.get("timings") or {}
    ms, tok = tm.get("prompt_ms"), ans.get("tokens_evaluated") or tm.get("prompt_n") or 0
    pp = tok / (ms / 1000.0) if ms and tok else None
    return {"pp": pp, "prompt_n": tok, "prompt_ms": ms, "wall_s": round(time.time() - t0, 1),
            "stop": ans.get("stop_reason")}, "ok"


def one(cand):
    log = pathlib.Path(TMP) / ("probe27-%s.log" % cand["ncmoe"])
    cmd = [BIN, "-m", cand["model"], "-c", str(cand["ctx"]), "--n-cpu-moe", str(cand["ncmoe"]),
           "-ngl", "99", "-ctk", "q4_0", "-ctv", "q4_0", "-fa", "on", "-ub", str(cand["ub"]),
           "-b", str(cand["ub"]), "--host", "127.0.0.1", "--port", str(PORT), "-t", "6", "-tb", "8"]
    print("== %s ==" % cand["label"])
    if not os.path.isfile(cand["model"]):
        print("  модель не найдена - кандидату не бывать")
        return None
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, cwd=os.path.dirname(BIN))
        ok, note = health(PORT, proc)
        props = get_json("/props", PORT) if ok else None
        meas, mnote = pp_probe(PORT, 8192) if ok else (None, "сервер не поднялся")
        try:
            proc.terminate()
            proc.wait(timeout=25)
        except Exception:
            proc.kill()
    time.sleep(2)
    print("  /health: %s (%s)" % ("зелёный" if ok else "НЕТ", note))
    if props:
        keep = {k: props[k] for k in ("n_ctx", "n_ctx_train", "model_path", "modalities",
                                      "slot_n_ctx", "n_ctx_seq") if k in props}
        print("  /props: %s" % json.dumps(keep, ensure_ascii=False)[:300])
    lines = [ln.strip() for ln in open(log, encoding="utf-8", errors="replace").read().splitlines()]
    fit_bad = [ln for ln in lines if "failed to fit" in ln.lower() or "abort" in ln.lower()]
    off = [ln for ln in lines if "offload" in ln.lower()]
    kv = [ln for ln in lines if "kv" in ln.lower() and ("buffer" in ln.lower() or "size" in ln.lower())]
    err = [ln for ln in lines if " ERR" in ln or "error" in ln.lower()]
    print("  строк лога: %d (%s)" % (len(lines), log))
    print("  замер prefill: %s" % (json.dumps(meas, ensure_ascii=False) if meas else "нет (%s)" % mnote))
    for name, rows in (("влезание", fit_bad), ("offload", off), ("KV", kv), ("ошибки", err[:4])):
        for ln in rows[:4]:
            print("    %-8s | %s" % (name, ln[:170]))
        if not rows:
            print("    %-8s | нет строк" % name)
    rc_ok = ok and meas and meas["pp"] and meas["pp"] >= PP_LEGAL_MIN
    verdict = ("легально: pp=%s" % ("%.1f ток/с" % meas["pp"]) if rc_ok else
               ("ОТКАЗ: pp=%s ниже границы %d" % (("%.1f" % meas["pp"]) if meas and meas["pp"] else "нет",
                                                  PP_LEGAL_MIN) if ok else
                "ОТКАЗ: сервер не поднялся"))
    print("  вердикт: %s" % verdict)
    print()
    return {"label": cand["label"], "ok": bool(rc_ok), "verdict": verdict}


def main():
    print("== 1. Контроль остановки пары ==")
    rows = liveness()
    if rows is None:
        print("  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: CIM не ответил")
        return 2
    for pid, name, cl in rows:
        print("  ЖИВОЙ pid=%-7s %-20s %s" % (pid, name, cl))
    if not rows:
        print("  процессов прогона нет")
    print("  порт 8898: %s" % ("свободен" if port_free(8898) else "ЗАНЯТ"))
    if rows:
        print("  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: прогон ещё жив - сначала остановить")
        return 2
    rc, out = sh(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total",
                  "--format=csv,noheader"])
    print("  GPU: %s" % out.strip())

    print()
    print("== 2. Носитель сборки bin/ ==")
    d = os.path.dirname(BIN)
    if not os.path.isfile(BIN):
        print("  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет %s" % BIN)
        return 2
    print("  %s: %d Б, %s" % (BIN, os.path.getsize(BIN), hm(os.path.getmtime(BIN))))
    for f in sorted(os.listdir(d)):
        p = os.path.join(d, f)
        if os.path.isfile(p):
            print("    %-32s %12d Б  %s" % (f, os.path.getsize(p), hm(os.path.getmtime(p))))
    for f in sorted(os.listdir(d)):
        if f.startswith("VERSION"):
            print("  %s:" % f)
            for ln in open(os.path.join(d, f), encoding="utf-8", errors="replace").read().splitlines():
                print("    | %s" % ln[:170])

    print()
    print("== 3. Occupancy-гейт кандидатов ==")
    res = []
    for c in CANDIDATES:
        r = one(c)
        if r:
            res.append(r)
    legal = [r for r in res if r["ok"]]
    print("== ИТОГ ==")
    for r in res:
        print("  %-58s %s" % (r["label"], r["verdict"]))
    if not legal:
        print("  легальных конфигураций нет - пару на D: в этом профиле снимать нельзя")
        return 1
    print("  первая легальная: %s" % legal[0]["label"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
