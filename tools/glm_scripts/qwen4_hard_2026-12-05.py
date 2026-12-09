#!/usr/bin/env python
"""qwen4_hard_2026-12-05.py - hard_suite tasks against an already running Qwen4 server.

The hard_suite launcher knows only the q36 layout; a Qwen4 server is started separately with
qwen4_serve_2026-12-05.py.  This script imports hard_suite's task table and checkers and talks to the
OpenAI endpoint, writing the same raw JSONL record so compare_hard_suite_2026-12-05.py can read it.

  python qwen4_hard_2026-12-05.py --port 8187 --model qwen4-heretic-iq4 --profile general --out DIR
"""
import argparse
import importlib.util
import json
import pathlib

HERE = pathlib.Path(__file__).parent
HS = HERE / "hard_suite_2026-11-22.py"
MASTER = pathlib.Path(r"E:\tmp\master.txt")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--profile", default="general", choices=["general", "coder"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    hs = load("hs", HS)
    # The q4 engine keep generating past <|im_end|>; trim the turn before the suite's checkers see it.
    orig_ask = hs.ask

    def ask_trim(port, prompt, max_tokens=512, timeout=600):
        text, meta = orig_ask(port, prompt, max_tokens, timeout)
        for stop in ("<|im_end|>", "<|endoftext|>"):
            if stop in text:
                text = text.split(stop)[0]
        return text.strip(), meta

    hs.ask = ask_trim
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    master = MASTER.read_text(encoding="utf-8", errors="replace") if MASTER.is_file() else ""

    if a.profile == "general":
        rows = hs.general_hard(master)
        res = hs.run_general(a.port, rows)
    else:
        rows = hs.coder_hard()
        res = hs.run_coder(a.port, rows)

    pass_w = sum(t.get("weight", 1) for t in res if t.get("ok"))
    total_w = sum(t.get("weight", 1) for t in res) or 1
    rec = {"model": a.model, "profile": a.profile, "tag": a.tag or "qwen4",
           "rc": 0 if all("error" not in t for t in res) else 1,
           "tasks": res, "score": {"pass_w": pass_w, "total_w": total_w, "rate": pass_w / max(total_w, 1)}}
    p = out / ("%s-%s-raw.jsonl" % (a.tag or a.model, a.profile))
    p.write_text(json.dumps(rec, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"model": a.model, "profile": a.profile, "score": rec["score"], "out": str(p)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
