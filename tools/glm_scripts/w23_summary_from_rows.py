#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Пересчёт summary.jsonl сетки W23 по всем строкам результатов.

Дефект драйвера: quality_eval пишет в summary.jsonl точность только по строкам
последнего запуска, поэтому после `--start`-возобновления там лежит хвост прогона.
Мерка читает *.jsonl целиком и пересобирает сводку.

Вызов: python -X utf8 w23_summary_from_rows.py <RESULTS_DIR> [--write] [--tests a,b,c]
"""
import argparse
import json
import pathlib
import statistics

SKIP = {"summary.jsonl"}
# code-этапы (humaneval/mbpp) живут в подкаталоге code/ и имеют другую схему строк
TEXT_TESTS = ("mmlu", "hellaswag", "gsm8k", "math500", "arc", "winogrande", "truthfulqa", "ifeval")


def rate(rows):
    ok = sum(1 for r in rows if r.get("ok"))
    return len(rows), ok, (ok / len(rows)) if rows else 0.0


def means(rows, key):
    vals = [r["timings"][key] for r in rows
            if isinstance(r.get("timings"), dict) and r["timings"].get(key)]
    return round(statistics.fmean(vals), 1) if vals else None


def busy_s(rows):
    tot = 0.0
    for r in rows:
        t = r.get("timings") or {}
        tot += (t.get("prompt_ms", 0) or 0) + (t.get("predicted_ms", 0) or 0)
    return round(tot / 1000.0, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("res_dir")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--tests", default="")
    a = ap.parse_args()

    res = pathlib.Path(a.res_dir)
    keep = {t.strip() for t in a.tests.split(",") if t.strip()} or set(TEXT_TESTS)
    old = {}
    sp = res / "summary.jsonl"
    if sp.exists():
        for line in sp.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                old[rec.get("test")] = rec

    out = []
    for name in TEXT_TESTS:
        if name not in keep:
            continue
        fp = res / f"{name}.jsonl"
        if not fp.exists():
            print(f"{name:12s} absent")
            continue
        rows = [json.loads(l) for l in fp.read_text(encoding="utf-8").splitlines() if l.strip()]
        if not rows:
            print(f"{name:12s} empty")
            continue
        n, ok, acc = rate(rows)
        prev = old.get(name, {})
        rec = {
            "model": prev.get("model", "qwen4"),
            "test": name,
            "n": n,
            "ok": ok,
            "acc": round(acc, 4),
            "wall_s": prev.get("wall_s") or busy_s(rows),
            "mean_pp_tok_s": means(rows, "prompt_per_second"),
            "mean_tg_tok_s": means(rows, "predicted_per_second"),
            "recounted": True,
        }
        tag = "" if prev.get("n") == n and abs(prev.get("acc", 0) - acc) < 5e-4 else "  <- was n=%s acc=%s" % (
            prev.get("n"), prev.get("acc"))
        print(f"{name:12s} n={n:6d} ok={ok:6d} acc={rec['acc']:.4f} pp={rec['mean_pp_tok_s']} tg={rec['mean_tg_tok_s']}{tag}")
        out.append(rec)

    if a.write:
        backup = res / "summary.jsonl.orig"
        if sp.exists() and not backup.exists():
            backup.write_bytes(sp.read_bytes())
            print(f"backup -> {backup}")
        sp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
        print(f"RECOUNT WRITE {len(out)} rows -> {sp}")
    else:
        print(f"RECOUNT DRY (rows={len(out)}) — без --write файл не тронут")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
