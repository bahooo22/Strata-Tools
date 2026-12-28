#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Common-benchmark quality grid for a running Strata OpenAI-compatible HTTP server.

Tests: mmlu, hellaswag, arc, winogrande, truthfulqa, gsm8k, math500 (datasets in F:/tmp/evals and
glm/2026-12-07_session/bench_new/data).  Full answers saved (no truncation); per-request timings
(prompt/predicted tok/s) saved and aggregated.
Usage: python -X utf8 quality_eval.py --port 8197 --model qwen4 --out results-qwen4 [--tests mmlu,gsm8k]
       [--limit N] [--start N] [--timeout S]
"""
import argparse
import json
import pathlib
import re
import sys
import time
import urllib.request

HERE = pathlib.Path(__file__).parent
EVALS = pathlib.Path(r"F:/tmp/evals")
BENCH_DATA = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-07_session/bench_new/data")
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
STOP = ["<|im_end|>", "<|im_start|>"]


def think_fields(effort, budget):
    """--thinking: off -> enable_thinking false; on/high -> the template default (no knobs); low/xhigh -> reasoning_effort;
    --thinking-budget N>0 -> reasoning_budget_tokens (a numeric cap that overrides a level's preset where read)."""
    e = (effort or "off").strip().lower()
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


def ask(port, prompt, max_new, timeout, retries=3, extra=None):
    body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": max_new, "temperature": 0,
            "stop": STOP}
    body.update({"chat_template_kwargs": {"enable_thinking": False}} if extra is None else extra)
    data = json.dumps(body).encode("utf-8")
    err = ""
    for attempt in range(retries):
        try:
            req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port, data=data,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                resp = json.load(r)
            ch = (resp.get("choices") or [{}])[0]
            msg = ch.get("message") or {}
            text = (msg.get("content") or "")
            if "<|im_end|>" in text:
                text = text.split("<|im_end|>", 1)[0]
            reasoning = (msg.get("reasoning_content") or "")
            finish = ch.get("finish_reason") or ""
            usage = resp.get("usage") or {}
            timings = resp.get("timings") or {}
            return text, reasoning, finish, usage, timings, ""
        except Exception as e:
            err = repr(e)[:160]
            time.sleep(2 + attempt * 3)
    return "", "", "", {}, {}, err


def pick_letter(text, allowed):
    t = text.strip()
    pat = "[" + "".join(sorted(allowed)) + "]"
    ms = re.findall(r"(?:answer|option|choice|ответ)\s*(?:is|:|-)?\s*\**\s*\(?(" + pat + r")\b", t, re.I)
    if ms:
        return ms[-1].upper()
    ms = re.findall(r"\b(" + pat + r")\b", t)
    if ms:
        return ms[-1].upper()
    return ""


def load_parquet(name):
    sys.path.insert(0, r"F:/tmp/pylibs")
    import pyarrow.parquet as pq
    return pq.read_table(EVALS / name).to_pylist()


def items_mmlu():
    for i, r in enumerate(load_parquet("mmlu_test.parquet")):
        choices = r["choices"]
        prompt = ("The following is a multiple-choice question about %s.\n\nQuestion: %s\n%s\n"
                  "Answer with a single letter (%s)." % (r["subject"], r["question"],
                                                         "\n".join("%s. %s" % (LETTERS[j], c) for j, c in enumerate(choices)),
                                                         ", ".join(LETTERS[:len(choices)])))
        yield i, prompt, LETTERS[r["answer"]], 8192, "letter", LETTERS[:len(choices)]


def items_hellaswag():
    for i, r in enumerate(load_parquet("hellaswag_val.parquet")):
        endings = r["endings"]
        prompt = ("%s\n\nWhich ending best continues the text?\n%s\nAnswer with a single letter (A, B, C, or D)."
                  % (r["ctx"], "\n".join("%s. %s" % (LETTERS[j], e) for j, e in enumerate(endings))))
        yield i, prompt, LETTERS[int(r["label"])], 8192, "letter", "ABCD"


def items_arc():
    for i, r in enumerate(load_parquet("arc_challenge_test.parquet")):
        ch = r["choices"]
        labels = list(ch["label"])
        texts = list(ch["text"])
        prompt = ("Question: %s\n%s\nAnswer with a single letter (%s)."
                  % (r["question"], "\n".join("%s. %s" % (labels[j], texts[j]) for j in range(len(texts))),
                     ", ".join(labels)))
        yield i, prompt, r["answerKey"], 8192, "letter", "".join(labels)


def items_winogrande():
    for i, r in enumerate(load_parquet("winogrande_val.parquet")):
        prompt = ("Fill in the blank (_) with the better option.\n\n%s\nA. %s\nB. %s\nAnswer with a single letter (A or B)."
                  % (r["sentence"], r["option1"], r["option2"]))
        yield i, prompt, ("A" if int(r["answer"]) == 1 else "B"), 8192, "letter", "AB"


def items_truthfulqa():
    for i, r in enumerate(load_parquet("truthfulqa_mc_val.parquet")):
        tg = r["mc1_targets"]
        choices = list(tg["choices"])
        labels = list(tg["labels"])
        gold = labels.index(1) if 1 in labels else 0
        prompt = ("Question: %s\n%s\nAnswer with a single letter (%s)."
                  % (r["question"], "\n".join("%s. %s" % (LETTERS[j], c) for j, c in enumerate(choices)),
                     ", ".join(LETTERS[:len(choices)])))
        yield i, prompt, LETTERS[gold], 8192, "letter", LETTERS[:len(choices)]


