"""Smoke-чекер старта окна 160k/256k: поднять сервер (или подключиться), собрать строки старта, дать вердикт.

    python smoke_ctx_window.py --cfg kat-iq4xs-160k
    python smoke_ctx_window.py --cfg kat-iq4xs-256k          # сам выставит STRATA_Q36_NO_MMQ=1
    python smoke_ctx_window.py --cfg kat-iq4xs-160k --dry-run
    python smoke_ctx_window.py --selftest                     # без сети и GPU, на реальных логах harness/logs

Запуск — через harness/gateway/launcher.py (`Launcher._cmd`: venv python + serve/server.py + конфиг), но
процесс держим своим Popen: `Launcher.launch/stop` на таймауте делает `taskkill /IM strata-q36.exe` и убил бы
чужой сервер. Строки движка server.py пишет в log из конфига (append, `[strata] … engine started`), ready и
ошибки — в gateway-launch-<slug>.log (stdout сервера).

Вердикт: ok (S >= 5), tight (S 1..4), fail (S=0, нет строк context/hybrid/warmed, процесс вышел, OOM),
already_running (порт уже слушает — только /health и /props, ничего не запускаем).
Коды возврата: 0 — ok/already_running, 1 — tight, 2 — fail/ошибка конфига.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.request

ROOT_DEFAULT = r"C:\Projects\Strata-3060Ti"
CUDA_BIN = r"F:\CUDA\cuda-13.3\bin"
CTX_RE = re.compile(r"context (\d+) cells.*?([0-9.]+) GiB of VRAM free")
HYB_RE = re.compile(r"hybrid experts: (\d+) of (\d+) per layer in VRAM")
WARM_RE = re.compile(r"warmed up in ([0-9.]+) s")
STAGE_RE = re.compile(r"\(([0-9.]+) GiB staging\)")
EXPERTS_RE = re.compile(r"prompt experts on (MMQ \(int8\)|the native grouped kernels)")
READY_RE = re.compile(r"ready: http://127\.0\.0\.1:(\d+)/v1")
OOM = ("not enough VRAM left for the hybrid experts", "out of memory: expert")


def load_cfg(cfg: str, root: pathlib.Path) -> dict:
    p = pathlib.Path(cfg)
    if not p.is_file():
        p = root / "harness" / "config" / ("strata-%s.json" % cfg)
    if not p.is_file():
        raise ValueError("конфиг не найден: %s" % cfg)
    with open(p, "r", encoding="utf-8") as f:
        c = json.load(f)
    args = c.get("args") or []
    ctx = 0
    for i, a in enumerate(args):
        if a == "--max-context" and i + 1 < len(args):
            ctx = int(args[i + 1])
    slug = p.stem[len("strata-"):] if p.stem.startswith("strata-") else p.stem
    return {"path": str(p), "slug": slug, "port": int(c.get("port") or 8082), "model": c.get("model_name") or slug,
            "ctx": ctx, "log": c.get("log") or "", "exe": c.get("exe") or "", "cwd": c.get("cwd") or "",
            "raw": c}


def tail_after_last_start(text: str) -> str:
    i = text.rfind("engine started")
    if i < 0:
        return text
    j = text.rfind("\n", 0, i)
    return text[j + 1:] if j >= 0 else text[i:]


def parse_log(text: str) -> dict:
    t = tail_after_last_start(text)
    out = {"ctx_cells": None, "vram_free_gib": None, "s": None, "ne": None, "warmed_s": None,
           "staging_gib": None, "experts": None, "ready": None, "oom": False}
    m = CTX_RE.search(t)
    if m:
        out["ctx_cells"], out["vram_free_gib"] = int(m.group(1)), float(m.group(2))
    m = HYB_RE.search(t)
    if m:
        out["s"], out["ne"] = int(m.group(1)), int(m.group(2))
    m = WARM_RE.search(t)
    if m:
        out["warmed_s"] = float(m.group(1))
    m = STAGE_RE.search(t)
    if m:
        out["staging_gib"] = float(m.group(1))
    m = EXPERTS_RE.search(t)
    if m:
        out["experts"] = "MMQ" if m.group(1).startswith("MMQ") else "native"
    m = READY_RE.search(text)
    if m:
        out["ready"] = int(m.group(1))
    out["oom"] = any(x in t for x in OOM)
    return out


def verdict(parsed: dict, exited: bool, already: bool) -> str:
    if already:
        return "already_running"
    if exited or parsed["oom"]:
        return "fail"
    if parsed["ctx_cells"] is None or parsed["s"] is None or parsed["warmed_s"] is None:
        return "fail"
    if parsed["s"] <= 0:
        return "fail"
    return "ok" if parsed["s"] >= 5 else "tight"


def http_json(url: str, timeout: float = 10.0):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def health(port: int, timeout: float = 1.0) -> bool:
    try:
        http_json("http://127.0.0.1:%d/health" % port, timeout)
        return True
    except Exception:
        return False


def wake(port: int, model: str, timeout: float) -> str:
    """Один запрос на 1 токен: в профиле с lazy_load движок поднимается именно им.

    Без него smoke ждёт строки старта (context/hybrid/warmed) вхолостую: сервер готов, а движок
    ещё не запущен, и вердикт fail ничего не говорит о сборке.
    """
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": "ok"}],
                       "max_tokens": 1, "temperature": 0}).encode()
    req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port, data=body,
                                 headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as r:
            r.read()
        return "ok"
    except Exception as e:
        return "%s: %s" % (type(e).__name__, e)


def read_tail(path: pathlib.Path, off: int = 0, limit: int = 2 << 20) -> str:
    try:
        size = path.stat().st_size
    except OSError:
        return ""
    start = off if size >= off else 0
    try:
        with open(path, "rb") as f:
            f.seek(max(0, size - limit) if off == 0 else start)
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def env_for(slug: str, extra_env) -> dict:
    env = dict(os.environ)
    env["PATH"] = CUDA_BIN + ";" + env.get("PATH", "")
    env["STRATA_Q36_SUPER_CHUNK"] = "4"
    if "256k" in slug:
        env["STRATA_Q36_NO_MMQ"] = "1"
    for kv in extra_env:
        k, _, v = kv.partition("=")
        env[k] = v
    return env


def launch_cmd(root: pathlib.Path, slug: str, cfg_path: pathlib.Path, port: int):
    sys.path.insert(0, str(root / "harness" / "gateway"))
    import launcher  # noqa: E402  (harness/gateway/launcher.py — тот же путь запуска, что у live/gateway)
    prof = {"engine": "strata", "config": str(cfg_path), "port": port}
    # _cmd отдаёт trio (cmd, cwd, env): env живёт в конфиге движка, и без него профиль стартовал бы
    # без FA/super — те же окна, но другие цифры.
    return launcher.Launcher({"profiles": {slug: prof}}, cfg_path.parent)._cmd(slug, prof)


def run(a, root: pathlib.Path):
    c = load_cfg(a.cfg, root)
    port = a.port or c["port"]
    base = {"cfg": c["slug"], "config": c["path"], "port": port, "ctx_expected": c["ctx"], "model": c["model"]}

    # 1) сервер уже слушает — только /health + /props, ничего не запускаем
    if health(port):
        props = None
        try:
            props = http_json("http://127.0.0.1:%d/props" % port)
        except Exception as e:
            props = {"error": "%s: %s" % (type(e).__name__, e)}
        parsed = parse_log(read_tail(pathlib.Path(c["log"])) if c["log"] else "")
        print(json.dumps({**base, "verdict": "already_running", "already_running": True, "pid": None,
                          "kept": False, "params": parsed, "props": props, "log": c["log"]},
                         ensure_ascii=False))
        return 0

    # 2) запуск через launcher._cmd + свой Popen (без taskkill по имени)
    cmd, cwd, prof_env = launch_cmd(root, c["slug"], pathlib.Path(c["path"]), port)
    glog = root / "harness" / "logs" / ("gateway-launch-%s.log" % c["slug"])
    glog.parent.mkdir(parents=True, exist_ok=True)
    start_off = 0
    try:
        start_off = pathlib.Path(c["log"]).stat().st_size if c["log"] else 0
    except OSError:
        pass
    env = env_for(c["slug"], a.env)
    env.update(prof_env)
    with open(glog, "w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=fh, stderr=subprocess.STDOUT, env=env)
    t0 = time.time()
    parsed, exited = {}, False
    woke = None
    while True:
        if proc.poll() is not None:
            exited = True
            parsed = parse_log(read_tail(pathlib.Path(c["log"]), start_off) if c["log"] else "")
            break
        h = health(port)
        text = read_tail(pathlib.Path(c["log"]), start_off) if c["log"] else ""
        parsed = parse_log(text)
        if h and woke is None and parsed["ctx_cells"] is None and c["raw"].get("lazy_load") is True:
            woke = wake(port, c["model"], max(60.0, a.timeout))
            continue
        if h and parsed["ctx_cells"] is not None and parsed["s"] is not None and parsed["warmed_s"] is not None:
            break
        if time.time() - t0 > a.timeout:
            break
        time.sleep(1.0)
    boot = round(time.time() - t0, 1)
    v = verdict(parsed, exited, already=False)
    stopper = None
    if v == "fail":
        stopper = proc
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
    elif a.stop:
        stopper = proc
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
    rec = {**base, "verdict": v, "already_running": False, "pid": proc.pid if stopper is None else None,
           "kept": stopper is None, "boot_s": boot, "wake": woke, "params": parsed, "log": c["log"],
           "gateway_log": str(glog), "env": {k: env[k] for k in ("STRATA_Q36_SUPER_CHUNK", "STRATA_Q36_NO_MMQ")
                                             if k in env}}
    if exited:
        rec["exit_code"] = proc.returncode
        rec["error"] = "процесс завершился; хвост лога: " + " | ".join(
            read_tail(glog).splitlines()[-5:])
    elif v == "fail":
        rec["error"] = "за %.0f с не собраны строки старта (context/hybrid/warmed) или S=0/OOM" % a.timeout
    print(json.dumps(rec, ensure_ascii=False))
    return 2 if v == "fail" else (1 if v == "tight" else 0)


def dry_run(a, root: pathlib.Path):
    c = load_cfg(a.cfg, root)
    port = a.port or c["port"]
    problems = []
    if not pathlib.Path(c["exe"]).is_file():
        problems.append("exe не найден: %s" % c["exe"])
    if not pathlib.Path(c["cwd"]).is_dir():
        problems.append("cwd не найден: %s" % c["cwd"])
    if not (root / "engine" / ".venv" / "Scripts" / "python.exe").is_file():
        problems.append("venv python не найден")
    if not c["log"]:
        problems.append("в конфиге нет log")
    else:
        pathlib.Path(c["log"]).parent.mkdir(parents=True, exist_ok=True)
    env = env_for(c["slug"], a.env)
    print(json.dumps({"cfg": c["slug"], "config": c["path"], "port": port, "ctx": c["ctx"],
                      "exe": c["exe"], "cwd": c["cwd"], "log": c["log"],
                      "port_busy": health(port), "env": {k: env[k] for k in ("STRATA_Q36_SUPER_CHUNK",
                                                                             "STRATA_Q36_NO_MMQ") if k in env},
                      "problems": problems, "dry_run": True}, ensure_ascii=False))
    return 2 if problems else 0


def selftest(root: pathlib.Path) -> int:
    logs = root / "harness" / "logs"
    cases_ok = [
        ("strata-kat-iq4xs-128k-att64.log", 20),
        ("strata-kat-iq4xs-96k-super-fa.log", 17),
        ("strata-kat-iq4xs-128k-att512.log", 9),
        ("strata-kat-iq4xs-128k.log", 7),
    ]
    bad = 0
    for name, want_s in cases_ok:
        p = logs / name
        if not p.is_file():
            print("ОТКАЗ: нет лога %s" % p)
            bad += 1
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        parsed = parse_log(text)
        v = verdict(parsed, exited=False, already=False)
        ok = parsed["s"] == want_s and v == "ok" and parsed["ctx_cells"] and parsed["warmed_s"] is not None
        print("%-34s S=%s warmed=%s ctx=%s -> %s" % (name, parsed["s"], parsed["warmed_s"],
                                                     parsed["ctx_cells"], v if ok else "ОТКАЗ"))
        bad += 0 if ok else 1
    if not bad:
        text = (logs / "strata-kat-iq4xs-128k-att64.log").read_text(encoding="utf-8", errors="replace")
        last = tail_after_last_start(text)
        synth = [
            ("tight S=3", last.replace("20 of 256", "3 of 256"), False, "tight"),
            ("fail S=0", last.replace("20 of 256", "0 of 256"), False, "fail"),
            ("fail без warmed", "\n".join(x for x in last.splitlines() if "warmed up" not in x), False, "fail"),
            ("fail OOM", last + "\nstrata-q36: not enough VRAM left for the hybrid experts' buffers and slots\n",
             False, "fail"),
            ("fail без context", "\n".join(x for x in last.splitlines() if "cells," not in x), False, "fail"),
            ("fail процесс вышел", last, True, "fail"),
            ("already_running", "", False, "already_running"),
        ]
        for name, t, exited, want in synth:
            v = verdict(parse_log(t), exited, already=(name == "already_running"))
            ok = v == want
            print("синтетика %-22s -> %s%s" % (name, v, "" if ok else " (ОТКАЗ, ждали %s)" % want))
            bad += 0 if ok else 1
        # ready-строка и два способа экспертов
        p = parse_log("ready: http://127.0.0.1:8090/v1\n" + last)
        print("ready: порт %s, эксперты %s -> %s" % (p["ready"], p["experts"],
                                                     "ок" if p["ready"] in (8090, 8091) and p["experts"] in ("MMQ", "native")
                                                     else "ОТКАЗ"))
        bad += 0 if p["ready"] in (8090, 8091) and p["experts"] in ("MMQ", "native") else 1
        p = parse_log(last.replace("20 of 256", "10 of 256").replace("0.80 GiB staging", "0.00 GiB staging")
                       .replace("MMQ (int8)", "the native grouped kernels"))
        print("NO_MMQ: staging %s, эксперты %s -> %s" % (p["staging_gib"], p["experts"],
                                                          "ок" if p["staging_gib"] == 0.0 and p["experts"] == "native" else "ОТКАЗ"))
        bad += 0 if p["staging_gib"] == 0.0 and p["experts"] == "native" else 1
    print("самотест: %s" % ("провален" if bad else "чисто"))
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cfg", default="kat-iq4xs-160k")
    ap.add_argument("--root", default=ROOT_DEFAULT)
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--timeout", type=float, default=300.0, help="секунд на старт и строки warmed up")
    ap.add_argument("--env", action="append", default=[], help="K=V поверх STRATA_Q36_SUPER_CHUNK/NO_MMQ")
    ap.add_argument("--stop", action="store_true", help="остановить сервер после успешного smoke")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    if a.selftest:
        return selftest(root)
    try:
        return dry_run(a, root) if a.dry_run else run(a, root)
    except (OSError, ValueError) as e:
        print(json.dumps({"cfg": a.cfg, "verdict": "fail", "error": "%s: %s" % (type(e).__name__, e)},
                         ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())
