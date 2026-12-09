#!/usr/bin/env python
# apply_0216_fused_route_2026-11-19.py - P4: the q36 prompt chunks take the fused int8 expert kernels
# (moe_fused_iq_q36) BEFORE the int8 dot-product kernels.  Base: accel/all (P0+P1 present).
# Modes: --check / --apply / --selftest.
import argparse
import datetime
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve()
BACKUP = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-19_session/patches-backup")
ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/engine")
Q36 = "src/qwen35/q36_engine.cu"

EDITS = [
    (Q36,
     "    void *i8xq = nullptr, *i8scr = nullptr;   // 0216-accel P1: int8 expert path (activations, scratch)",
     "    void *i8xq = nullptr, *i8scr = nullptr;   // 0216-accel P1: int8 expert path (activations, scratch)\n"
     "    void *fxa = nullptr, *fha = nullptr, *fscr = nullptr;   // 0216-accel P4: fused kernels' activations, H, group tables\n"
     "    int32_t *fslot = nullptr, *fsrc = nullptr;",
     "P4-1 fields"),
    (Q36,
     "            CK(cudaMalloc(&i8scr, K::native_expert_i8_scratch_bytes(nent, capg, (int64_t) FF)));\n"
     "        }",
     "            CK(cudaMalloc(&i8scr, K::native_expert_i8_scratch_bytes(nent, capg, (int64_t) FF)));\n"
     "            // 0216-accel P4: the fused q36 kernels' buffers (same sizes the bench's FusedPath uses)\n"
     "            CK(cudaMalloc(&fxa, strata::prefill::fused::act_bytes(T, N)));\n"
     "            CK(cudaMalloc(&fha, strata::prefill::fused::act_bytes(nent, FF)));\n"
     "            CK(cudaMalloc(&fscr, strata::prefill::fused::group_bytes(nent, (int) g.n_expert)));\n"
     "            CK(cudaMalloc(&fslot, (size_t) nent * 4));\n"
     "            CK(cudaMalloc(&fsrc, (size_t) nent * 4));\n"
     "        }",
     "P4-2 buffers"),
    (Q36,
     "            const bool i8_l = i8xq && K::native_expert_i8_supported(L.L) &&\n"
     "                              K::native_expert_i8_prompt(L.L, n_ent / std::max<int64_t>(1, ((int64_t) g.n_expert + 15) / 16));   // entries per 16-expert group\n"
     "            if (i8_l) {   // 0216-accel P1: our int8 dot-product kernels (DP4A on sm_86)",
     "            const bool fused_ok = fxa && strata::prefill::fused_q36::native_supported_ext(L.L.gu_type, L.L.d_type);\n"
     "            const bool i8_l = i8xq && K::native_expert_i8_supported(L.L) &&\n"
     "                              K::native_expert_i8_prompt(L.L, n_ent / std::max<int64_t>(1, ((int64_t) g.n_expert + 15) / 16));   // entries per 16-expert group\n"
     "            if (fused_ok) {   // 0216-accel P4: the fused int8 prompt kernels come first (2.4x int8 on 8K)\n"
     "                static bool said_fused = false;\n"
     "                if (!said_fused) { said_fused = true; std::fprintf(stderr, \"strata-q36: prompt experts on the fused int8 kernels (0216-accel)\\n\"); }\n"
     "                strata::prefill::fused_q36::quantize_act_native(h, T, N, fxa, st);\n"
     "                strata::prefill::fused::group(ids, (int64_t) n_ent, (int) Kp, (int) g.n_expert, fscr, fslot, fsrc, st);\n"
     "                strata::prefill::fused_q36::NativeGeom ng{};\n"
     "                ng.gu_type = (int) L.L.gu_type; ng.d_type = (int) L.L.d_type;\n"
     "                ng.gu_row = (size_t) L.L.gu_row; ng.d_row = (size_t) L.L.d_row;\n"
     "                ng.up_off = (size_t) L.L.up_off; ng.down_off = (size_t) L.L.down_off;\n"
     "                for (int e0 = 0; e0 < (int) g.n_expert; e0 += strata::prefill::fused_q36::kQ36MaxBatch) {\n"
     "                    strata::prefill::fused_q36::Batch bt;\n"
     "                    bt.e0 = e0;\n"
     "                    bt.e1 = std::min((int) g.n_expert, e0 + strata::prefill::fused_q36::kQ36MaxBatch);\n"
     "                    for (int e = bt.e0; e < bt.e1; ++e) bt.blob[e - bt.e0] = wbase + (size_t) e * L.stride;\n"
     "                    strata::prefill::fused_q36::experts_native_ext(bt, ng, (int) g.n_expert, (int64_t) n_ent, fscr,\n"
     "                                                                   fxa, fsrc, fha, eparts, st);\n"
     "                }\n"
     "                prow = fslot;   // dm is written by group row: place_kernel's slot[entry] is that row, src[p] is the token\n"
     "            } else if (i8_l) {   // 0216-accel P1: our int8 dot-product kernels (DP4A on sm_86)",
     "P4-3 dispatch"),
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
        try:
            replace_once(p, "A", "Y")
        except RuntimeError:
            print("selftest: missing anchor rejected rc=0")
            return 0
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
    path = ROOT / Q36
    if not path.is_file():
        print(f"missing {path}"); return 1
    s = path.read_text(encoding="utf-8")
    plan = []
    for rel, old, new, label in EDITS:
        state = "ALREADY" if new in s else ("OK" if s.count(old) == 1 else f"ANCHOR x{s.count(old)}")
        print(f"{state:10s} {label}")
        if state.startswith("ANCHOR"):
            return 1
        plan.append((old, new, label))
    if a.check:
        print("check: all anchors present; nothing written")
        return 0
    BACKUP.mkdir(parents=True, exist_ok=True)
    keep = BACKUP / f"{path.name}.fused.{datetime.datetime.now():%H%M%S}.bak"
    shutil.copy2(path, keep)
    print(f"backup -> {keep}")
    bad = 0
    for old, new, label in plan:
        try:
            print(f"{replace_once(path, old, new):8s} {label}")
        except RuntimeError as e:
            print(f"FAIL {label}: {e}")
            bad += 1
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