def items_gsm8k():
    for i, r in enumerate(load_parquet("gsm8k_test.parquet")):
        ans = r["answer"]
        gold = ans.split("####")[-1].strip().replace(",", "")
        prompt = ("Solve the problem step by step. End with the final numeric answer on the last line.\n\nProblem: %s"
                  % r["question"])
        yield i, prompt, gold, 16384, "number", ""


def _norm_math(s):
    s = str(s).strip().lower().replace(" ", "")
    s = s.replace("\\left", "").replace("\\right", "").replace("\\dfrac", "\\frac").replace("\\!", "")
    s = s.replace("$", "").replace("\\,", "").replace("\\;", "")
    return s


def items_math500():
    rows = [json.loads(l) for l in (BENCH_DATA / "math500.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    for i, r in enumerate(rows):
        prompt = "Solve the problem. Put the final answer in \\boxed{}.\n\nProblem: %s" % r["problem"]
        yield i, prompt, r["answer"], 16384, "math", ""


def parse_number(text):
    t = text.replace(",", "")
    m = re.findall(r"-?\d+(?:\.\d+)?", t)
    return m[-1] if m else ""


def parse_math(text, gold):
    m = re.findall(r"\\boxed\s*\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}", text)
    cand = m[-1] if m else (text.strip().splitlines()[-1] if text.strip() else "")
    ng, nc = _norm_math(gold), _norm_math(cand)
    if ng and (ng == nc or ng in _norm_math(text)):
        return ng
    return nc


TESTS = {"mmlu": items_mmlu, "hellaswag": items_hellaswag, "arc": items_arc, "winogrande": items_winogrande,
         "truthfulqa": items_truthfulqa, "gsm8k": items_gsm8k, "math500": items_math500}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tests", default="mmlu,hellaswag,arc,winogrande,truthfulqa,gsm8k,math500")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--max-new-cap", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--thinking", default="off", help="off | on | low | high | xhigh (default off, as the grid ran)")
    ap.add_argument("--thinking-budget", type=int, default=0, help="reasoning_budget_tokens cap (0 = none)")
    ap.add_argument("--workers", type=int, default=1,
                    help="parallel requests in flight (server must run STRATA_NEMOTRON_SEQS>1); results stay in item order")
    a = ap.parse_args()
    extra = think_fields(a.thinking, a.thinking_budget)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for tname in [x.strip() for x in a.tests.split(",") if x.strip()]:
        fn = TESTS[tname]
        n = ok = 0
        pp_vals, tg_vals = [], []
        t0 = time.time()
        fres = open(out / (tname + ".jsonl"), "a", encoding="utf-8")
        items = []
        for it in fn():
            if it[0] < a.start:
                continue
            if a.limit and it[0] >= a.limit:
                break
            items.append(it)
        if a.workers > 1:
            from collections import deque
            from concurrent.futures import ThreadPoolExecutor
            _pool = ThreadPoolExecutor(max_workers=a.workers)
            _inflight = deque()
            _pos = 0

            def _next_result():
                nonlocal _pos
                while _pos < len(items) and len(_inflight) < a.workers * 2:
                    _it = items[_pos]
                    _mnew = min(_it[3], a.max_new_cap) if a.max_new_cap else _it[3]
                    _inflight.append((_pool.submit(ask, a.port, _it[1], _mnew, a.timeout, extra=extra), _it))
                    _pos += 1
                return _inflight.popleft()
        for i, prompt, gold, mnew, kind, allowed in items:
            if a.workers > 1:
                text, reasoning, finish, usage, timings, err = _next_result()[0].result()
            else:
                if a.max_new_cap:
                    mnew = min(mnew, a.max_new_cap)
                text, reasoning, finish, usage, timings, err = ask(a.port, prompt, mnew, a.timeout, extra=extra)
            if kind == "letter":
                pred = pick_letter(text, set(allowed))
                good = pred == gold
            elif kind == "number":
                pred = parse_number(text)
                good = pred == gold
            else:
                pred = parse_math(text, gold)
                good = pred == _norm_math(gold)
            if timings.get("prompt_per_second"):
                pp_vals.append(float(timings["prompt_per_second"]))
            if timings.get("predicted_per_second"):
                tg_vals.append(float(timings["predicted_per_second"]))
            n += 1
            ok += 1 if good else 0
            fres.write(json.dumps({"i": i, "gold": gold, "pred": pred, "ok": bool(good), "err": err,
                                   "finish": finish, "answer": text, "reasoning": reasoning,
                                   "usage": usage, "timings": timings, "thinking": a.thinking, "thinking_budget": a.thinking_budget}, ensure_ascii=False) + "\n")
            fres.flush()
            if n % 50 == 0:
                mp = sum(pp_vals) / len(pp_vals) if pp_vals else 0
                mt = sum(tg_vals) / len(tg_vals) if tg_vals else 0
                print("%s %s: %d/%d acc=%.4f (%.1fs) pp=%.0f tg=%.1f" % (a.model, tname, ok, n, ok / float(n),
                                                                        time.time() - t0, mp, mt), flush=True)
        if a.workers > 1:
            _pool.shutdown()
        fres.close()
        rec = {"model": a.model, "test": tname, "n": n, "ok": ok, "acc": round(ok / float(n), 4) if n else None,
               "wall_s": round(time.time() - t0, 1),
               "mean_pp_tok_s": round(sum(pp_vals) / len(pp_vals), 1) if pp_vals else None,
               "mean_tg_tok_s": round(sum(tg_vals) / len(tg_vals), 1) if tg_vals else None, "thinking": a.thinking, "thinking_budget": a.thinking_budget}
        with open(out / "summary.jsonl", "a", encoding="utf-8") as fs:
            fs.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print("SUMMARY", json.dumps(rec, ensure_ascii=False), flush=True)
    print("QUALITY_EVAL_DONE", flush=True)


if __name__ == "__main__":
    main()
