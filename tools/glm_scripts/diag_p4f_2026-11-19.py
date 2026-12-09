#!/usr/bin/env python
# diag_p4f_2026-11-19.py - sync at the start of a decode forward and inside moe_hybrid_gpu:
# the first kernel that reports the sticky error names the broken buffer.
import pathlib
import sys

Q = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/engine/src/qwen35/q36_engine.cu")
s = Q.read_text(encoding="utf-8")

EDITS = [
    # forward: after the embedding rows and the first rms, before the layers
    ("        k_rms<<<T, kThreads, 0, st>>>(x, m->layers[0].attn_norm, h, N, m->eps);   // later layers: from k_moe_out\n",
     "        k_rms<<<T, kThreads, 0, st>>>(x, m->layers[0].attn_norm, h, N, m->eps);   // later layers: from k_moe_out\n"
     "        if (T <= 8) { cudaError_t e_ = cudaStreamSynchronize(st); std::fprintf(stderr, \"P4F fwd T=%d rc=%d\\n\", T, (int) e_); }\n"),
    # moe_hybrid_gpu: after the two host copies
    ("        CK(cudaEventRecord(ev_route, st));\n        group_entries(L, hy[li].slot_of_d, T);\n",
     "        CK(cudaEventRecord(ev_route, st));\n"
     "        if (T <= 8) { cudaError_t e_ = cudaStreamSynchronize(st); std::fprintf(stderr, \"P4F hyh li=%d T=%d rc=%d\\n\", (int) li, T, (int) e_); }\n"
     "        group_entries(L, hy[li].slot_of_d, T);\n"),
    # moe_hybrid_gpu: after the resident experts' kernel
    ("        K::native_expert_grouped(L.L, grp_ptr, grp_start, n_groups, ent_dst, ent_tok,\n"
     "                                 std::min<int64_t>(n_ent, g.n_expert), n_ent, xq, escr, eparts, st);\n    }\n",
     "        K::native_expert_grouped(L.L, grp_ptr, grp_start, n_groups, ent_dst, ent_tok,\n"
     "                                 std::min<int64_t>(n_ent, g.n_expert), n_ent, xq, escr, eparts, st);\n"
     "        if (T <= 8) { cudaError_t e_ = cudaStreamSynchronize(st); std::fprintf(stderr, \"P4F hyg li=%d T=%d rc=%d\\n\", (int) li, T, (int) e_); }\n"
     "    }\n"),
]


def main() -> int:
    global s
    if len(sys.argv) != 2 or sys.argv[1] not in ("--apply", "--revert"):
        print("usage: diag_p4f --apply|--revert"); return 2
    if sys.argv[1] == "--revert":
        for old, new in EDITS:
            if new in s:
                s = s.replace(new, old)
        Q.write_text(s, encoding="utf-8")
        print("diag_p4f reverted")
        return 0
    for old, new in EDITS:
        if new in s:
            print("already present"); continue
        n = s.count(old)
        if n != 1:
            print(f"ANCHOR x{n}: {old.splitlines()[0][:90]!r}"); return 1
        s = s.replace(old, new)
    Q.write_text(s, encoding="utf-8")
    print("diag_p4f applied")
    return 0


sys.exit(main())
