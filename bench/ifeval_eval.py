#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""IFEval (Instruction Following Evaluation, 541 prompts) for a running Strata HTTP server.

Prompt = instruction prompt from glm/2026-12-07_session/bench_new/data/ifeval_input.jsonl;
scoring = per-instruction checks over instruction_id_list/kwargs (prompt-level and instruction-level).
Full answers + timings saved to <out>/ifeval.jsonl; summary to <out>/summary.jsonl.
Usage: python -X utf8 ifeval_eval.py --port 8197 --model qwen4 --out results-qwen4 [--limit N] [--start N]
"""
import argparse
import json
import pathlib
import re
import sys
import time
import urllib.request

HERE = pathlib.Path(__file__).parent
BENCH_DATA = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-07_session/bench_new/data")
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
            return text, (msg.get("reasoning_content") or ""), (ch.get("finish_reason") or ""), \
                (resp.get("usage") or {}), (resp.get("timings") or {}), ""
        except Exception as e:
            err = repr(e)[:160]
            time.sleep(2 + attempt * 3)
    return "", "", "", {}, {}, err


def rel_ok(value, n, relation):
    relation = (relation or "at least").lower()
    if relation == "at least":
        return value >= n
    if relation == "less than":
        return value < n
    if relation == "exactly":
        return value == n
    return value >= n


def cmp_count(val, n, relation):
    return rel_ok(val, n, relation)


def score_instr(text, iid, kw):
    t = text
    low = t.lower()
    if iid == "punctuation:no_comma":
        return "," not in t
    if iid == "length_constraints:number_words":
        return cmp_count(len(t.split()), int(kw.get("num_words", 0)), kw.get("relation"))
    if iid == "length_constraints:number_sentences":
        sents = [s for s in re.split(r"[.!?]+", t) if s.strip()]
        return cmp_count(len(sents), int(kw.get("num_sentences", 0)), kw.get("relation"))
    if iid == "length_constraints:number_paragraphs":
        paras = [p for p in re.split(r"\n\s*\n|\*\*\*", t) if p.strip()]
        return len(paras) == int(kw.get("num_paragraphs", 0))
    if iid == "length_constraints:nth_paragraph_first_word":
        paras = [p for p in re.split(r"\n\s*\n|\*\*\*", t) if p.strip()]
        n = int(kw.get("nth_paragraph", 1))
        if len(paras) < n or n < 1:
            return False
        words = paras[n - 1].split()
        return bool(words) and words[0].strip(".,!?").lower() == str(kw.get("first_word", "")).lower()
    if iid == "keywords:existence":
        return all(str(k).lower() in low for k in kw.get("keywords", []))
    if iid == "keywords:forbidden_words":
        return not any(str(k).lower() in low for k in kw.get("forbidden_words", []))
    if iid == "keywords:frequency":
        k = str(kw.get("keyword", "")).lower()
        cnt = low.count(k) if k else 0
        return cmp_count(cnt, int(kw.get("frequency", 0)), kw.get("relation"))
    if iid == "keywords:letter_frequency":
        ch = str(kw.get("letter", ""))
        return cmp_count(t.count(ch), int(kw.get("let_frequency", 0)), kw.get("let_relation"))
    if iid == "detectable_format:number_highlighted_sections":
        return len(re.findall(r"\*[^\n\*]+\*", t)) >= int(kw.get("num_highlights", 0))
    if iid == "detectable_format:number_bullet_lists":
        bullets = [l for l in t.splitlines() if re.match(r"^\s*[\*\-]\s+", l)]
        return len(bullets) >= int(kw.get("num_bullets", 0))
    if iid == "detectable_format:title":
        return bool(re.search(r"<<[^>]+>>", t))
    if iid == "detectable_format:json_format":
        s = t.strip()
        m = re.search(r"```(?:json)?\s*(.*?)```", s, re.S)
        if m:
            s = m.group(1).strip()
        try:
            json.loads(s)
            return True
        except Exception:
            return False
    if iid == "detectable_format:multiple_sections":
        sep = str(kw.get("section_spliter", "SECTION"))
        return (t.count(sep) + 1) >= int(kw.get("num_sections", 1)) if sep else True
    if iid == "detectable_format:constrained_response":
        return t.strip() in ("My answer is yes.", "My answer is no.", "My answer is maybe.")
    if iid == "detectable_content:number_placeholders":
        return len(re.findall(r"\[[^\[\]]+\]", t)) >= int(kw.get("num_placeholders", 0))
    if iid == "detectable_content:postscript":
        marker = str(kw.get("postscript_marker", "P.S."))
        return marker.lower() in low
    if iid == "startend:quotation":
        s = t.strip()
        return len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'"))
    if iid == "startend:end_checker":
        phrase = str(kw.get("end_phrase", "")).strip().lower()
        return t.strip().lower().endswith(phrase) if phrase else True
    if iid == "change_case:english_lowercase":
        return not any("A" <= c <= "Z" for c in t)
    if iid == "change_case:english_capital":
        letters = [c for c in t if c.isalpha()]
        return bool(letters) and all(c.isupper() for c in letters)
    if iid == "change_case:capital_word_frequency":
        words = [w for w in re.findall(r"[A-Za-z]+", t) if len(w) >= 2 and w.isupper()]
        return cmp_count(len(words), int(kw.get("capital_frequency", 0)), kw.get("capital_relation"))
    if iid == "combination:repeat_prompt":
        p = str(kw.get("prompt_to_repeat", "")).strip()
        return bool(p) and p in t
    if iid == "combination:two_responses":
        return t.count("******") == 1 and all(x.strip() for x in t.split("******"))
    if iid == "language:response_language":
        lang = str(kw.get("language", "en")).lower()
        letters = [c for c in t if c.isalpha()]
        if not letters:
            return False
        ascii_l = sum(1 for c in letters if ord(c) < 128) / len(letters)
        if lang == "en":
            return ascii_l > 0.9
        if lang in ("zh", "ja"):
            return sum(1 for c in t if "\u4e00" <= c <= "\u9fff") >= 5
        if lang == "ko":
            return sum(1 for c in t if "\uac00" <= c <= "\ud7a3") >= 5
        if lang == "ru":
            return sum(1 for c in t if "\u0400" <= c <= "\u04ff") >= 5
        if lang == "ar":
            return sum(1 for c in t if "\u0600" <= c <= "\u06ff") >= 5
        if lang == "hi":
            return sum(1 for c in t if "\u0900" <= c <= "\u097f") >= 5
        return ascii_l < 0.9  # unverified scripts: any non-ASCII majority counts
    return True  # unknown instruction type: no penalty, counted in "unknown"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--max-new", type=int, default=8192)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--thinking", default="off", help="off | on | low | high | xhigh (default off, as the grid ran)")
    ap.add_argument("--thinking-budget", type=int, default=0, help="reasoning_budget_tokens cap (0 = none)")
    a = ap.parse_args()
    extra = think_fields(a.thinking, a.thinking_budget)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(l) for l in (BENCH_DATA / "ifeval_input.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    n = ok_prompt = ok_instr = tot_instr = 0
    pp_vals, tg_vals = [], []
    t0 = time.time()
    fres = open(out / "ifeval.jsonl", "a", encoding="utf-8")
    for i, r in enumerate(rows):
        if i < a.start:
            continue
        if a.limit and i >= a.limit:
            break
        text, reasoning, finish, usage, timings, err = ask(a.port, r["prompt"], a.max_new, a.timeout, extra=extra)
        res = [score_instr(text, iid, kw) for iid, kw in zip(r["instruction_id_list"], r["kwargs"])]
        if timings.get("prompt_per_second"):
            pp_vals.append(float(timings["prompt_per_second"]))
        if timings.get("predicted_per_second"):
            tg_vals.append(float(timings["predicted_per_second"]))
        n += 1
        okp = all(res) if res else True
        ok_prompt += 1 if okp else 0
        ok_instr += sum(1 for x in res if x)
        tot_instr += len(res)
        fres.write(json.dumps({"i": i, "key": r.get("key"), "ids": r["instruction_id_list"], "res": res,
                               "ok": bool(okp), "err": err, "finish": finish, "answer": text,
                               "reasoning": reasoning, "usage": usage, "timings": timings, "thinking": a.thinking, "thinking_budget": a.thinking_budget},
                              ensure_ascii=False) + "\n")
        fres.flush()
        if n % 25 == 0:
            print("ifeval: prompt %d/%d=%.4f instr %d/%d=%.4f (%.1fs)" % (ok_prompt, n, ok_prompt / float(n),
                                                                         ok_instr, tot_instr,
                                                                         ok_instr / float(tot_instr) if tot_instr else 0,
                                                                         time.time() - t0), flush=True)
    fres.close()
    rec = {"model": a.model, "test": "ifeval", "n": n, "prompt_acc": round(ok_prompt / float(n), 4) if n else None,
           "instr_acc": round(ok_instr / float(tot_instr), 4) if tot_instr else None,
           "wall_s": round(time.time() - t0, 1),
           "mean_pp_tok_s": round(sum(pp_vals) / len(pp_vals), 1) if pp_vals else None,
           "mean_tg_tok_s": round(sum(tg_vals) / len(tg_vals), 1) if tg_vals else None, "thinking": a.thinking, "thinking_budget": a.thinking_budget, "max_new": a.max_new}
    with open(out / "summary.jsonl", "a", encoding="utf-8") as fs:
        fs.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print("SUMMARY", json.dumps(rec, ensure_ascii=False), flush=True)
    print("QUALITY_EVAL_DONE", flush=True)


if __name__ == "__main__":
    main()
