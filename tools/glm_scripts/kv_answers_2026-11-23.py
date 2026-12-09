"""kv_answers_2026-11-23.py — качество ответов при --kv-type q4_0 против q8_0 (A14 FDEC включён).

Численная мера (KL) уже снята kv_quality_2026-11-24.py на 32k. Здесь — что видно глазами:
одинаковые greedy-ответы на 4 промпта (включая вопрос по длинному фрагменту master.txt,
где KV-квантование реально влияет), два прогона сервера: q4_0 и q8_0.

Вердикт: exact / prefix-equal / difflib ratio по каждому промпту; сводка в summary.md.

    python kv_answers_2026-11-23.py [--port 8189] [--chars 40000] [--fdec 1]
"""
import argparse
import difflib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = pathlib.Path(__file__).parent
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session/kvq-answers")
PY = str(pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe"))
EXE = r"F:/tmp/sync0218-build-strata/strata-q36.exe"
MODEL = r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"


def load(name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, str(HERE / name))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def wait_health(port, proc, timeout_s):
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(3)
    return False


def ask(port, prompt, max_tokens, timeout=1200):
    body = json.dumps({"model": "probe", "max_tokens": max_tokens, "temperature": 0,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        ans = json.loads(r.read().decode("utf-8", "replace"))
    return ((ans.get("choices") or [{}])[0].get("message", {}) or {}).get("content", "")


def prompts(master):
    part = master[:40000]
    return [
        ("fib", "Напиши функцию Python, которая возвращает n-е число Фибоначчи через итерацию. Только код.", 300),
        ("deadlock", "Объясни в двух предложениях, что такое deadlock, и приведи пример.", 300),
        ("long-context",
         "Ниже фрагмент технических заметок. Ответь одним предложением: о чём этот фрагмент?\n\n---\n"
         + part, 1200),
        ("long-facts",
         "Ниже фрагмент технических заметок. Назови три конкретных термина или названия, которые в нём встречаются.\n\n---\n"
         + part, 1200),
    ]


def run_server(L, kv, port, log, fdec):
    env = {"STRATA_Q36_FDEC": "1"} if fdec else {}
    args_extra = ["--super-chunk", "8", "--fa", "-2", "--fa-tile", "4", "--mtp", "0",
                  "--prefill", "2048", "--vram-reserve-mib", "512", "--kv-type", kv]
    if fdec:
        args_extra += ["--fdec", "1"]
    cfg = L.profile(EXE, pathlib.Path(MODEL), port, log, args_extra=args_extra, att_mb=256, ctx=16384)
    cfg["args"] = cfg["args"] + ["--batch", "1"]
    c = pathlib.Path(tempfile.gettempdir()) / f"kv-answers-{port}.json"
    c.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    fh = open(log, "w", encoding="utf-8", errors="replace")
    return subprocess.Popen([PY, "-m", "serve.server", "--engine", "strata", "--config", str(c), "--port", str(port)],
                            cwd=str(L.CWD), stdout=fh, stderr=subprocess.STDOUT, env={**os.environ, **env})


def run_pass(L, kv, port, fdec, prompt_list, tag):
    log = OUT / f"server-{tag}.log"
    p = run_server(L, kv, port, log, fdec)
    try:
        if not wait_health(port, p, 1200):
            print(f"[{tag}] health: no answer — см. {log}")
            return None
        res = []
        for name, text, mt in prompt_list:
            t0 = time.time()
            a = ask(port, text, mt)
            res.append({"name": name, "answer": a, "secs": round(time.time() - t0, 1)})
            print(f"[{tag}] {name}: {len(a)} chars, {res[-1]['secs']}s")
        return res
    finally:
        p.terminate()
        try:
            p.wait(timeout=30)
        except Exception:
            p.kill()
        time.sleep(5)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8189)
    ap.add_argument("--master", default=r"E:/tmp/master.txt")
    ap.add_argument("--fdec", type=int, default=1)
    ap.add_argument("--only", default="")
    ap.add_argument("--pick", default="")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    args = a
    L = load("serve_launcher_2026-11-19.py")
    master = pathlib.Path(a.master).read_text(encoding="utf-8", errors="replace")
    pl = prompts(master)
    if a.pick:
        pl = [x for x in pl if x[0] == a.pick]
    passes = [("q4_0", "q4"), ("q8_0", "q8")]
    if a.only:
        passes = [pp for pp in passes if pp[0] == a.only]
    data = {}
    for kv, tag in passes:
        res = run_pass(L, kv, a.port, a.fdec, pl, tag)
        if res is None:
            return 2
        data[kv] = res
    if len(data) == 2:
        rows = ["| промпт | exact | prefix(80) | ratio | q4 chars | q8 chars |", "|---|---|---|---|---|---|"]
        for i, (name, _, _) in enumerate(pl):
            a4, a8 = data["q4_0"][i]["answer"], data["q8_0"][i]["answer"]
            exact = a4.strip() == a8.strip()
            pref = a4.strip()[:80] == a8.strip()[:80]
            ratio = difflib.SequenceMatcher(None, a4, a8).ratio()
            rows.append(f"| {name} | {'да' if exact else 'нет'} | {'да' if pref else 'нет'} | "
                        f"{ratio:.3f} | {len(a4)} | {len(a8)} |")
            (OUT / f"answer-{name}-q4.txt").write_text(a4, encoding="utf-8")
            (OUT / f"answer-{name}-q8.txt").write_text(a8, encoding="utf-8")
        summary = "\n".join(rows)
        (OUT / "summary.md").write_text("# KV-качество: ответы q4_0 против q8_0 (KAT IQ4_XS, FDEC, ctx 16384)\n\n"
                                        + summary + "\n", encoding="utf-8")
        print(summary)
    (OUT / "results.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
