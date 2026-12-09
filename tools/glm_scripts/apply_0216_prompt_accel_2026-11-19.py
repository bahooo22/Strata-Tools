#!/usr/bin/env python
# apply_0216_prompt_accel_2026-11-19.py - P0 (streamed GPU prompt route) + P2 (IQ4_XS down) for Strata 0.2.16.
# Idempotent: every anchor must occur exactly once; a file already carrying the new text is skipped ("ALREADY").
# Modes: --check (no writes), --apply (backup + write), --selftest (sabotage of the replacement engine).
# Exit codes: 0 all anchors found / all applied; 1 an anchor missing or ambiguous; 2 bad arguments.
import argparse
import datetime
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve()
BACKUP_DIR = pathlib.Path(
    r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-19_session/patches-backup"
)


def find_root() -> pathlib.Path:
    for p in [HERE] + list(HERE.parents) + [pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")]:
        q = p if p.is_dir() else p.parent
        for cand in [q, q / "engine"]:
            if (cand / "src" / "qwen35" / "q36_engine.cu").is_file():
                return cand
    raise SystemExit("root not found: q36_engine.cu not located")


ROOT = find_root()

Q36 = "src/qwen35/q36_engine.cu"
FUSED = "src/prefill/moe_fused_iq.cu"
I8 = "src/kernels/cuda/i8_expert.cuh"
BENCH = "tests/cuda/prefill_expert_paths_bench.cpp"

# (file, old, new, label)
EDITS = [
    # ---- P0: staging without MMQ
    (Q36,
     "const size_t staging = E.use_mmq && E.main_hybrid ? 2 * (max_layer + kMmqTail) : 0;",
     "const size_t staging = E.main_hybrid ? 2 * (max_layer + kMmqTail) : 0;   // 0216-accel P0: the prompt stream exists without MMQ",
     "P0-1 staging"),
    (Q36,
     "    if (!E.use_mmq) E.hybrid_t = E.tmax;   // no streamed prompt path: every batch on slots + the pool",
     "    // 0216-accel P0: the prompt chunks stream even without MMQ (they no longer fall back to the CPU pool)",
     "P0-2 hybrid_t"),
    # ---- P0: arm the stream in forward() and forward_super()
    (Q36,
     "        if (main_hybrid && T > hybrid_t && use_mmq) {\n"
     "            std::vector<int> seq;\n"
     "            for (size_t l = 0; l < m->layers.size(); ++l)\n"
     "                if (lhy(l) && mmq_layer[l] != 0) seq.push_back((int) l);\n"
     "            stream_begin(seq);\n"
     "        }",
     "        if (main_hybrid && T > hybrid_t) {   // 0216-accel P0: the stream is armed without MMQ too\n"
     "            std::vector<int> seq;\n"
     "            for (size_t l = 0; l < m->layers.size(); ++l)\n"
     "                if (lhy(l) && (mmq_layer[l] != 0 || !use_mmq)) seq.push_back((int) l);\n"
     "            stream_begin(seq);\n"
     "        }",
     "P0-3 forward stream"),
    (Q36,
     "        if (main_hybrid && use_mmq) {\n"
     "            std::vector<int> seq;\n"
     "            for (size_t l = 0; l < m->layers.size(); ++l)\n"
     "                if (lhy(l) && mmq_layer[l] != 0) seq.push_back((int) l);\n"
     "            stream_begin(seq);\n"
     "        }\n"
     "        K::iq_embed_rows(m->embd_type, m->embd, m->embd_row, tok_super, T, N, xsuper, st);",
     "        if (main_hybrid) {   // 0216-accel P0: super-chunk streams without MMQ too\n"
     "            std::vector<int> seq;\n"
     "            for (size_t l = 0; l < m->layers.size(); ++l)\n"
     "                if (lhy(l) && (mmq_layer[l] != 0 || !use_mmq)) seq.push_back((int) l);\n"
     "            stream_begin(seq);\n"
     "        }\n"
     "        K::iq_embed_rows(m->embd_type, m->embd, m->embd_row, tok_super, T, N, xsuper, st);",
     "P0-4 super stream"),
    (Q36,
     "const uint8_t* sb = (main_hybrid && use_mmq && lhy(l) && mmq_layer[l] != 0) ? stream_take((int) l) : nullptr;",
     "const uint8_t* sb = (main_hybrid && lhy(l) && (mmq_layer[l] != 0 || !use_mmq)) ? stream_take((int) l) : nullptr;   // 0216-accel P0",
     "P0-5 super take"),
    # ---- P0: route prompt chunks to the GPU grouped kernels without MMQ
    (Q36,
     "        const bool layer_mmq = use_mmq && mmq_layer[li] != 0;\n"
     "        const bool hy_rows = lhy(li) && (T <= hybrid_t || !main_hybrid || !layer_mmq);\n"
     "        const bool mmq_rows = !hy_rows && T > kGemmT && layer_mmq;\n"
     "        if (!(!mmq_rows && route_group(L, hy_rows ? hy[li].slot_of_d : nullptr, T, ext ? (int) g.n_expert + 1 : (int) g.n_expert)))",
     "        const bool layer_mmq = use_mmq && mmq_layer[li] != 0;\n"
     "        // 0216-accel P0: a build without MMQ streams the prompt layer (stage[b]) and runs its experts on the GPU\n"
     "        // grouped kernels; decode keeps the slots + the CPU pool (hy_rows).\n"
     "        const bool grp_prompt = !use_mmq && T > kGemmT && K::native_expert_supported(L.L.gu_type, L.L.d_type, N, FF);\n"
     "        const bool hy_rows = lhy(li) && (T <= hybrid_t || !main_hybrid || (!layer_mmq && !grp_prompt));\n"
     "        const bool mmq_rows = !hy_rows && T > kGemmT && layer_mmq;\n"
     "        if (!(!(mmq_rows || grp_prompt) && route_group(L, hy_rows ? hy[li].slot_of_d : nullptr, T, ext ? (int) g.n_expert + 1 : (int) g.n_expert)))",
     "P0-6 routing"),
    (Q36,
     "        } else {\n"
     "            group_entries(L, nullptr, T);\n"
     "            if (!xq_post) quant(h, N, T, xq);   // the experts' and the shared expert's input\n"
     "            K::native_expert_grouped(L.L, grp_ptr, grp_start, n_groups, ent_dst, ent_tok,\n"
     "                                     std::min<int64_t>(n_ent, g.n_expert), n_ent, xq, escr, eparts, st);\n"
     "        }",
     "        } else if (grp_prompt) {   // 0216-accel P0: the streamed layer's experts, grouped by the full expert id\n"
     "            const uint8_t* wbase = stream_base ? stream_base : (lhy(li) ? stream_take((int) li) : L.blobs);\n"
     "            group_entries(L, nullptr, T, wbase);\n"
     "            if (!xq_post) quant(h, N, T, xq);\n"
     "            K::native_expert_grouped(L.L, grp_ptr, grp_start, n_groups, ent_dst, ent_tok,\n"
     "                                     std::min<int64_t>(n_ent, g.n_expert), n_ent, xq, escr, eparts, st);\n"
     "            if (!stream_base && lhy(li)) stream_done();\n"
     "        } else {\n"
     "            group_entries(L, nullptr, T);\n"
     "            if (!xq_post) quant(h, N, T, xq);   // the experts' and the shared expert's input\n"
     "            K::native_expert_grouped(L.L, grp_ptr, grp_start, n_groups, ent_dst, ent_tok,\n"
     "                                     std::min<int64_t>(n_ent, g.n_expert), n_ent, xq, escr, eparts, st);\n"
     "        }",
     "P0-7 grouped branch"),
    # ---- P0: blob base override for the grouping
    (Q36,
     "    void group_entries(const Layer& L, const int32_t* slot_of, int T) {",
     "    void group_entries(const Layer& L, const int32_t* slot_of, int T, const uint8_t* base = nullptr) {   // 0216-accel P0: base = a streamed layer",
     "P0-8 group_entries sig"),
    (Q36,
     "                q36k::k_group_small<true><<<1, 64, 0, st>>>(ids, n_ent, Kp, slot_of, L.blobs, L.stride, grp_ptr, grp_start,",
     "                q36k::k_group_small<true><<<1, 64, 0, st>>>(ids, n_ent, Kp, slot_of, base ? base : L.blobs, L.stride, grp_ptr, grp_start,",
     "P0-9 group_small true"),
    (Q36,
     "                q36k::k_group_small<false><<<1, 64, 0, st>>>(ids, n_ent, Kp, nullptr, L.blobs, L.stride, grp_ptr, grp_start,",
     "                q36k::k_group_small<false><<<1, 64, 0, st>>>(ids, n_ent, Kp, nullptr, base ? base : L.blobs, L.stride, grp_ptr, grp_start,",
     "P0-10 group_small false"),
    (Q36,
     "        group_old(L, slot_of, T, grp_ptr, grp_start, n_groups, ent_dst, ent_tok);",
     "        group_old(L, slot_of, T, grp_ptr, grp_start, n_groups, ent_dst, ent_tok, base);",
     "P0-11 group_old call"),
    (Q36,
     "    void group_old(const Layer& L, const int32_t* slot_of, int T, unsigned long long* o_ptr, int32_t* o_start, int32_t* o_ng,\n"
     "                   int32_t* o_dst, int32_t* o_tok) {",
     "    void group_old(const Layer& L, const int32_t* slot_of, int T, unsigned long long* o_ptr, int32_t* o_start, int32_t* o_ng,\n"
     "                   int32_t* o_dst, int32_t* o_tok, const uint8_t* base = nullptr) {",
     "P0-12 group_old sig"),
    (Q36,
     "            k_group_hy<<<1, kThreads, 0, st>>>(ids, n_ent, Kp, (int) m->g.n_expert, slot_of, L.blobs, L.stride, o_ptr, o_start,",
     "            k_group_hy<<<1, kThreads, 0, st>>>(ids, n_ent, Kp, (int) m->g.n_expert, slot_of, base ? base : L.blobs, L.stride, o_ptr, o_start,",
     "P0-13 group_hy blobs"),
    (Q36,
     "            k_group<<<1, kThreads, 0, st>>>(ids, n_ent, Kp, (int) m->g.n_expert, L.blobs, L.stride, o_ptr, o_start, o_ng, o_dst,",
     "            k_group<<<1, kThreads, 0, st>>>(ids, n_ent, Kp, (int) m->g.n_expert, base ? base : L.blobs, L.stride, o_ptr, o_start, o_ng, o_dst,",
     "P0-14 group blobs"),
    # ---- P2: IQ4_XS as a down type
    (FUSED,
     "    return t == T_Q2_0 || t == T_IQ4_NL\n",
     "    return t == T_Q2_0 || t == T_IQ4_NL || t == T_IQ4_XS   // 0216-accel P2: the IQ4_XS packs' down (KAT, Huihui)\n",
     "P2-1 fused d_covered"),
    (I8,
     "constexpr bool i8_d_type(int t) { return t == 20 || t == 42 || t == 6 || t == 8 || t == 7 || t == 13 || t == 14; }",
     "constexpr bool i8_d_type(int t) { return t == 20 || t == 42 || t == 6 || t == 8 || t == 7 || t == 13 || t == 14 || t == 23; }   // 23: IQ4_XS down (0216-accel P2)",
     "P2-2 i8_d_type"),
    (BENCH,
     '{GGML_TYPE_IQ4_XS, GGML_TYPE_IQ4_NL, "IQ4_XS / IQ4_NL"},',
     '{GGML_TYPE_IQ4_XS, GGML_TYPE_IQ4_NL, "IQ4_XS / IQ4_NL"},\n'
     '        {GGML_TYPE_IQ4_XS, GGML_TYPE_IQ4_XS, "IQ4_XS / IQ4_XS"},   // 0216-accel P2: the KAT/Huihui packs',
     "P2-3 bench pair"),
]


def replace_once(path: pathlib.Path, old: str, new: str) -> str:
    s = path.read_text(encoding="utf-8")
    if new in s:
        return "ALREADY"
    n = s.count(old)
    if n != 1:
        raise RuntimeError(f"{path}: anchor count {n} (need 1): {old.splitlines()[0][:90]!r}")
    path.write_text(s.replace(old, new), encoding="utf-8")
    return "APPLIED"


def selftest() -> int:
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p = pathlib.Path(td) / "t.cu"
        p.write_text("A\nB\n", encoding="utf-8")
        assert replace_once(p, "A", "X") == "APPLIED"
        assert replace_once(p, "A", "X") == "ALREADY"
        p.write_text("no anchor\n", encoding="utf-8")
        try:
            replace_once(p, "A", "X")
        except RuntimeError:
            print("selftest: missing anchor rejected rc=0")
            return 0
        print("selftest FAILED: missing anchor accepted")
        return 1


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true")
    g.add_argument("--apply", action="store_true")
    g.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    print(f"root: {ROOT}")
    plan = []
    for rel, old, new, label in EDITS:
        path = ROOT / rel
        if not path.is_file():
            print(f"FAIL {label}: missing file {path}")
            return 1
        s = path.read_text(encoding="utf-8")
        state = "ALREADY" if new in s else ("OK" if s.count(old) == 1 else f"ANCHOR x{s.count(old)}")
        print(f"{state:10s} {label:24s} {rel}")
        if state.startswith("ANCHOR"):
            return 1
        plan.append((path, old, new, label))
    if a.check:
        print("check: all anchors present; nothing written")
        return 0
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%H%M%S")
    touched = {}
    for path, old, new, label in plan:
        if path in touched:
            continue
        keep = BACKUP_DIR / f"{path.name}.{stamp}.bak"
        shutil.copy2(path, keep)
        touched[path] = keep
        print(f"backup {path.name} -> {keep}")
    bad = 0
    for path, old, new, label in plan:
        try:
            r = replace_once(path, old, new)
            print(f"{r:8s} {label}")
        except RuntimeError as e:
            print(f"FAIL {label}: {e}")
            bad += 1
    for path in touched:
        print(f"touched: {path}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
