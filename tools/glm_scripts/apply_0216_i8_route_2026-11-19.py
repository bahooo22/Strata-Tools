#!/usr/bin/env python
# apply_0216_i8_route_2026-11-19.py - P1: the prompt chunks of a build without MMQ take our own int8 expert
# kernels (native_expert_i8) where they cover the layer; grouped kernels stay the fallback.  Apply AFTER the
# P0+P2 patch (apply_0216_prompt_accel_2026-11-19.py) and only when its build is green.
# Modes: --check / --apply / --selftest (same engine as the P0 script).  Every anchor must occur once.
import argparse
import datetime
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve()
BACKUP_DIR = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-19_session/patches-backup")
ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/engine")
Q36 = "src/qwen35/q36_engine.cu"

EDITS = [
    (Q36,
     "    void *q8, *xq, *escr;",
     "    void *q8, *xq, *escr;\n    void *i8xq = nullptr, *i8scr = nullptr;   // 0216-accel P1: int8 expert path (activations, scratch)",
     "P1-1 fields"),
    (Q36,
     "        CK(cudaMalloc(&escr, K::native_expert_scratch_bytes((int64_t) (T * Kp), (int64_t) FF)));",
     "        CK(cudaMalloc(&escr, K::native_expert_scratch_bytes((int64_t) (T * Kp), (int64_t) FF)));\n"
     "        if (!use_mmq) {   // 0216-accel P1: the int8 prompt kernels' activation image and scratch\n"
     "            const int64_t nent = (int64_t) T * Kp;\n"
     "            const int64_t capg = std::min<int64_t>(nent, (int64_t) g.n_expert) + 1;\n"
     "            CK(cudaMalloc(&i8xq, (size_t) T * (size_t) (N / 32) * 36));\n"
     "            CK(cudaMalloc(&i8scr, K::native_expert_i8_scratch_bytes(nent, capg, (int64_t) FF)));\n"
     "        }",
     "P1-2 buffers"),
    (Q36,
     "            if (!xq_post) quant(h, N, T, xq);\n"
     "            K::native_expert_grouped(L.L, grp_ptr, grp_start, n_groups, ent_dst, ent_tok,\n"
     "                                     std::min<int64_t>(n_ent, g.n_expert), n_ent, xq, escr, eparts, st);\n"
     "            if (!stream_base && lhy(li)) stream_done();",
     "            if (!xq_post) quant(h, N, T, xq);\n"
     "            const bool i8_l = i8xq && K::native_expert_i8_supported(L.L) &&\n"
     "                              K::native_expert_i8_prompt(L.L, n_ent / std::max<int64_t>(1, ((int64_t) g.n_expert + 15) / 16));   // entries per 16-expert group\n"
     "            if (i8_l) {   // 0216-accel P1: our int8 dot-product kernels (DP4A on sm_86)\n"
     "                K::native_expert_i8_quantize(h, T, N, i8xq, st);\n"
     "                K::native_expert_i8(L.L, grp_ptr, grp_start, n_groups, ent_dst, ent_tok,\n"
     "                                    std::min<int64_t>(n_ent, g.n_expert) + 1, n_ent, i8xq, i8scr, eparts, st);\n"
     "            } else {\n"
     "                K::native_expert_grouped(L.L, grp_ptr, grp_start, n_groups, ent_dst, ent_tok,\n"
     "                                         std::min<int64_t>(n_ent, g.n_expert), n_ent, xq, escr, eparts, st);\n"
     "            }\n"
     "            if (!stream_base && lhy(li)) stream_done();",
     "P1-3 dispatch"),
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
    print(f"root: {ROOT}")
    plan = []
    for rel, old, new, label in EDITS:
        path = ROOT / rel
        if not path.is_file():
            print(f"FAIL {label}: missing {path}")
            return 1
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
    keep = BACKUP_DIR / f"{pathlib.Path(Q36).name}.i8.{stamp}.bak"
    shutil.copy2(ROOT / Q36, keep)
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
