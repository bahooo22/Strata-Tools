#!/usr/bin/env python
"""inkling_general30.py — MMLU 30 + ARC 30 для Inkling тем же выбором, что general_bench (seed 11)."""
import argparse, csv, json, os, random, re, subprocess, sys, tempfile, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inkling_bench as ib

DATA = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-07_session/bench_new/data"

def pick(txt):
    m = re.search(r"(?i)(?:answer|ответ)\s*[:\-]?\s*\(?([A-D])\)?", txt)
    if not m: m = re.search(r"\b([A-D])\b", txt)
    return m.group(1).upper() if m else "?"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True); ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--tag", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--gen", type=int, default=96); ap.add_argument("--limit", type=int, default=30)
    a = ap.parse_args()
    out = os.path.abspath(a.out); os.makedirs(out, exist_ok=True)
    port = ib.free_port()
    cfg = {"exe": ib.EXE, "cwd": os.path.dirname(ib.EXE),
           "args": ["--serve", "--native", a.model, "--max-context", "32768", "--parallel", "1"],
           "tokenizer": a.tokenizer, "model_name": a.tag, "arch": "inkling2_loop",
           "lib_dirs": [os.path.dirname(ib.EXE), ib.CUDA], "log": os.path.join(out, f"{a.tag}-engine.log"),
           "port": port, "lazy_load": False, "min_free_vram_mib": 0}
    cfgp = os.path.join(tempfile.gettempdir(), f"inkgen-{port}.json")
    json.dump(cfg, open(cfgp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    env = {**os.environ, "PATH": ib.CUDA + os.pathsep + os.environ.get("PATH", "")}
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", cfgp, "--port", str(port)],
                         cwd=ib.TERMINAL, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not ib.wait(port, 300): print("serve did not start"); return 2
        rnd = random.Random(11)
        rows = []
        files = sorted(__import__("pathlib").Path(DATA, "mmlu_csv").glob("*_test.csv"))
        rnd.shuffle(files)
        per = max(1, a.limit // max(1, len(files)))
        n = 0
        for f in files:
            if n >= a.limit: break
            items = list(csv.reader(open(f, encoding="utf-8", newline="")))
            for it in items[:per]:
                if len(it) < 6: continue
                q, A, B, C, D, key = it[:6]
                prompt = ("Вопрос: %s\nA) %s\nB) %s\nC) %s\nD) %s\n\nОтветь одной буквой (A, B, C или D)." % (q,A,B,C,D))
                txt, dt, _u = ib.ask(port, prompt, a.gen)
                got = pick(txt); ok = got == key.strip().upper(); n += 1
                rows.append({"suite":"mmlu","subject":f.stem.replace("_test",""),"ok":ok,"got":got,"gold":key.strip().upper(),"head":txt[:80]})
                print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
                if n >= a.limit: break
        arc = []
        for name in ("ARC-Easy-Test.jsonl","ARC-Challenge-Test.jsonl"):
            path = os.path.join(DATA,"arc",name)
            if not os.path.isfile(path): continue
            items = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
            rnd.shuffle(items)
            for it in items[: a.limit // 2]:
                ch = it["question"]["choices"]; key = it["answerKey"]
                opts = [(c["label"], c["text"]) for c in ch]
                prompt = it["question"]["stem"] + "\n" + "\n".join(f"{l}) {t}" for l,t in opts) + "\nAnswer with one letter."
                txt, dt, _u = ib.ask(port, prompt, a.gen)
                got = pick(txt); arc.append({"suite":"arc","ok":got==key,"got":got,"gold":key,"head":txt[:80]})
                print(json.dumps(arc[-1], ensure_ascii=False), flush=True)
        with open(os.path.join(out, f"{a.tag}-general30.jsonl"), "w", encoding="utf-8") as fh:
            for r in rows + arc: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(json.dumps({"tag":a.tag,"mmlu":sum(r["ok"] for r in rows),"mmlu_n":len(rows),
                          "arc":sum(r["ok"] for r in arc),"arc_n":len(arc)}))
        return 0
    finally:
        p.terminate()
        try: p.wait(timeout=60)
        except Exception: p.kill()

if __name__ == "__main__":
    raise SystemExit(main())
