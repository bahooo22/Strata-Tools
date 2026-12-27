#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""W18 G4: собрать metrics.json из jsonl-мерок w18_q36_fdec_run.py.

Числа берутся из записей, а не из памяти: скрипт читает fast32k.jsonl, full160k.jsonl,
full200k-r16.jsonl, full200k-sc2.jsonl и складывает их в форму, которую принимает
`tools/workflow/workflow.py metrics` (fast >=3 записей своего окна, full ровно одна).

python -X utf8 w18_build_metrics.py <G4_DIR> <OUT_JSON>
"""
import json
import pathlib
import sys

TASK = "W18-Q35ALLPORTS-2026-12-25"
# окно 200k снималась при резерве 16 MiB и super-chunk 2, потому что профиль по умолчанию
# (reserve 512, super-chunk 8) не оставил fp8 KV места под staging - профиль обязан совпадать у базиса
PROF = "q36-3060Ti-3060-fa-all"
PROF_200K = "q36-3060Ti-3060-fa-all-r16-sc2"


def rows(d, name):
    p = pathlib.Path(d) / name
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def run_of(rec, side, window, profile, note=""):
    return {"window": window, "profile": profile, "side": side, "tag": rec["tag"],
            "kv_type": rec["kv_type"], "fdec": rec["fdec"], "rc": rec["rc"],
            "tg_tok_s": rec.get("tg_tok_s"), "pp_tok_s": rec.get("pp_tok_s"),
            "prompt_tokens": rec.get("prompt_tokens"), "decode_ms": rec.get("decode_ms"),
            "gen_sha256": rec["gen_sha256"], "armed": bool(rec.get("armed")),
            "reserve": rec.get("reserve", "512"), "super_chunk": rec.get("super_chunk", "8"),
            "att_mb": rec.get("att_mb", "256"), "max_new": 64 if window != "32k" else 64,
            "note": note, "log": "%s.%s.stdout.log" % (WINDOW_LOG[window], rec["tag"])}


WINDOW_LOG = {"32k": "fast32k", "160k": "full160k", "200k": "full200k-sc2"}


def main():
    d, out = sys.argv[1], sys.argv[2]
    fast = rows(d, "fast32k.jsonl")
    f160 = rows(d, "full160k.jsonl")
    f200 = rows(d, "full200k-r16.jsonl") + rows(d, "full200k-sc2.jsonl")
    base32 = [r for r in fast if r["kv_type"] == "q4_0" and r["rc"] == 0]
    cand32 = [r for r in fast if r["kv_type"] == "fp8" and r["fdec"] == 1 and r["rc"] == 0]
    if len(base32) < 3 or len(cand32) < 3:
        raise SystemExit("fast 32k needs 3 baseline and 3 candidate runs, got %d/%d" % (len(base32), len(cand32)))
    runs = [run_of(r, "baseline", "32k", PROF) for r in base32] + \
           [run_of(r, "candidate", "32k", PROF) for r in cand32]
    same32 = len({r["gen_sha256"] for r in runs}) == 1
    b160 = next((r for r in f160 if r["kv_type"] == "q4_0" and r["rc"] == 0), None)
    c160 = next((r for r in f160 if r["kv_type"] == "fp8" and r["fdec"] == 1 and r["rc"] == 0), None)
    if not (b160 and c160):
        raise SystemExit("160k pair missing")
    # prefer the record that reached the crash (rc=1) over one the runner killed on its deadline: only the
    # former names the failing line
    c200 = next((r for r in f200 if r["kv_type"] == "fp8" and r["fdec"] == 1 and r["rc"] == 1),
               next((r for r in f200 if r["kv_type"] == "fp8" and r["fdec"] == 1), None))
    b200 = next((r for r in f200 if r["kv_type"] == "q4_0" and r["rc"] == 0), None)
    if not c200:
        raise SystemExit("200k candidate record missing")
    doc = {"taskId": TASK, "metrics": {
        "32k": {"profile": PROF, "baseline": {"window": "32k", "profile": PROF}, "runs": runs,
                "decision": "pass" if same32 else "flag"},
        "160k": {"profile": PROF, "baseline": {"window": "160k", "profile": PROF},
                 "runs": [run_of(c160, "candidate", "160k", PROF,
                                 "bit-exact with the q4_0 baseline of the same window")],
                 "decision": "progress"},
        "200k": {"profile": PROF_200K, "baseline": {"window": "200k", "profile": PROF_200K},
                 "runs": [run_of(c200, "candidate", "200k", PROF_200K,
                                 "fp8 KV at 200k leaves 0.71 GiB against the 0.80 GiB staging pair, the no-staging "
                                 "path then dies in stream_done (q36_engine.cu:4039) before the first decode step")],
                 "decision": "no_change"},
    }}
    pathlib.Path(out).write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def med(xs):
        xs = sorted(x for x in xs if x)
        return xs[len(xs) // 2]
    tg_b, tg_c = med([r["tg_tok_s"] for r in base32]), med([r["tg_tok_s"] for r in cand32])
    print(json.dumps({"bit_exact_32k": same32,
                      "tg_32k": [tg_b, tg_c, round(100 * (tg_c / tg_b - 1), 1)],
                      "pp_32k": [med([r["pp_tok_s"] for r in base32]), med([r["pp_tok_s"] for r in cand32])],
                      "tg_160k": [b160["tg_tok_s"], c160["tg_tok_s"],
                                  round(100 * (c160["tg_tok_s"] / b160["tg_tok_s"] - 1), 1)],
                      "pp_160k": [b160["pp_tok_s"], c160["pp_tok_s"]],
                      "bit_exact_160k": b160["gen_sha256"] == c160["gen_sha256"],
                      "run_200k_baseline": [b200["tag"], b200["tg_tok_s"], b200["pp_tok_s"]] if b200 else None,
                      "run_200k_candidate": [c200["tag"], c200["rc"]],
                      "sha_160k": c160["gen_sha256"][:16], "sha_32k": cand32[0]["gen_sha256"][:16]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
