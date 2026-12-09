#!/usr/bin/env python
# diag_p4h_2026-11-19.py - sync + tok[0] right after iq_embed_rows: embed itself or the rms behind it.
import pathlib
import sys

Q = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/engine/src/qwen35/q36_engine.cu")
s = Q.read_text(encoding="utf-8")

EDITS = [
    ("        K::iq_embed_rows(m->embd_type, m->embd, m->embd_row, tok, T, N, x, st);\n",
     "        K::iq_embed_rows(m->embd_type, m->embd, m->embd_row, tok, T, N, x, st);\n"
     "        if (T <= 8) {\n"
     "            cudaError_t e_ = cudaStreamSynchronize(st);\n"
     "            int32_t tk_ = -1; cudaMemcpy(&tk_, tok, 4, cudaMemcpyDeviceToHost);\n"
     "            std::fprintf(stderr, \"P4H emb T=%d rc=%d tok0=%d\\n\", T, (int) e_, (int) tk_);\n"
     "        }\n"),
]


def main() -> int:
    global s
    if len(sys.argv) != 2 or sys.argv[1] not in ("--apply", "--revert"):
        print("usage: diag_p4h --apply|--revert"); return 2
    if sys.argv[1] == "--revert":
        for old, new in EDITS:
            if new in s:
                s = s.replace(new, old)
        Q.write_text(s, encoding="utf-8")
        print("diag_p4h reverted")
        return 0
    for old, new in EDITS:
        if new in s:
            print("already present"); continue
        n = s.count(old)
        if n != 1:
            print(f"ANCHOR x{n}"); return 1
        s = s.replace(old, new)
    Q.write_text(s, encoding="utf-8")
    print("diag_p4h applied")
    return 0


sys.exit(main())
