#!/usr/bin/env python
"""eval_humaneval_2026-12-05.py - OpenAI HumanEval pass@1 against a running OpenAI-compatible server.

Standard protocol: the task prompt (signature + docstring) goes to the model, the returned code is
appended to it, and the official `test` block plus `check(<entry>)` runs in a short-lived Python
process with a timeout.  pass@1 = passed / total.

  python eval_humaneval_2026-12-05.py --port 8187 --limit 0 --out DIR [--max-new 800] [--tag name]

Dataset: HumanEval.jsonl (this session's evals/ folder), 164 tasks.
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = pathlib.Path(__file__).parent
DATA = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-05_session/upstream-merge-71/evals/HumanEval.jsonl")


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
    body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": max_new, "temperature": 0,
            "stop": ["<|im_end|>", "<|im_start|>"]}
    if extra:
        body.update(extra)
    data = json.dumps(body).encode()
    req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resp = json.load(r)
    ch = (resp.get("choices") or [{}])[0]
    text = ((ch.get("message") or {}).get("content") or "")
    return text, (resp.get("usage") or {}), (ch.get("finish_reason") or "")


def clean(completion):
    # The q4lite Qwen4 serve loop does not stop on EOS (no --eos), so the raw completion runs to max_tokens and
    # carries chat-template markers and prose after the code.  Cut at the first end-of-turn marker before the
    # fences, else the appended test block meets that prose and dies on a SyntaxError the model did not make.
    for stop in ("<|im_end|>", "<|im_start|>", "<|endoftext|>", "</s>"):
        cut = completion.find(stop)
        if cut >= 0:
            completion = completion[:cut]
    # A fenced block wins; otherwise everything up to the first blank line that starts a new def/class.
    m = re.search(r"```(?:python)?\n(.*?)```", completion, re.S)
    if m:
        return m.group(1)
    cut = completion.find("\n\n\n")
    return completion if cut < 0 else completion[:cut]


def run_case(task, completion):
    body = clean(completion)
    # A model that repeats the signature returns the whole function: use its code as is, but keep the prompt's
    # header (the `from typing import ...` lines before the signature), or List is undefined
    if re.search(r"^\s*(async\s+)?def\s+%s\s*\(" % re.escape(task["entry_point"]), body, re.M):
        m = re.search(r"^(?:async\s+)?def\s+\w+\s*\(", task["prompt"], re.M)
        code = (task["prompt"][:m.start()] if m else "") + body
    else:
        code = task["prompt"] + body
    test = task["test"] + "\n\ncheck(%s)\n" % task["entry_point"]
    with tempfile.TemporaryDirectory(prefix="he-") as d:
        p = pathlib.Path(d) / "case.py"
        p.write_text(code + "\n" + test, encoding="utf-8")
        try:
            r = subprocess.run([sys.executable, str(p)], capture_output=True, text=True, timeout=15)
            return r.returncode == 0, (r.stderr or r.stdout)[-200:], code
        except subprocess.TimeoutExpired:
            return False, "timeout", code


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--limit", type=int, default=0, help="0 = all 164")
    ap.add_argument("--max-new", type=int, default=8192, help="max_tokens per task (thinking on: do not cut the reasoning)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tag", default="humaneval")
    ap.add_argument("--resume", default="", help="existing jsonl to keep; its task ids are skipped")
    ap.add_argument("--data", default="", help="dataset jsonl (default: the session's HumanEval.jsonl; HumanEval+ works too)")
    ap.add_argument("--thinking", default="on", help="off | on | low | high | xhigh (default on: thinking, as the grid ran)")
    ap.add_argument("--thinking-budget", type=int, default=0, help="reasoning_budget_tokens cap (0 = none)")
    a = ap.parse_args()
    extra = think_fields(a.thinking, a.thinking_budget)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    data = pathlib.Path(a.data) if a.data else DATA
    tasks = [json.loads(l) for l in data.read_text(encoding="utf-8").splitlines() if l.strip()]
    if a.limit:
        tasks = tasks[: a.limit]
    rows = []
    if a.resume and pathlib.Path(a.resume).is_file():
        rows = [json.loads(l) for l in pathlib.Path(a.resume).read_text(encoding="utf-8").splitlines() if l.strip()]
    done = {r["task"] for r in rows}
    tasks = [t for t in tasks if t["task_id"] not in done]
    print(json.dumps({"resume": len(done), "left": len(tasks)}), flush=True)
    t0 = time.time()
    for i, task in enumerate(tasks, 1):
        started = time.time()
        try:
            text, usage, finish = ask(a.port, task["prompt"], a.max_new, extra=extra)
            ok, err, code = run_case(task, text)
        except Exception as e:
            ok, err, code, text, usage = False, "%s: %s" % (type(e).__name__, e), "", "", {}
        rows.append({"task": task["task_id"], "ok": ok, "sec": round(time.time() - started, 1),
                     "completion_tokens": usage.get("completion_tokens"), "err": err if not ok else "",
                     "answer": text, "code": code, "finish": finish,
                     "truncated": bool(finish == "length" and "<|im_end|>" not in text),
                      "thinking": a.thinking, "thinking_budget": a.thinking_budget})
        print(json.dumps({"i": i, "n": len(tasks), "task": task["task_id"], "ok": ok,
                          "sec": rows[-1]["sec"]}, ensure_ascii=False), flush=True)
        print("  [%s %s] %s" % ("OK" if ok else "FAIL", task["task_id"], text[:700].replace("\r", "")), flush=True)
        (out / (a.tag + ".jsonl")).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                                              encoding="utf-8")
    passed = sum(1 for r in rows if r["ok"])
    summary = {"tag": a.tag, "passed": passed, "total": len(rows), "pass_at_1": round(passed / max(len(rows), 1), 4),
               "wall_s": round(time.time() - t0, 1), "max_new": a.max_new, "thinking": a.thinking, "thinking_budget": a.thinking_budget}
    (out / (a.tag + "-summary.json")).write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
