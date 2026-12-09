#!/usr/bin/env python
# diag_p4g_2026-11-19.py - sync at the very entry of a decode forward and right after head_rows:
# says whether the sticky error is already there on entry or is raised by the embedding/rms of the next pass.
import pathlib
import sys

Q = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/engine/src/qwen35/q36_engine.cu")
s = Q.read_text(encoding="utf-8")

EDITS = [
    ("        const auto& g = m->g;\n        const int N = (int) g.n_embd;\n        if (profile) cudaEventRecord(prof_c, st);\n"
     "        if (main_hybrid && T > hybrid_t) {   // 0216-accel P0: the stream is armed without MMQ too\n",
     "        const auto& g = m->g;\n        const int N = (int) g.n_embd;\n"
     "        if (T <= 8) { cudaError_t e_ = cudaStreamSynchronize(st); std::fprintf(stderr, \"P4G in T=%d rc=%d\\n\", T, (int) e_); }\n"
     "        if (profile) cudaEventRecord(prof_c, st);\n"
     "        if (main_hybrid && T > hybrid_t) {   // 0216-accel P0: the stream is armed without MMQ too\n"),
    ("        if (heads > 0) head_rows(hmain + (size_t) (T - heads) * N, heads, logits, pick);\n",
     "        if (heads > 0) head_rows(hmain + (size_t) (T - heads) * N, heads, logits, pick);\n"
     "        {\n"
     "            cudaError_t e_ = cudaStreamSynchronize(st);\n"
     "            std::fprintf(stderr, \"P4G head T=%d rc=%d\\n\", T, (int) e_);\n"
     "        }\n"),
]


def main() -> int:
    global s
    if len(sys.argv) != 2 or sys.argv[1] not in ("--apply", "--revert"):
        print("usage: diag_p4g --apply|--revert"); return 2
    if sys.argv[1] == "--revert":
        for old, new in EDITS:
            if new in s:
                s = s.replace(new, old)
        Q.write_text(s, encoding="utf-8")
        print("diag_p4g reverted")
        return 0
    for old, new in EDITS:
        if new in s:
            print("already present"); continue
        n = s.count(old)
        if n != 1:
            print(f"ANCHOR x{n}: {old.splitlines()[0][:90]!r}"); return 1
        s = s.replace(old, new)
    Q.write_text(s, encoding="utf-8")
    print("diag_p4g applied")
    return 0


sys.exit(main())
