#!/usr/bin/env python
"""inkling_bench.py — отбор Inkling-моделей: MMLU 10 + ARC 10 через serve.server (arch inkling2_loop)."""
import argparse, json, os, re, socket, subprocess, sys, tempfile, time, urllib.request

TERMINAL = r"C:/Projects/Strata-3060Ti/engine/terminal"
CUDA = r"F:/CUDA/cuda-13.3/bin"
EXE = r"G:/tmp/build-inkling/src/inkling2/strata-inkling.exe"

MMLU = [
 ("What is the capital of France?", ["Berlin","Madrid","Paris","Rome"], 2),
 ("2 + 2 * 2 = ?", ["8","6","4","2"], 1),
 ("Which gas do plants absorb from the atmosphere during photosynthesis?", ["Oxygen","Carbon dioxide","Nitrogen","Hydrogen"], 1),
 ("The Great Wall of China is located on which continent?", ["Europe","Asia","Africa","South America"], 1),
 ("Who wrote the play 'Romeo and Juliet'?", ["Charles Dickens","William Shakespeare","Leo Tolstoy","Mark Twain"], 1),
 ("Which planet is known as the Red Planet?", ["Venus","Mars","Jupiter","Mercury"], 1),
 ("What is the chemical symbol for water?", ["H2O","CO2","O2","NaCl"], 0),
 ("What is the largest mammal?", ["Elephant","Blue whale","Giraffe","Hippopotamus"], 1),
 ("In which year did World War II end?", ["1943","1944","1945","1946"], 2),
 ("What is the square root of 144?", ["10","11","12","13"], 2),
]
ARC = [
 ("A student sees the Moon during the day. Which is most likely true?", ["The Moon makes its own light","The Moon reflects sunlight","The Sun is behind the Moon","The Moon is close to Earth"], 1),
 ("Which change is a chemical change?", ["Ice melting","Wood burning","Sugar dissolving","Water boiling"], 1),
 ("Which force keeps a ball rolling on the ground from moving forever?", ["Gravity only","Friction","Magnetism","Buoyancy"], 1),
 ("A plant is kept in the dark for a week. What will most likely happen?", ["It grows faster","It turns yellow and wilts","It produces more flowers","It releases more oxygen"], 1),
 ("Which is the best evidence that air has mass?", ["A balloon inflates","A fan spins","A scale reads more for a pumped ball","A glass breaks"], 2),
 ("Which object is an insulator?", ["Copper wire","Aluminum foil","Rubber glove","Iron nail"], 2),
 ("Sound travels fastest in which medium?", ["Vacuum","Air","Water","Steel"], 3),
 ("Which process changes liquid water into vapor?", ["Condensation","Evaporation","Freezing","Melting"], 1),
 ("A magnet will attract which object?", ["Plastic ruler","Wooden pencil","Steel paper clip","Glass cup"], 2),
 ("Which is a renewable energy source?", ["Coal","Natural gas","Wind","Oil"], 2),
]

def free_port(start=8360):
    for p in range(start, start + 60):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", p)); s.close(); return p
        except OSError:
            continue
    raise RuntimeError("no free port")

def wait(port, timeout=300):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/models", timeout=3) as r:
                if r.status == 200: return True
        except Exception:
            time.sleep(2)
    return False

def ask(port, prompt, gen=64):
    body = json.dumps({"messages": [{"role": "user", "content": prompt}], "max_tokens": gen,
                       "temperature": 0, "thinking": False}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=1200) as r:
        d = json.loads(r.read().decode())
    dt = time.time() - t0
    m = (d.get("choices") or [{}])[0].get("message") or {}
    txt = m.get("content") or ""
    usage = d.get("usage", {})
    return txt, dt, usage

def pick_letter(txt, n):
    m = re.search(r"(?i)(?:answer|ответ)\s*[:\-]?\s*\(?([A-D1-4])\)?", txt)
    if not m:
        m = re.search(r"\b([A-D])\b", txt)
    if not m: return -1
    c = m.group(1).upper()
    return (ord(c) - 65) if c in "ABCD" else (int(c) - 1 if c in "1234" else -1)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--gen", type=int, default=96)
    ap.add_argument("--maxctx", type=int, default=16384)
    a = ap.parse_args()
    out = os.path.abspath(a.out); os.makedirs(out, exist_ok=True)
    port = free_port()
    cfg = {"exe": EXE, "cwd": os.path.dirname(EXE),
           "args": ["--serve", "--native", a.model, "--max-context", str(a.maxctx), "--parallel", "1"],
           "tokenizer": a.tokenizer, "model_name": a.tag, "arch": "inkling2_loop",
           "lib_dirs": [os.path.dirname(EXE), CUDA],
           "log": os.path.join(out, f"{a.tag}-engine.log"), "port": port, "lazy_load": False, "min_free_vram_mib": 0}
    cfgp = os.path.join(tempfile.gettempdir(), f"inkbench-{port}.json")
    with open(cfgp, "w", encoding="utf-8") as f: json.dump(cfg, f, ensure_ascii=False, indent=1)
    env = {**os.environ, "PATH": CUDA + os.pathsep + os.environ.get("PATH", "")}
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", cfgp, "--port", str(port)],
                         cwd=TERMINAL, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rc = 1
    try:
        if not wait(port):
            print("serve did not start"); return 2
        rows = []
        for suite, items in (("mmlu", MMLU), ("arc", ARC)):
            for i, (q, opts, gold) in enumerate(items):
                prompt = q + "\n" + "\n".join(f"{chr(65+j)}) {o}" for j, o in enumerate(opts)) + "\nAnswer with one letter."
                txt, dt, usage = ask(port, prompt, a.gen)
                got = pick_letter(txt, len(opts))
                rows.append({"tag": a.tag, "suite": suite, "i": i, "gold": gold, "got": got, "ok": got == gold,
                             "latency_s": round(dt, 2), "answer_head": txt[:100],
                             "completion_tokens": usage.get("completion_tokens")})
                print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
        with open(os.path.join(out, f"{a.tag}-results.jsonl"), "w", encoding="utf-8") as f:
            for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(json.dumps({"tag": a.tag, "mmlu": sum(r["ok"] for r in rows if r["suite"] == "mmlu"),
                          "arc": sum(r["ok"] for r in rows if r["suite"] == "arc"), "n": len(rows)}))
        rc = 0
    finally:
        p.terminate()
        try: p.wait(timeout=60)
        except Exception: p.kill()
    return rc

if __name__ == "__main__":
    raise SystemExit(main())
