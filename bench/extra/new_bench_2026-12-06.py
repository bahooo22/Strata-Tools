#!/usr/bin/env python
"""new_bench_2026-12-06.py - стандартные наборы MBPP и GSM8K через OpenAI-эндпоинт (как eval_humaneval).

  python new_bench_2026-12-06.py --suite mbpp --limit 100 --port 8187 --tag abiray-mbpp --out DIR
  python new_bench_2026-12-06.py --suite gsm8k --limit 100 --port 8187 --tag abiray-gsm8k --out DIR

MBPP: промпт задачи + тесты; ответ исполняется с test_list в отдельном процессе (15 с).
GSM8K: ответ считается верным, если последнее число после '####' (или последнее число) равно answer.
Сервер должен быть уже запущен (см. qwen4_serve / q36_humaneval): скрипт только гоняет задачи.
"""
import argparse, json, pathlib, re, subprocess, sys, tempfile, time, urllib.request

B = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-06_session/bench_new")


def ask(port, prompt, max_new, timeout=600):
    body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": max_new, "temperature": 0}
    req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resp = json.load(r)
    ch = (resp.get("choices") or [{}])[0]
    return ((ch.get("message") or {}).get("content") or ""), (resp.get("usage") or {})


def clean_code(text):
    for stop in ("<|im_end|>", "<|endoftext|>"):
        i = text.find(stop)
        if i >= 0:
            text = text[:i]
    m = re.search(r"```(?:python)?\n(.*?)```", text, re.S)
    return m.group(1) if m else text


def mbpp_tasks(limit):
    rows = [json.loads(l) for l in (B/"mbpp-mbpp.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    out = [r for r in rows if r.get("test_list") and r.get("text") and r.get("code")]
    return out[:limit]


def gsm8k_tasks(limit):
    rows = [json.loads(l) for l in (B/"gsm8k-test.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    return rows[:limit]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", choices=("mbpp", "gsm8k"), required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--max-new", type=int, default=1024)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    rows = []
    if a.suite == "mbpp":
        tasks = mbpp_tasks(a.limit)
        for i, t in enumerate(tasks, 1):
            prompt = ("Write a Python function for this task. Return ONLY the code, no explanations:\n\n" + t["text"] +
                      "\n\nThe tests it must pass:\n" + "\n".join(t["test_list"]))
            t0 = time.time()
            try:
                text, usage = ask(a.port, prompt, a.max_new)
                code = clean_code(text)
                ok = False; err = ""
                with tempfile.TemporaryDirectory(prefix="mbpp-") as d:
                    p = pathlib.Path(d)/"case.py"
                    p.write_text(code + "\n" + "\n".join(t["test_list"]) + "\n", encoding="utf-8")
                    try:
                        r = subprocess.run([sys.executable, str(p)], capture_output=True, text=True, timeout=15)
                        ok = r.returncode == 0
                        err = "" if ok else (r.stderr or r.stdout)[-200:]
                    except subprocess.TimeoutExpired:
                        err = "timeout"
            except Exception as e:
                text, usage, ok, err = "", {}, False, "%s: %s" % (type(e).__name__, e)
            rows.append({"task": t.get("task_id"), "ok": ok, "sec": round(time.time()-t0, 1), "err": err,
                         "answer": text[:2000]})
            print(json.dumps({"i": i, "n": len(tasks), "ok": ok, "sec": rows[-1]["sec"]}, ensure_ascii=False), flush=True)
    else:
        tasks = gsm8k_tasks(a.limit)
        for i, t in enumerate(tasks, 1):
            gold = t["answer"].split("####")[-1].strip().replace(",", "")
            prompt = t["question"] + "\n\nSolve it and finish with a line: #### <number>"
            t0 = time.time()
            try:
                text, usage = ask(a.port, prompt, a.max_new)
                found = re.findall(r"####\s*(-?[\d.,]+)", text)
                num = found[-1].replace(",", "").strip(".") if found else (re.findall(r"-?\d[\d,]*\.?\d*", text)[-1].replace(",", "") if re.findall(r"-?\d[\d,]*\.?\d*", text) else "")
                ok = num == gold
                err = "" if ok else "got %r want %r" % (num, gold)
            except Exception as e:
                text, ok, err = "", False, "%s: %s" % (type(e).__name__, e)
            rows.append({"task": i, "ok": ok, "sec": round(time.time()-t0, 1), "err": err, "answer": text[-800:]})
            print(json.dumps({"i": i, "n": len(tasks), "ok": ok, "sec": rows[-1]["sec"]}, ensure_ascii=False), flush=True)
    passed = sum(1 for r in rows if r["ok"])
    summary = {"tag": a.tag, "suite": a.suite, "passed": passed, "total": len(rows),
               "rate": round(passed/max(len(rows),1), 4)}
    (out/(a.tag+"-summary.json")).write_text(json.dumps(summary, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
    (out/(a.tag+".jsonl")).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows)+"\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
