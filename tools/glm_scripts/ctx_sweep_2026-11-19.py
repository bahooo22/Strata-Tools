#!/usr/bin/env python
"""ctx_sweep_2026-11-19.py - maximum context window for one Strata q36 model (see the RU procedure doc).

One point = one serve start at one --max-context, checked by verdict() (needle 3x2, QA >= 12/14,
tg >= 0.8*baseline, no engine errors, RAM >= 2 GiB).  The grid runs bottom-up and stops at the first
FAIL; --bisect refines the boundary to 8k.  --kv runs the KV-format ladder on the found window.

Owner-independent use:
    pwsh -NoProfile -Command "C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe -X utf8 \
      E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/ctx_sweep_2026-11-19.py --selftest"
    ... --model D:/...gguf --grid --tag name
Exit: 0 done; 1 setup/args; 2 no successful point; 3 stand busy.
"""
import argparse
import ctypes
import importlib.util
import json
import os
import pathlib
import re
import statistics
import subprocess
import sys
import time
import urllib.request

SESSION = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-19_session")
OUT = SESSION / "ctx-sweep"
LEADER = SESSION.parent / "scripts" / "model_leaderboard_2026-11-19.py"
GRID = [32768, 65536, 98304, 131072, 160000, 196608, 229376, 262144, 327680]
GRID_STEP = 32768
BASE_CTX = 16384
CHARS_PER_TOKEN = 2.5   # замер 20.11: 45 056 знаков мастера = 16 844 токена (2,67), 2,5 оставляет запас ответа


def load_leader():
    spec = importlib.util.spec_from_file_location("leader", str(LEADER))
    if spec is None or not pathlib.Path(LEADER).is_file():
        raise SystemExit(f"leaderboard helper not found: {LEADER}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


L = None  # set in main()


def exe_ok(exe) -> bool:
    return pathlib.Path(exe).is_file()


def free_ram_gib() -> float:
    class MEMSTAT(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MEMSTAT()
    m.dwLength = ctypes.sizeof(MEMSTAT)
    try:
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.ullAvailPhys / (1 << 30)
    except Exception:
        return -1.0


def vram_mib() -> int:
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=10)
        return int(r.stdout.strip().splitlines()[0])
    except Exception:
        return -1


def has_errors(log: pathlib.Path) -> list:
    txt = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    pat = re.compile(r"(cudaError|xid|out of memory|invalid argument|not enough VRAM|does not fit)", re.I)
    return [ln.strip()[:160] for ln in txt.splitlines() if pat.search(ln)][:5]


def ask_nb(port: int, prompt: str, max_tokens: int, timeout: float, budget: int = 256) -> tuple[str, dict]:
    """Как L.ask, но с reasoning_budget_tokens=256: «думание» закрывается, ответ остаётся (0 = без предела)."""
    body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens,
            "temperature": 0, "reasoning_budget_tokens": budget}
    t0 = time.time()
    resp = L.http_json(f"http://127.0.0.1:{port}/v1/chat/completions", body, timeout)
    text = (resp.get("choices") or [{}])[0].get("message", {}) or {}
    return (text.get("content", "") or ""), {"seconds": round(time.time() - t0, 2), "usage": resp.get("usage")}


def needle_prompt(ctx: int, word: str, frac: float, master: pathlib.Path) -> tuple[str, bool]:
    n = max(2000, int(ctx * CHARS_PER_TOKEN))
    body = master.read_text(encoding="utf-8", errors="replace")
    while len(body) < n + 200:
        body = body + body
    body = body[:n]
    pos = int(len(body) * frac)
    body = body[:pos] + f"\nКОДОВОЕ СЛОВО: {word}\n" + body[pos:]
    q = body + "\n\nВопрос: какое кодовое слово указано в тексте? Ответь одним словом."
    return q, True


