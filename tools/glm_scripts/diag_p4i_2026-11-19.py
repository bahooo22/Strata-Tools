#!/usr/bin/env python
# diag_p4i_2026-11-19.py - sync right before iq_embed_rows of a decode pass (after the token copy):
# an rc!=0 here means the sticky error was raised earlier still.
import pathlib
import sys

Q = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/engine/src/qwen35/q36_engine.cu")
s = Q.read_text(encoding="utf-8")

OLD = "        K::iq_embed_rows(m->embd_type, m->embd, m->embd_row, tok, T, N, x, st);\n"
NEW = ("        if (T <= 8) { cudaError_t e_ = cudaStreamSynchronize(st); std::fprintf(stderr, \"P4I pre T=%d rc=%d\\n\", T, (int) e_); }\n"
       "        K::iq_embed_rows(m->embd_type, m->embd, m->embd_row, tok, T, N, x, st);\n")


def main() -> int:
    global s
    if len(sys.argv) != 2 or sys.argv[1] not in ("--apply", "--revert"):
        print("usage: diag_p4i --apply|--revert"); return 2
    if sys.argv[1] == "--revert":
        if NEW in s:
            s = s.replace(NEW, OLD)
        Q.write_text(s, encoding="utf-8")
        print("diag_p4i reverted")
        return 0
    if NEW in s:
        print("already present"); return 0
    if s.count(OLD) != 1:
        print(f"ANCHOR x{s.count(OLD)}"); return 1
    Q.write_text(s.replace(OLD, NEW), encoding="utf-8")
    print("diag_p4i applied")
    return 0


sys.exit(main())
