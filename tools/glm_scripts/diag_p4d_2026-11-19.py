#!/usr/bin/env python
# diag_p4d_2026-11-19.py - P4 localisation: a stream sync after every fused step and before
# the CPU half's H2D, so a sticky error is told apart from a real one in the copy.
import pathlib
import sys

Q = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/engine/src/qwen35/q36_engine.cu")
s = Q.read_text(encoding="utf-8")

EDITS = []

EDITS.append((
    "                strata::prefill::fused_q36::quantize_act_native(h, T, N, fxa, st);\n",
    "                strata::prefill::fused_q36::quantize_act_native(h, T, N, fxa, st);\n"
    "                { cudaError_t e_ = cudaStreamSynchronize(st); std::fprintf(stderr, \"P4D qact li=%d T=%d rc=%d\\n\", (int) li, T, (int) e_); }\n",
))

EDITS.append((
    "                strata::prefill::fused::group(ids, (int64_t) n_ent, (int) Kp, (int) g.n_expert, fscr, fslot, fsrc, st);\n",
    "                strata::prefill::fused::group(ids, (int64_t) n_ent, (int) Kp, (int) g.n_expert, fscr, fslot, fsrc, st);\n"
    "                { cudaError_t e_ = cudaStreamSynchronize(st); std::fprintf(stderr, \"P4D grp li=%d T=%d n=%lld ne=%lld rc=%d\\n\", (int) li, T, (long long) n_ent, (long long) g.n_expert, (int) e_); }\n",
))

EDITS.append((
    "                                                                   fxa, fsrc, fha, eparts, st);\n",
    "                                                                   fxa, fsrc, fha, eparts, st);\n"
    "                    { cudaError_t e_ = cudaStreamSynchronize(st); std::fprintf(stderr, \"P4D exp li=%d T=%d e0=%d e1=%d rc=%d\\n\", (int) li, T, bt.e0, bt.e1, (int) e_); }\n",
))

EDITS.append((
    "        if (n_miss == 0) return;\n"
    "        pool->run_split_multi_native(H.fmt, jobs.data(), (int) jobs.size());\n"
    "        hy_cpu_ms += ms_since(t0);\n"
    "        CK(cudaMemcpyAsync(ecpu, cpu_out, (size_t) n_ent * N * 4, cudaMemcpyHostToDevice, st));\n",
    "        if (n_miss == 0) return;\n"
    "        pool->run_split_multi_native(H.fmt, jobs.data(), (int) jobs.size());\n"
    "        hy_cpu_ms += ms_since(t0);\n"
    "        { cudaError_t e_ = cudaStreamSynchronize(st); std::fprintf(stderr, \"P4D cpu li=%d T=%d n_ent=%d n_miss=%d pre=%d\\n\", (int) li, T, n_ent, n_miss, (int) e_); }\n"
    "        CK(cudaMemcpyAsync(ecpu, cpu_out, (size_t) n_ent * N * 4, cudaMemcpyHostToDevice, st));\n",
))


def main() -> int:
    global s
    if len(sys.argv) != 2 or sys.argv[1] not in ("--apply", "--revert"):
        print("usage: diag_p4d --apply|--revert"); return 2
    if sys.argv[1] == "--revert":
        for old, new in EDITS:
            if new in s:
                s2 = s.replace(new, old)
                if s2 == s:
                    print("revert: already clean"); continue
                s = s2
        Q.write_text(s, encoding="utf-8")
        print("diag_p4d reverted")
        return 0
    for old, new in EDITS:
        if new in s:
            print("already present"); continue
        n = s.count(old)
        if n != 1:
            print(f"ANCHOR x{n}: {old.splitlines()[0][:100]!r}"); return 1
        s = s.replace(old, new)
    Q.write_text(s, encoding="utf-8")
    print("diag_p4d applied")
    return 0


sys.exit(main())
