#!/usr/bin/env python
# diag_p4b_2026-11-19.py - markers after moe_end and before the CPU-pool copy.
import pathlib
Q = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/engine/src/qwen35/q36_engine.cu")
s = Q.read_text(encoding="utf-8")
old = "        moe_end(T, prow, sy, ext ? logits_r + g.n_expert : sgate, wn, hout, ext ? (int) g.n_expert + 1 : 1);"
new = old + ("\n        CK(cudaStreamSynchronize(st));\n"
             "        static int dbg_end = 0;\n"
             "        if (dbg_end++ < 200) std::fprintf(stderr, \"P4DBG end li=%d T=%d ok\\n\", (int) li, T);")
assert new not in s and s.count(old) == 1, "anchor end"
Q.write_text(s.replace(old, new), encoding="utf-8")

s = Q.read_text(encoding="utf-8")
old2 = "        hy_cpu_ms += ms_since(t0);\n        CK(cudaMemcpyAsync(ecpu, cpu_out, (size_t) n_ent * N * 4, cudaMemcpyHostToDevice, st));"
new2 = ("        hy_cpu_ms += ms_since(t0);\n"
        "        { cudaError_t e_ = cudaGetLastError(); std::fprintf(stderr, \"P4DBG cpu li=%d T=%d n_ent=%lld err=%d\\n\", (int) li, T, (long long) n_ent, (int) e_); }\n"
        "        CK(cudaMemcpyAsync(ecpu, cpu_out, (size_t) n_ent * N * 4, cudaMemcpyHostToDevice, st));")
assert new2 not in s and s.count(old2) == 1, "anchor cpu"
Q.write_text(s.replace(old2, new2), encoding="utf-8")
print("diag2 applied")
