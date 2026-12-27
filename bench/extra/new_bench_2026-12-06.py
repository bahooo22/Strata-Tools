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


def think_fields(effort, budget):
    """--thinking: off -> enable_thinking false; on/high -> the template default (no knobs); low/xhigh -> reasoning_effort;
    --thinking-budget N>0 -> reasoning_budget_tokens (a numeric cap that overrides a level's preset where read)."""
    e = (effort or "on").strip().lower()
    d = {}
    if e in ("off", "none", "disabled", "false"):
        d["chat_template_kwargs"] = {"enable_thinking": False}
    elif e in ("on", "high", "true"):
        pass   # the template default: thinking on, high
    elif e in ("low", "xhigh"):
        d["chat_template_kwargs"] = {"reasoning_effort": e}
    else:
        raise SystemExit("unknown --thinking %r: use off, on, low, high or xhigh" % effort)
    if budget and budget > 0:
        d["reasoning_budget_tokens"] = int(budget)
    return d


def ask(port, prompt, max_new, timeout=600, extra=None):
    body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": max_new, "temperature": 0}
    if extra:
        body.update(extra)
    req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resp = json.load(r)
    ch = (resp.get("choices") or [{}])[0]
    return ((ch.get("message") or {}).get("content") or ""), (resp.get("usage") or {}), (ch.get("finish_reason") or "")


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
    ap.add_argument("--thinking", default="on", help="off | on | low | high | xhigh (default on: thinking, as the grid ran)")
    ap.add_argument("--thinking-budget", type=int, default=0, help="reasoning_budget_tokens cap (0 = none)")
    a = ap.parse_args()
    extra = think_fields(a.thinking, a.thinking_budget)
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    jl = out/(a.tag+".jsonl")
    rows = [json.loads(l) for l in jl.read_text(encoding="utf-8", errors="replace").splitlines()
            if l.strip()] if jl.exists() else []
    done = len(rows)
    fh = open(jl, "a", encoding="utf-8")
    if a.suite == "mbpp":
        tasks = mbpp_tasks(a.limit)
        if done:
            print(json.dumps({"resume": done, "n": len(tasks)}, ensure_ascii=False), flush=True)
        for i, t in enumerate(tasks, 1):
            if i <= done:
                continue
            prompt = ("Write a Python function for this task. Return ONLY the code, no explanations:\n\n" + t["text"] +
                      "\n\nThe tests it must pass:\n" + "\n".join(t["test_list"]))
            t0 = time.time()
            try:
                text, usage, finish = ask(a.port, prompt, a.max_new, extra=extra)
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
                text, usage, finish, ok, err = "", {}, "", False, "%s: %s" % (type(e).__name__, e)
            rows.append({"task": t.get("task_id"), "ok": ok, "sec": round(time.time()-t0, 1), "err": err,
                         "answer": text[:2000], "finish": finish,
                         "completion_tokens": usage.get("completion_tokens"),
                         "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")})
            fh.write(json.dumps(rows[-1], ensure_ascii=False) + "\n"); fh.flush()
            print(json.dumps({"i": i, "n": len(tasks), "ok": ok, "sec": rows[-1]["sec"]}, ensure_ascii=False), flush=True)
    else:
        tasks = gsm8k_tasks(a.limit)
        if done:
            print(json.dumps({"resume": done, "n": len(tasks)}, ensure_ascii=False), flush=True)
        for i, t in enumerate(tasks, 1):
            if i <= done:
                continue
            gold = t["answer"].split("####")[-1].strip().replace(",", "")
            prompt = t["question"] + "\n\nSolve it and finish with a line: #### <number>"
            t0 = time.time()
            try:
                text, usage, finish = ask(a.port, prompt, a.max_new, extra=extra)
                found = re.findall(r"####\s*(-?[\d.,]+)", text)
                num = found[-1].replace(",", "").strip(".") if found else (re.findall(r"-?\d[\d,]*\.?\d*", text)[-1].replace(",", "") if re.findall(r"-?\d[\d,]*\.?\d*", text) else "")
                ok = num == gold
                err = "" if ok else "got %r want %r" % (num, gold)
            except Exception as e:
                text, finish, ok, err = "", "", False, "%s: %s" % (type(e).__name__, e)
            rows.append({"task": i, "ok": ok, "sec": round(time.time()-t0, 1), "err": err, "answer": text[-800:],
                         "finish": finish, "completion_tokens": usage.get("completion_tokens"),
                         "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")})
            fh.write(json.dumps(rows[-1], ensure_ascii=False) + "\n"); fh.flush()
            print(json.dumps({"i": i, "n": len(tasks), "ok": ok, "sec": rows[-1]["sec"]}, ensure_ascii=False), flush=True)
    passed = sum(1 for r in rows if r["ok"])
    summary = {"tag": a.tag, "suite": a.suite, "passed": passed, "total": len(rows),
               "rate": round(passed/max(len(rows),1), 4), "thinking": a.thinking, "thinking_budget": a.thinking_budget}
    (out/(a.tag+"-summary.json")).write_text(json.dumps(summary, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
    fh.close()   # <tag>.jsonl дописан построчно выше, не перезаписывается целиком
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
