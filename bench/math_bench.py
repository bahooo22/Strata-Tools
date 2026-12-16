#!/usr/bin/env python
"""math_bench.py - MATH-500 for the serve: exact-match of the final answer (normalized), no judge.

  python -X utf8 math_bench.py --model abiray --limit 100 --out DIR
"""
import argparse
import json
import pathlib
import re
import sys

sys.path.insert(0, r"C:/Projects/Strata-3060Ti/engine/docs/tools")
import ctx_bench as cb

DATA = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-07_session/bench_new/data/math500.jsonl")

REMOVE_TOKENS = ("$", "\\left", "\\right", "\\,", "\\!", "\\;", "\\quad", "\\qquad", "\\displaystyle")


def norm(s: str) -> str:
    s = s.strip()
    for tok in REMOVE_TOKENS:
        s = s.replace(tok, "")
    s = s.replace("\\dfrac", "\\frac").replace("\\tfrac", "\\frac")
    s = re.sub(r"\\text\{([^{}]*)\}", r"\1", s)
    s = s.replace("\\%", "%").replace("{,}", ",")
    s = re.sub(r"\\ ", "", s)
    s = re.sub(r"\s+", "", s)
    s = s.replace("^\\circ", "").replace("\\circ", "").replace("\\degree", "").replace("°", "")
    s = re.sub(r"\\sqrt\{([^{}]+)\}", r"\\sqrt\1", s)
    s = re.sub(r"^[A-Za-z]=", "", s)
    if "," in s:
        s = ",".join(sorted(s.split(",")))
    s = s.rstrip(".")
    return s.lower()


def final_boxed(text: str) -> str:
    m = re.findall(r"\\boxed\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}", text)
    m = [x for x in m if x.strip() not in ("", "...", "…", "\u2026")]   # a literal \boxed{...} placeholder is not an answer
    if m:
        return m[-1]
    m = re.findall(r"(?:answer is|answer:|ответ[:：])[ \t]*\$?([^\n$]+)", text, re.I)
    if m:
        return m[-1].strip()
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if lines:
        last = lines[-1]
        nums = re.findall(r"[-+]?\d+(?:\.\d+)?(?:/\d+)?", last)
        return (nums[-1] if nums else last)[:200]
    return ""


NL = chr(10)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=sorted(cb.MODELS), required=True)
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--gen", type=int, default=16384)
    ap.add_argument("--resume", default="", help="existing jsonl: skip its rows (same item order)")
    ap.add_argument("--port", type=int, default=8250)
    ap.add_argument("--out", required=True)
    ap.add_argument("--exe", default="")
    a = ap.parse_args()
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    a.window = "32k"; a.prefill = "4096"; a.ckpt_n = 0
    a.port = cb._free_port(a.port)
    tag = "%s-math500" % a.model
    all_items = [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()][: a.limit]
    pre = []
    if a.resume and pathlib.Path(a.resume).is_file():
        pre = [json.loads(l) for l in pathlib.Path(a.resume).read_text(encoding="utf-8").splitlines() if l.strip()]
    items = all_items[len(pre):]
    p = cb.start_server(a, tag, out)
    rows = list(pre)
    try:
        if not cb.wait_health(a.port):
            print("serve did not start"); return 2
        for idx, it in enumerate(items, len(pre) + 1):
            prompt = "Реши задачу. Последняя строка ответа: только финальное значение в \\boxed{...}.\n\n" + it["problem"]
            try:
                body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": a.gen, "temperature": 0, "stop": ["<|im_end|>", "<|im_start|>"]}
                import urllib.request as _u
                req = _u.Request("http://127.0.0.1:%d/v1/chat/completions" % a.port, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
                with _u.urlopen(req, timeout=1800) as r:
                    j = json.load(r)
                msg = (j.get("choices") or [{}])[0].get("message") or {}
                fin = (j.get("choices") or [{}])[0].get("finish_reason") or ""
                content = msg.get("content") or ""
                reasoning = msg.get("reasoning_content") or ""
                for _m in ("<|im_end|>", "<|im_start|>"):
                    _i = content.find(_m)
                    if _i >= 0: content = content[:_i]
                usage = j.get("usage") or {}
            except Exception as e:
                rows.append({"id": "math-%d" % idx, "ok": False, "err": str(e)[:120]}); continue
            got = final_boxed(content)
            if not got:
                got = final_boxed(reasoning)
            ok = norm(got) == norm(it["answer"])
            rows.append({"id": "math-%d" % idx, "ok": ok, "got": got[:120], "want": it["answer"][:120], "finish": fin,
                         "answer_head": content[:100], "answer_tail": content[-160:],
                         "content": content, "reasoning": reasoning,
                         "usage": usage})
            print("=== math-%d %s got=%s want=%s" % (idx, "OK" if ok else "FAIL", got[:80], it["answer"][:80]), flush=True)
            print("  " + content[:500].replace("\r", ""), flush=True)
            (out / (tag + ".jsonl")).write_text(NL.join(json.dumps(r, ensure_ascii=False) for r in rows) + NL,
                                                encoding="utf-8")
        (out / (tag + ".jsonl")).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        passed = sum(1 for r in rows if r.get("ok"))
        s = {"tag": tag, "model": a.model, "passed": passed, "total": len(rows), "rate": round(passed / max(1, len(rows)), 4)}
        (out / (tag + "-summary.json")).write_text(json.dumps(s, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(json.dumps(s, ensure_ascii=False))
    finally:
        p.terminate()
        try: p.wait(timeout=90)
        except Exception: p.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
