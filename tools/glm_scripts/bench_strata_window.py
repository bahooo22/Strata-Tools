"""Лесенка Страты на 0.2.8: окно × резерв, 3 повтора, медиана.

Запускает serve/server.py с временным конфигом на основе IQ4_XS, ждёт загрузку, шлёт три
пары (pp на длинном промпте, tg на 256 токенов), гасит сервер.

    python bench_strata_window.py --ctx 2048,4096,16384,24576,32768 --reserve 768 --repeats 3
"""
from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti-Win")
STRATA = pathlib.Path(r"E:\eXample\Documents\Source\Github\Fork\Strata")
PY = STRATA / ".venv" / "Scripts" / "python.exe"
BASE_CFG = ROOT / "config" / "strata-hauhaucs-iq4xs.json"


def http(url: str, body: dict | None, timeout: int) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def run_point(ctx: int, reserve: int, repeats: int, port: int, kv_type: str = "", mtp: int = -1,
              model_path: str = "", pack: str = "", draft_vocab: int = -1) -> dict:
    cfg = json.loads(BASE_CFG.read_text(encoding="utf-8"))
    args = [a for a in cfg["args"]]
    if model_path:
        for i, a in enumerate(args):
            if a == "--native":
                args[i + 1] = model_path
        cfg["model_name"] = pathlib.Path(model_path).stem.lower()[:40]
    if pack:
        cfg["tokenizer"] = pack
    for i, a in enumerate(args):
        if a == "--max-context":
            args[i + 1] = str(ctx)
    if "--vram-reserve-mib" not in args:
        args += ["--vram-reserve-mib", str(reserve)]
    else:
        args[args.index("--vram-reserve-mib") + 1] = str(reserve)
    cfg["args"] = args
    if kv_type:
        if "--kv-type" in args:
            args[args.index("--kv-type") + 1] = kv_type
        else:
            args += ["--kv-type", kv_type]
    if mtp >= 0:
        if "--mtp" in args:
            args[args.index("--mtp") + 1] = str(mtp)
        else:
            args += ["--mtp", str(mtp)]
    if draft_vocab >= 0:
        if "--draft-vocab" in args:
            args[args.index("--draft-vocab") + 1] = str(draft_vocab)
        else:
            args += ["--draft-vocab", str(draft_vocab)]
    cfg["port"] = port
    tmp = ROOT / "config" / f"_bench-{ctx}-{reserve}.json"
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    log = pathlib.Path(r"E:\tmp") / f"strata-window-{ctx}-{reserve}.log"
    cmd = [str(PY), str(STRATA / "serve" / "server.py"), "--engine", "strata", "--config", str(tmp),
           "--port", str(port)]
    env = dict(**__import__("os").environ)
    env["PATH"] = r"F:\CUDA\cuda-13.3\bin;" + env.get("PATH", "")
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env)
    res: dict = {"ctx": ctx, "reserve": reserve}
    try:
        boot = time.time()
        ok = False
        while time.time() - boot < 420:
            if proc.poll() is not None:
                break
            try:
                http(f"http://127.0.0.1:{port}/health", None, 2)
                ok = True
                break
            except Exception:
                time.sleep(2)
        res["loaded"] = ok
        if not ok:
            res["fail_tail"] = log.read_text(encoding="utf-8", errors="replace").splitlines()[-3:]
            return res
        para = ("Локальная модель считает токены на своём железе и не отправляет данные наружу. "
                "Ответ приходит медленнее облака, зато работает без сети и без подписки. ")
        target = 800 if ctx <= 4096 else 1500
        prompt = para * max(8, target // 50)
        http(f"http://127.0.0.1:{port}/v1/chat/completions",
             {"model": cfg.get("model_name", "m"), "messages": [{"role": "user", "content": "привет"}],
              "max_tokens": 8, "temperature": 0,
              "chat_template_kwargs": {"enable_thinking": False}}, 1200)
        pps, tgs = [], []
        for _ in range(repeats):
            time.sleep(3)
            d0 = http(f"http://127.0.0.1:{port}/v1/chat/completions",
                      {"model": cfg.get("model_name", "m"), "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": 1, "temperature": 0,
                       "chat_template_kwargs": {"enable_thinking": False}}, 1800)
            pp = (d0.get("timings") or {}).get("prompt_per_second")
            d1 = http(f"http://127.0.0.1:{port}/v1/chat/completions",
                      {"model": cfg.get("model_name", "m"), "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": 256, "temperature": 0,
                       "chat_template_kwargs": {"enable_thinking": False}}, 1800)
            tg = (d1.get("timings") or {}).get("predicted_per_second")
            if pp:
                pps.append(pp)
            if tg:
                tgs.append(tg)
        res["pp_all"] = [round(x, 2) for x in pps]
        res["tg_all"] = [round(x, 2) for x in tgs]
        res["pp"] = round(statistics.median(pps), 2) if pps else None
        res["tg"] = round(statistics.median(tgs), 2) if tgs else None
        res["boot_s"] = round(time.time() - boot, 1)
        return res
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
        # движок мог остаться отдельным процессом
        subprocess.run(["taskkill", "/F", "/IM", "strata-q36.exe"], capture_output=True, text=True)
        try:
            tmp.unlink()
        except OSError:
            pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ctx", default="2048,4096,16384,24576,32768")
    ap.add_argument("--reserve", type=int, default=768)
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--port", type=int, default=8082)
    ap.add_argument("--kv-type", default="", help="q8_0 (по умолчанию fp32)")
    ap.add_argument("--mtp", type=int, default=-1, help="число драфтов (0 — выключить)")
    ap.add_argument("--model", default="", help="путь к GGUF (иначе IQ4_XS из конфига)")
    ap.add_argument("--pack", default="", help="каталог токенизатора (по умолчанию из конфига)")
    ap.add_argument("--draft-vocab", type=int, default=-1, help="--draft-vocab N для MTP-драфта")
    a = ap.parse_args()
    suffix = ("-" + a.kv_type if a.kv_type else "") + (f"-mtp{a.mtp}" if a.mtp >= 0 else "")
    if a.model:
        suffix += "-" + pathlib.Path(a.model).stem[:20]
    out = pathlib.Path(r"E:\tmp") / f"strata-window-reserve{a.reserve}{suffix}.jsonl"
    print(f"{'ctx':>6} {'pp':>8} {'tg':>7} {'boot_s':>7}")
    with out.open("a", encoding="utf-8") as fh:
        for ctx in [int(x) for x in a.ctx.split(",") if x.strip()]:
            r = run_point(ctx, a.reserve, a.repeats, a.port, a.kv_type, a.mtp, a.model, a.pack, a.draft_vocab)
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            fh.flush()
            print(f"{ctx:>6} {str(r.get('pp')):>8} {str(r.get('tg')):>7} {str(r.get('boot_s')):>7} "
                  f"{'' if r.get('loaded') else 'FAIL ' + str(r.get('fail_tail'))}")
    print(f"журнал: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
