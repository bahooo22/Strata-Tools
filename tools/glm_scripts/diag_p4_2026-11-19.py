#!/usr/bin/env python
# diag_p4_2026-11-19.py - TEMPORARY diagnostics: print the exact fused step that fails in q36.
import pathlib

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/engine")
Q = ROOT / "src/qwen35/q36_engine.cu"
old = '''                strata::prefill::fused_q36::quantize_act_native(h, T, N, fxa, st);
                strata::prefill::fused::group(ids, (int64_t) n_ent, (int) Kp, (int) g.n_expert, fscr, fslot, fsrc, st);'''
new = '''                strata::prefill::fused_q36::quantize_act_native(h, T, N, fxa, st);
                CK(cudaStreamSynchronize(st));
                static int dbg_n = 0;
                if (dbg_n < 400) std::fprintf(stderr, "P4DBG li=%d T=%d n_ent=%lld quant ok\\n", (int) li, T, (long long) n_ent);
                strata::prefill::fused::group(ids, (int64_t) n_ent, (int) Kp, (int) g.n_expert, fscr, fslot, fsrc, st);
                CK(cudaStreamSynchronize(st));
                if (dbg_n < 400) std::fprintf(stderr, "P4DBG li=%d group ok\\n", (int) li);'''
s = Q.read_text(encoding="utf-8")
assert new not in s and s.count(old) == 1, "anchor"
Q.write_text(s.replace(old, new), encoding="utf-8")

old2 = '''                    strata::prefill::fused_q36::experts_native_ext(bt, ng, (int) g.n_expert, (int64_t) n_ent, fscr,
                                                                   fxa, fsrc, fha, eparts, st);'''
new2 = '''                    strata::prefill::fused_q36::experts_native_ext(bt, ng, (int) g.n_expert, (int64_t) n_ent, fscr,
                                                                   fxa, fsrc, fha, eparts, st);
                    CK(cudaStreamSynchronize(st));
                    if (dbg_n++ < 400) std::fprintf(stderr, "P4DBG li=%d e0=%d e1=%d experts ok\\n", (int) li, e0, (int) bt.e1);'''
s = Q.read_text(encoding="utf-8")
assert new2 not in s and s.count(old2) == 1, "anchor2"
Q.write_text(s.replace(old2, new2), encoding="utf-8")
print("diag applied")
