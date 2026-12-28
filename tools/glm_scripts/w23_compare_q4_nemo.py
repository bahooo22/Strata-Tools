#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сверка сетки W23: qwen4 против nemotron по строкам результатов.

Читает results-qwen4 и results-nemotron (jsonl с полем "ok"; code-этапы в подкаталоге code/),
печатает таблицу n/ok/acc по наборам и TOTAL, считает дельту nemotron − qwen4.
Вызов: python -X utf8 w23_compare_q4_nemo.py [--q4 DIR] [--nemo DIR] [--md FILE]
"""
import argparse
import json
import pathlib

DEF_Q4 = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-24_session/w23-quality/results-qwen4"
DEF_NEMO = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-24_session/w23-quality/results-nemotron"

# (имя, файл qwen4, файл nemotron) — пути относительно каталога результатов
FILES = [
    ("mmlu", "mmlu.jsonl", "mmlu.jsonl"),
    ("hellaswag", "hellaswag.jsonl", "hellaswag.jsonl"),
    ("gsm8k", "gsm8k.jsonl", "gsm8k.jsonl"),
    ("math500", "math500.jsonl", "math500.jsonl"),
    ("arc", "arc.jsonl", "arc.jsonl"),
    ("winogrande", "winogrande.jsonl", "winogrande.jsonl"),
    ("truthfulqa", "truthfulqa.jsonl", "truthfulqa.jsonl"),
    ("ifeval", "ifeval.jsonl", "ifeval.jsonl"),
    ("humaneval", "code/humaneval.jsonl", "code/nemotron.jsonl"),
    ("mbpp", "code/qwen4.jsonl", "code/nemotron-mbpp.jsonl"),
]


def counts(path):
    p = pathlib.Path(path)
    if not p.is_file():
        return 0, 0
    n = ok = 0
    for line in p.open(encoding="utf-8"):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        n += 1
        ok += 1 if r.get("ok") else 0
    return n, ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--q4", default=DEF_Q4)
    ap.add_argument("--nemo", default=DEF_NEMO)
    ap.add_argument("--md", default="")
    a = ap.parse_args()
    rows = []
    tot = [0, 0, 0, 0]   # n4, ok4, nn, okn
    for name, f4, fn in FILES:
        n4, ok4 = counts(pathlib.Path(a.q4) / f4)
        nn, okn = counts(pathlib.Path(a.nemo) / fn)
        a4 = ok4 / n4 if n4 else 0.0
        an = okn / nn if nn else 0.0
        rows.append((name, n4, ok4, a4, nn, okn, an, an - a4))
        tot[0] += n4; tot[1] += ok4; tot[2] += nn; tot[3] += okn
    t4 = tot[1] / tot[0] if tot[0] else 0.0
    tn = tot[3] / tot[2] if tot[2] else 0.0
    hdr = f"{'suite':11s} {'qwen4 n':>8s} {'acc':>7s} | {'nemo n':>8s} {'acc':>7s} | {'delta':>7s}"
    out = [hdr, "-" * len(hdr)]
    for name, n4, ok4, a4, nn, okn, an, d in rows:
        out.append(f"{name:11s} {n4:8d} {a4:7.4f} | {nn:8d} {an:7.4f} | {d:+7.4f}")
    out.append("-" * len(hdr))
    out.append(f"{'TOTAL':11s} {tot[0]:8d} {t4:7.4f} | {tot[2]:8d} {tn:7.4f} | {tn - t4:+7.4f}")
    out.append(f"(ok: qwen4 {tot[1]}/{tot[0]}, nemotron {tot[3]}/{tot[2]})")
    text = "\n".join(out)
    print(text)
    if a.md:
        pathlib.Path(a.md).write_text("```\n" + text + "\n```\n", encoding="utf-8")


if __name__ == "__main__":
    main()
