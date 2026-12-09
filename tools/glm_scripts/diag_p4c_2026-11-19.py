#!/usr/bin/env python
# diag_p4c_2026-11-19.py - marker after moe_end on the last layers and on every non-2048 chunk.
import pathlib
Q = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/engine/src/qwen35/q36_engine.cu")
s = Q.read_text(encoding="utf-8")
old = "        moe_end(T, prow, sy, ext ? logits_r + g.n_expert : sgate, wn, hout, ext ? (int) g.n_expert + 1 : 1);"
new = old + ("\n        if ((int) li >= 38 || T != 2048) {\n"
             "            cudaError_t e_ = cudaStreamSynchronize(st);\n"
             "            std::fprintf(stderr, \"P4DBG end li=%d T=%d sync=%d\\n\", (int) li, T, (int) e_);\n"
             "        }")
assert new not in s and s.count(old) == 1, "anchor end"
Q.write_text(s.replace(old, new), encoding="utf-8")
print("diag3 applied")
