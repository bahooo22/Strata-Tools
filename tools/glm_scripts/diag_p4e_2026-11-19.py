#!/usr/bin/env python
# diag_p4e_2026-11-19.py - stream sync after moe_end and at the start of each forward:
# tells apart the prompt's tail kernels from the decode path.
import pathlib
import sys

Q = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/engine/src/qwen35/q36_engine.cu")
s = Q.read_text(encoding="utf-8")

OLD_END = "        moe_end(T, prow, sy, ext ? logits_r + g.n_expert : sgate, wn, hout, ext ? (int) g.n_expert + 1 : 1);\n"
NEW_END = OLD_END + (
    "        if ((int) li >= 38 || T != 2048) {\n"
    "            cudaError_t e_ = cudaStreamSynchronize(st);\n"
    "            std::fprintf(stderr, \"P4E end li=%d T=%d rc=%d\\n\", (int) li, T, (int) e_);\n"
    "        }\n")
EDITS = [(OLD_END, NEW_END)]


def main() -> int:
    global s
    if len(sys.argv) != 2 or sys.argv[1] not in ("--apply", "--revert"):
        print("usage: diag_p4e --apply|--revert"); return 2
    if sys.argv[1] == "--revert":
        for old, new in EDITS:
            if new in s:
                s = s.replace(new, old)
        Q.write_text(s, encoding="utf-8")
        print("diag_p4e reverted")
        return 0
    for old, new in EDITS:
        if new in s:
            print("already present"); continue
        n = s.count(old)
        if n != 1:
            print(f"ANCHOR x{n}"); return 1
        s = s.replace(old, new)
    Q.write_text(s, encoding="utf-8")
    print("diag_p4e applied")
    return 0


sys.exit(main())
