"""Отбирает из открытых issues Niko1221/Strata полезные для 3060 Ti 8 ГБ / Windows / CUDA / qwen35moe."""
from __future__ import annotations

import argparse
import json
import pathlib
import re

EXCLUDE = ("amd", "hip", "rocm", "radeon", "gfx", "mac", "metal", "apple", "m3 ", "m3 ultra",
           "v100", "volta", "3090", "4090", "4080", "multi-gpu", "multi gpu", "layer split",
           "docker", "tui", "gui", "benchmark", "docs", "dgx", "mi50", "mi300", "arc ",
           "intel", "vulkan", "sycl")
WEIGHT = [
    (60, ("crash", "oom", "out of memory", "abort", "exit code", "corrupt", "segfault", "hang", "deadlock")),
    (35, ("8 gb", "8gb", "8 gib", "3060", "low vram", "vram", "reserve", "expert cache", "expert-cache")),
    (30, ("windows", "cuda", "cudamalloc", "nvidia")),
    (30, ("qwen35moe", "qwen3.6", "qwen 3.6", "35b-a3b", "moe", "expert")),
    (25, ("kv cache", "kv-cache", "context", "prefill", "decode", "mtp", "speculative", "ttft")),
    (20, ("routing", "route prior", "route_prior", "residency")),
    (15, ("slow", "speed", "performance", "faster", "tokens/s", "tok/s")),
]
AREA = ("Engine", "TUI", "GUI", "Benchmark", "Docs", "Other")


def area(title: str) -> str:
    for a in AREA:
        if title.startswith(f"[{a}]"):
            return a
    return "Other"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    items = json.loads(pathlib.Path(a.json).read_text(encoding="utf-8"))
    rows = []
    for x in items:
        if "pull_request" in x:
            continue
        title = x.get("title", "")
        body = x.get("body") or ""
        text = (title + "\n" + body).lower()
        if any(k in text for k in EXCLUDE):
            continue
        hits, score = [], 0
        for w, keys in WEIGHT:
            got = [k for k in keys if k in text]
            if got:
                score += w
                hits.extend(got[:2])
        if not hits:
            continue
        labels = ",".join(l.get("name", "") for l in x.get("labels", []))
        rows.append((score, x.get("updated_at", ""), x["number"], title, area(title), labels,
                     x.get("comments", 0), ", ".join(sorted(set(hits)))))
    rows.sort(key=lambda r: (-r[0], r[1]), reverse=False)
    lines = ["# Релевантные issues для 3060 Ti 8 ГБ / Windows / CUDA / qwen35moe",
             "", "Исключены AMD/HIP/Mac/Metal/multi-GPU/Docker/TUI/GUI/benchmark и чужие карты.",
             "", "| # | важность | issue | область | совпадения | comments | updated |",
             "| ---: | ---: | --- | --- | --- | ---: | --- |"]
    for score, upd, num, title, ar, labels, com, hit in rows:
        lines.append(f"| {num} | {score} | {title} | {ar} | {hit} | {com} | {upd[:10]} |")
    pathlib.Path(a.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"rows: {len(rows)} -> {a.out}")
    for score, _, num, title, ar, _, com, hit in rows[:25]:
        print(f"{score:3d} #{num} [{ar}] {title[:100]} | {hit}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
