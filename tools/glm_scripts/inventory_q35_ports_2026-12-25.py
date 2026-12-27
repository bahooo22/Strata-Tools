#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Инвентарь W18: какие улучшения qwen4/nemotron уже есть в qwen35moe (q36)."""
import os, re

ROOT = r"C:/Projects/Strata-3060Ti/engine/engine/src"
EXT = (".cu", ".cuh", ".cpp", ".hpp", ".h", ".cc")
FAM = {
    "q36": ["qwen35"],
    "qwen4": ["program", "prefill", "spec", "core", "kernels", "quant"],
    "nemo": ["nemotron"],
}
FEATS = [
    ("fp8 KV-mix (per-layer)", r"KV_MIX|kv_mix|KV_FP8|kv_fp8|fp8_kv"),
    ("FDEC decode (fp8 vs q8/q4)", r"FDEC|fdec"),
    ("kv_resident", r"kv_resident|KV_RESIDENT|RESIDENT_KV"),
    ("layer-major / super-chunk", r"LAYER_MAJOR|layer-major|LM_RESERVE|SUPER_CHUNK|super_chunk"),
    ("serve batch (W15)", r"serve_batch|max_batch|batch_wait|/v1/batch"),
    ("profiler env", r"_PROFILE|MOE_PROF|ROUTE_LOG|MEM_PROF"),
    ("ADAPT_FETCH", r"ADAPT_FETCH|adapt_fetch"),
    ("pools_of fp8 (W13)", r"pools_of"),
    ("LFU slot rank (heat/epoch)", r"\blfu\b|LFU|heat|\bepoch\b"),
    ("pinned RAM expert cache", r"h_cache|cudaHostAlloc|cudaHostRegister|PINNED"),
    ("slot transfer on resize", r"resize"),
    ("MTP / nextn drafting", r"\bmtp\b|MTP|nextn|NEXTN|draft"),
    ("expert cache auto", r"expert_cache|EXPERT_CACHE"),
    ("W8A8 prefill GEMM", r"W8A8|w8a8"),
    ("q4s swapab", r"swapab|SWAPAB"),
    ("CUDA graph decode", r"cudaGraph|cuda_graph|CUDA_GRAPH"),
    ("prompt expert route", r"prompt_route|PROMPT_ROUTE"),
    ("fp8 attention / FA tile", r"fa_tile|FA_TILE|q36_fa|FLASH"),
    ("KV dtype q4_0/q8 pack", r"q4_0|Q4_0|q8_0|Q8_0"),
    ("prefill chunking", r"prefill_chunk|PREFILL_CHUNK|chunk 2048"),
    ("KV streaming / spill", r"kv_spill|KV_SPILL|kv_stream|KV_STREAM"),
    ("resident budget / headroom", r"resident_budget|RESIDENT_HEADROOM|resident_cpu_experts"),
]

def scan(subdirs, pat):
    rx = re.compile(pat)
    hits = []
    for sd in subdirs:
        base = os.path.join(ROOT, sd)
        for dp, _, fns in os.walk(base):
            for fn in fns:
                if not fn.endswith(EXT):
                    continue
                p = os.path.join(dp, fn)
                try:
                    with open(p, "r", encoding="utf-8", errors="ignore") as f:
                        for i, line in enumerate(f, 1):
                            if rx.search(line):
                                hits.append((os.path.relpath(p, ROOT).replace("\\", "/"), i))
                                break
                except OSError:
                    pass
    return hits

print("| фича | q36 | qwen4 | nemo | где в q36 | где у источника |")
print("| --- | :-: | :-: | :-: | --- | --- |")
for name, pat in FEATS:
    a = scan(FAM["q36"], pat)
    b = scan(FAM["qwen4"], pat)
    c = scan(FAM["nemo"], pat)
    src = b or c
    print("| %s | %s | %s | %s | %s | %s |" % (
        name,
        "есть" if a else "НЕТ",
        "есть" if b else "—",
        "есть" if c else "—",
        ", ".join("%s:%d" % x for x in a[:3]) or "—",
        ", ".join("%s:%d" % x for x in src[:3]) or "—"))