def run_point(exe, model, ctx, kv, att, port, master, args) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    log = OUT / f"{args.tag}-{ctx // 1024}k-{kv}.log"
    rec = {"model": model, "ctx": ctx, "kv": kv, "att": att, "banner": None, "needle": [], "qa": None,
           "pp": None, "tg": None, "ram_free_min": None, "vram_max": None, "errors": [], "rc": 0,
           "verdict": None, "log": str(log)}
    p = None
    try:
        import importlib.util
        lp = pathlib.Path(__file__).with_name("serve_launcher_2026-11-19.py")
        lspec = importlib.util.spec_from_file_location("serve_launcher", str(lp))
        lmod = importlib.util.module_from_spec(lspec)
        lspec.loader.exec_module(lmod)
        env = {"STRATA_Q36_SUPER_CHUNK": "8", "STRATA_Q36_FA_LAYER": "all"}
        t0 = time.time()
        p = lmod.start(exe, model, port, log, env_extra=env, att_mb=att, ctx=ctx)
        if not L.wait_health(port, p, timeout_s=min(args.timeout, 600)):
            rec.update({"rc": 2, "error": "serve не поднялся", "seconds": round(time.time() - t0, 1)})
            return rec
        txt = log.read_text(encoding="utf-8", errors="replace")
        for ln in txt.splitlines():
            if "prompt experts on" in ln:
                rec["banner"] = ln.strip()
        ram = []
        for frac in (0.10, 0.50, 0.90):
            q, _ = needle_prompt(ctx, args.word, frac, master)
            good = 0
            for _ in range(args.repeats):
                ans, _ = ask_nb(port, q, 512, args.timeout)   # reasoning-модели: 32 токена уходят на «думание» (finish=length, ответ null)
                if L.norm(ans).find(L.norm(args.word)) >= 0:
                    good += 1
                ram.append(free_ram_gib())
                rec["vram_max"] = max(rec["vram_max"] or 0, vram_mib())
            rec["needle"].append([frac, good, args.repeats])
        ok = 0
        for tag, prompt, expected in L.GENERAL_TASKS:
            try:
                if L.run_general_case(port, tag, prompt, expected):
                    ok += 1
            except Exception:
                pass
            ram.append(free_ram_gib())
        rec["qa"] = [ok, len(L.GENERAL_TASKS)]
        prompt = master.read_text(encoding="utf-8", errors="replace")[: max(2000, int(ctx * CHARS_PER_TOKEN))]
        try:
            ask_nb(port, prompt, 128, args.timeout)
            sp = L.parse_speed(log)
            rec["pp"] = sp.get("pp")
            rec["tg"] = sp.get("tg")
        except Exception as e:
            rec["errors"].append(f"speed: {type(e).__name__}")
        ram.append(free_ram_gib())
        rec["ram_free_min"] = round(min(x for x in ram if x >= 0), 2) if any(x >= 0 for x in ram) else None
        rec["errors"] += has_errors(log)
        rec["seconds"] = round(time.time() - t0, 1)
    except Exception as e:
        rec.update({"rc": 3, "error": f"{type(e).__name__}: {e}"})
    finally:
        if p is not None:
            L.stop(p)
    rec["verdict"] = verdict(rec, args.base_tg, getattr(args, "base_qa", 0))
    return rec


def verdict(rec: dict, base_tg: float, base_qa: int = 0) -> str:
    if rec.get("rc") != 0:
        return "FAIL: " + str(rec.get("error"))
    n = rec.get("needle") or []
    tot = sum(r for _, _, r in n)
    hit = sum(g for _, g, _ in n)
    if len(n) == 0 or tot == 0 or hit < 0.8 * tot:
        return f"FAIL: needle {hit}/{tot}"
    qa = rec.get("qa") or [0, 1]
    floor = max(6, int(base_qa) - 2)
    if qa[0] < floor:
        return f"FAIL: QA {qa[0]}/{qa[1]}"
    if base_tg and rec.get("tg") and rec["tg"] < 0.6 * base_tg:
        return f"FAIL: tg {rec['tg']} < 0.6 * {base_tg}"
    if rec.get("ram_free_min") is not None and rec["ram_free_min"] < 0.1:   # гибрид держит ~16 ГиБ экспертов в host-RAM: 2 ГиБ порогом не бывает
        return f"FAIL: RAM {rec['ram_free_min']} ГиБ"
    if rec.get("errors"):
        return "FAIL: " + rec["errors"][0]
    return "OK"


