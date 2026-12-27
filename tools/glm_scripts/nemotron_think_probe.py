#!/usr/bin/env python
"""nemotron_think_probe.py - live probe of the nemotron HTTP thinking knobs (enable_thinking / reasoning_effort /
reasoning_budget_tokens / max_tokens 28672 / stream split).  Server on 8198 expected."""
import json, time, urllib.error, urllib.request

BASE = "http://127.0.0.1:8198"


def post(body):
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            return r.status, r.read().decode("utf-8", "replace"), round(time.time() - t0, 1)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), round(time.time() - t0, 1)


def msg(txt, extra=None, max_tokens=96):
    b = {"messages": [{"role": "user", "content": txt}], "max_tokens": max_tokens, "temperature": 0}
    if extra:
        b.update(extra)
    return b


def show(label, status, raw, sec):
    if status != 200:
        print("| %s | %d | %.1fs | %s |" % (label, status, sec, raw[:160].replace("|", "/")))
        return
    r = json.loads(raw)
    ch = (r.get("choices") or [{}])[0]
    m = ch.get("message") or {}
    u = r.get("usage") or {}
    rc = m.get("reasoning_content") or ""
    ct = m.get("content") or ""
    print("| %s | 200 | %.1fs | finish=%s | compl=%s | reas_len=%d | content_len=%d | wrap=%s | reas_head=%r | content_head=%r |" % (
        label, sec, ch.get("finish_reason"), u.get("completion_tokens"), len(rc), len(ct),
        "I have thought about this long enough" in rc, rc[:70], ct[:70]))


Q = "What is 12*9? Answer briefly."
print("### nemotron 8198 thinking-knob probe\n")
for label, extra, mt in [
    ("plain", None, 96),
    ("ctk enable_thinking=false", {"chat_template_kwargs": {"enable_thinking": False}}, 96),
    ("reasoning_effort=off", {"reasoning_effort": "off"}, 96),
    ("reasoning_budget_tokens=32", {"reasoning_budget_tokens": 32}, 160),
    ("effort=low + budget=16", {"reasoning_effort": "low", "reasoning_budget_tokens": 16}, 120),
    ("max_tokens=28672", None, 28672),
    ("bogus effort", {"reasoning_effort": "bogus"}, 16),
]:
    st, raw, sec = post(msg(Q, extra, mt))
    show(label, st, raw, sec)

# stream: must split delta.reasoning_content -> delta.content and honour the budget
st, raw, sec = post({"messages": [{"role": "user", "content": Q}], "max_tokens": 120, "temperature": 0,
                     "stream": True, "reasoning_budget_tokens": 24})
kinds = {"reasoning_content": 0, "content": 0}
rj, cj, finish = "", "", ""
for line in raw.splitlines():
    if not line.startswith("data: ") or line.startswith("data: [DONE]"):
        continue
    try:
        ev = json.loads(line[6:])
    except Exception:
        continue
    d = (ev.get("choices") or [{}])[0].get("delta") or {}
    if "reasoning_content" in d:
        kinds["reasoning_content"] += 1
        rj += d["reasoning_content"]
    if "content" in d:
        kinds["content"] += 1
        cj += d["content"]
    finish = (ev.get("choices") or [{}])[0].get("finish_reason") or finish
print("| stream budget=24 | %d | %.1fs | chunks: reasoning_content=%d content=%d | finish=%s | wrap=%s | reas_head=%r | content_head=%r |" % (
    st, sec, kinds["reasoning_content"], kinds["content"], finish,
    "I have thought about this long enough" in rj, rj[:60], cj[:60]))
