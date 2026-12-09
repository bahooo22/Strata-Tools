#!/usr/bin/env python
# apply_0216_q4nl_gu_2026-11-19.py - P3: the fused prompt kernels take an IQ4_NL gate/up (the HauhauCS IQ4_NL pack),
# opt-in with STRATA_PF_FUSED_Q4NL=1.  Apply after P0+P2 and a green build of it.
# Modes: --check / --apply / --selftest.  Every anchor must occur exactly once.
import argparse
import datetime
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve()
BACKUP_DIR = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-19_session/patches-backup")
ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/engine")
FUSED = "src/prefill/moe_fused_iq.cu"

EDITS = [
    (FUSED,
     "    bool q6k = false;   // sm_80+ with STRATA_PF_FUSED_Q6K=1: the Q6_K gate/up kernels, and the Q8_0 down ones behind them (opt-in, phase 4)",
     "    bool q6k = false;  // sm_80+ with STRATA_PF_FUSED_Q6K=1: the Q6_K gate/up kernels, and the Q8_0 down ones behind them (opt-in, phase 4)\n"
     "    bool q4nlgu = false;   // 0216-accel P3: STRATA_PF_FUSED_Q4NL=1 - an IQ4_NL gate/up (the HauhauCS pack)\n"
     "    int occ_q4nlgu = 1;",
     "P3-1 field"),
    (FUSED,
     "            if (int o9 = 1 << 20, o10 = 1 << 20; q6k_cuda_requested() && setup_ww<T_Q6_K, true, 2>(o9) && setup_ww<T_Q8_0, false, 2>(o10)) {\n"
     "                d.q6k = true;\n"
     "                d.occ_q6k = o9;\n"
     "                d.occ_kq8 = o10;\n"
     "            }",
     "            if (int o9 = 1 << 20, o10 = 1 << 20; q6k_cuda_requested() && setup_ww<T_Q6_K, true, 2>(o9) && setup_ww<T_Q8_0, false, 2>(o10)) {\n"
     "                d.q6k = true;\n"
     "                d.occ_q6k = o9;\n"
     "                d.occ_kq8 = o10;\n"
     "            }\n"
     "            static const bool q4nlgu = [] {   // 0216-accel P3\n"
     "                const char* v = std::getenv(\"STRATA_PF_FUSED_Q4NL\");\n"
     "                return v != nullptr && v[0] == '1';\n"
     "            }();\n"
     "            if (int o11 = 1 << 20; q4nlgu && setup_ww<T_IQ4_NL, true, 2>(o11)) { d.q4nlgu = true; d.occ_q4nlgu = o11; }",
     "P3-2 setup"),
    (FUSED,
     "    return t == T_IQ2_XXS || t == T_IQ2_XS || t == T_IQ2_S || t == T_IQ3_XXS || t == T_IQ3_S || t == T_IQ4_XS\n",
     "    return t == T_IQ2_XXS || t == T_IQ2_XS || t == T_IQ2_S || t == T_IQ3_XXS || t == T_IQ3_S || t == T_IQ4_XS\n"
     "           || (t == T_IQ4_NL && dev_info().q4nlgu)   // 0216-accel P3: opt-in IQ4_NL gate/up (HauhauCS)\n",
     "P3-3 covered"),
]


def replace_once(path: pathlib.Path, old: str, new: str) -> str:
    s = path.read_text(encoding="utf-8")
    if new in s:
        return "ALREADY"
    n = s.count(old)
    if n != 1:
        raise RuntimeError(f"{path}: anchor count {n} (need 1)")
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
    print(f"root: {ROOT}")
    plan = []
    for rel, old, new, label in EDITS:
        path = ROOT / rel
        s = path.read_text(encoding="utf-8")
        state = "ALREADY" if new in s else ("OK" if s.count(old) == 1 else f"ANCHOR x{s.count(old)}")
        print(f"{state:10s} {label}")
        if state.startswith("ANCHOR"):
            return 1
        plan.append((path, old, new, label))
    if a.check:
        print("check: all anchors present; nothing written")
        return 0
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%H%M%S")
    keep = BACKUP_DIR / f"{pathlib.Path(FUSED).name}.q4nl.{stamp}.bak"
    shutil.copy2(ROOT / FUSED, keep)
    print(f"backup -> {keep}")
    bad = 0
    for path, old, new, label in plan:
        try:
            print(f"{replace_once(path, old, new):8s} {label}")
        except RuntimeError as e:
            print(f"FAIL {label}: {e}")
            bad += 1
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