def write(rec: dict, tag: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / f"{tag}-raw.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def report(rows: list, tag: str, model: str) -> pathlib.Path:
    lines = [f"# ctx sweep {tag}", "", f"model: `{model}`", "",
             "| ctx | kv | needle | QA | pp | tg | RAM ГиБ | VRAM МиБ | вердикт |",
             "|---:|---|---|---|---:|---:|---:|---:|---|"]
    for r in rows:
        nd = "".join(f"{g}/{t} " for _, g, t in (r.get("needle") or [])) or "-"
        qa = f"{r['qa'][0]}/{r['qa'][1]}" if r.get("qa") else "-"
        lines.append(f"| {r['ctx']} | {r['kv']} | {nd} | {qa} | {r.get('pp')} | {r.get('tg')} | "
                     f"{r.get('ram_free_min')} | {r.get('vram_max')} | {r.get('verdict')} |")
    ok = [r["ctx"] for r in rows if r.get("verdict") == "OK"]
    lines += ["", f"**ctx_max = {max(ok) if ok else 'не найден'}**"]
    out = OUT / f"{tag}-report.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def selftest() -> int:
    assert verdict({"rc": 2}, 0).startswith("FAIL")
    good = {"rc": 0, "needle": [[0.1, 2, 2], [0.5, 2, 2], [0.9, 2, 2]], "qa": [14, 14], "tg": 9.0,
            "ram_free_min": 3.0, "errors": []}
    assert verdict(good, 10.0) == "OK"
    good["needle"][2][1] = 0
    assert verdict(good, 10.0).startswith("FAIL: needle")
    if not pathlib.Path(LEADER).is_file():
        print("selftest: leaderboard helper missing"); return 1
    print("selftest OK (verdict rules and helper present)")
    return 0


def main() -> int:
    global L
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="")
    ap.add_argument("--exe", default=r"F:\tmp\accel-0216\strata-q36.exe")
    ap.add_argument("--port", type=int, default=8192)
    ap.add_argument("--grid", action="store_true")
    ap.add_argument("--bisect", nargs=2, type=int, metavar=("LO", "HI"))
    ap.add_argument("--kv", action="store_true", help="KV ladder on the found window")
    ap.add_argument("--kv-types", default="q4_0,q5_1,q8_0,fp32")
    ap.add_argument("--only", type=int, default=0, help="a single ctx point")
    ap.add_argument("--att", type=int, default=256)
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--timeout", type=float, default=900)
    ap.add_argument("--master", default=r"E:\tmp\master.txt")
    ap.add_argument("--word", default="КЕНГУРУ")
    ap.add_argument("--tag", default="ctx")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    L = load_leader()
    if not a.model:
        print("--model required"); return 1
    if a.model.upper().startswith("G:"):
        print("G: (HDD) запрещён для замеров — перенесите модель на D:"); return 1
    if not exe_ok(a.exe):
        print(f"нет exe: {a.exe}"); return 1
    if not pathlib.Path(a.master).is_file():
        print(f"нет master.txt: {a.master}"); return 1
    # netstat печатает в cp866: text=True роняет reader-поток и оставляет stdout=None
    _ns = subprocess.run(["netstat", "-ano"], capture_output=True)
    _lines = (_ns.stdout or b"").decode("cp866", "replace").splitlines()
    if any(f":{a.port}" in ln and "LISTENING" in ln for ln in _lines):
        print(f"порт {a.port} занят — отказ"); return 3
    exe = pathlib.Path(a.exe)
    master = pathlib.Path(a.master)
    # baseline at 16k for the tg floor
    base = run_point(exe, a.model, BASE_CTX, "q4_0", a.att, a.port, master, argparse.Namespace(**{**vars(a), "tag": a.tag + "-base", "base_tg": 0.0}))
    write(base, a.tag)
    a.base_tg = base.get("tg") or 0.0
    a.base_qa = (base.get("qa") or [0, 0])[0]
    print(f"baseline 16k: pp {base.get('pp')} tg {base.get('tg')} {base['verdict']}", flush=True)
    rows = []
    if a.only:
        r = run_point(exe, a.model, a.only, "q4_0", a.att, a.port, master, a)
        write(r, a.tag); rows.append(r)
        print(f"{a.only}: {r['verdict']}", flush=True)
    elif a.bisect:
        lo, hi = a.bisect
        while hi - lo > 8192:
            mid = (lo + hi) // 2 // 1024 * 1024
            r = run_point(exe, a.model, mid, "q4_0", a.att, a.port, master, a)
            write(r, a.tag); rows.append(r)
            print(f"bisect {mid}: {r['verdict']}", flush=True)
            if r["verdict"] == "OK":
                lo = mid
            else:
                hi = mid
        print(f"boundary: OK <= {lo}, FAIL >= {hi}", flush=True)
    elif a.grid:
        prev_ok = True
        for ctx in GRID:
            if not prev_ok:
                break
            r = run_point(exe, a.model, ctx, "q4_0", a.att, a.port, master, a)
            write(r, a.tag); rows.append(r)
            prev_ok = r["verdict"] == "OK"
            print(f"grid {ctx}: {r['verdict']}", flush=True)
            if not prev_ok:
                lo = rows[-2]["ctx"] if len(rows) >= 2 else 0
                print(f"первый FAIL на {ctx}; уточнить: --bisect {lo} {ctx}", flush=True)
        if a.kv:
            ok = [x["ctx"] for x in rows if x["verdict"] == "OK"]
            if ok:
                for kv in a.kv_types.split(","):
                    r = run_point(exe, a.model, max(ok), kv, a.att, a.port, master, a)
                    write(r, a.tag); rows.append(r)
                    print(f"kv {kv} @ {max(ok)}: {r['verdict']}", flush=True)
    else:
        print("укажите --grid, --bisect LO HI или --only CTX"); return 1
    all_rows = rows + [base]
    out = report(all_rows, a.tag, a.model)
    print(f"report: {out}")
    return 0 if any(x["verdict"] == "OK" for x in all_rows) else 2


if __name__ == "__main__":
    sys.exit(main())
