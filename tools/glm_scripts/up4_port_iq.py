#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Port the upstream iq_kernels.cu delta (Q2_K/Q3_K i8 experts, 464a7bde8) into our iq split parts."""
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
N = "\n"


def sub1(t, old, new, label):
    assert t.count(old) == 1, (label, t.count(old), old[:70])
    return t.replace(old, new)


p = root / "engine/src/kernels/cuda/iq/iq_i8_sh9.cuh"
t = p.read_text(encoding="utf-8")
t = sub1(t, "    if (tm != 5) tm = tm <= 2 ? 2 : tm == 3 ? 3 : tm >= 8 && b_ok && ((i8_tile8_type(L.gu_type) && i8_tile8_type(L.d_type)) || rdna23_t8) ? 8 : 4;",
         "    if (tm != 5) tm = tm <= 2 ? 2 : tm == 3 ? 3 : tm >= 8 && b_ok && i8_tile8_allowed(L.gu_type, L.d_type, rdna23_t8) ? 8 : 4;", "tile8")
t = sub1(t, N.join(["        case 42: i8_launch<42, true>(tm, a, s); break;", ""]),
         N.join(["        case 42: i8_launch<42, true>(tm, a, s); break;",
                 "#ifdef STRATA_Q4_OPT", "        case 10: i8_launch<10, true>(tm, a, s); break;",
                 "        case 11: i8_launch<11, true>(tm, a, s); break;", "#endif", ""]), "case gu")
t = sub1(t, "    else if (L.d_type == 12) i8_launch<12, false>(tm, a, s);   // Q4_K down",
         N.join(["#ifdef STRATA_Q4_OPT", "    else if (L.d_type == 10) i8_launch<10, false>(tm, a, s);",
                 "    else if (L.d_type == 11) i8_launch<11, false>(tm, a, s);", "#endif",
                 "    else if (L.d_type == 12) i8_launch<12, false>(tm, a, s);   // Q4_K down"]), "d_type 10/11")
p.write_text(t, encoding="utf-8", newline="\n")
print("iq_i8_sh9.cuh patched")

p = root / "engine/src/kernels/cuda/iq/iq_kernels.cu"
t = p.read_text(encoding="utf-8")
t = sub1(t, '#include "strata/kernels/i8_expert_rule.hpp"\n',
         '#include "strata/kernels/i8_expert_rule.hpp"\n#include "strata/kernels/i8_q2k.hpp"\n#include "strata/kernels/i8_q3k.hpp"\n', "includes")
start = t.find("bool native_expert_i8_supported(const NativeExpertLayout& L) noexcept {")
assert start > 0
end = t.find("void native_expert_i8_quantize(", start)
assert end > start
new_fn = N.join([
    "bool native_expert_i8_supported(const NativeExpertLayout& L) noexcept {",
    "#ifdef STRATA_Q4_OPT   // qwen4-opt: Q4_K (type 12) as the down type, needs a whole number of 256-value super-blocks like Q5_K / Q6_K, and STRATA_Q4_OPT != 0",
    "#if defined(__HIPCC__)",
    "    static const char* const q4_opt_env = std::getenv(\"STRATA_Q4_OPT\");   // q4_opt_lossy: q4_opt_enabled() but not under STRATA_HALO_Q4_EXACT=1 on the Strix Halo; gfx1030 / 1031 / 1032 need only no \"0\" and no EXACT switch (#9647)",
    "    const bool q4_d12_ok = (strata::core::q4_opt_lossy() && (!strata::core::rdna23_exact() || q4_opt_env != nullptr)) || (L.d_type == 12 && !(q4_opt_env != nullptr && q4_opt_env[0] == '0') &&",
    "                           !strata::core::rdna23_exact() && !strata::core::q4_arch_exact() && gfx_arch_is_gfx103x_i8(i8_device_gcn()));",
    "#else",
    "    const bool q4_d12_ok = strata::core::q4_opt_lossy();",
    "#endif",
    "    if (L.d_type == 12 && !q4_d12_ok) return false;",
    "    const bool need_q2k = L.gu_type == 10 || L.d_type == 10;",
    "    const bool need_q3k = L.gu_type == 11 || L.d_type == 11;",
    "    if (need_q2k || need_q3k) {",
    "        // Q2_K and Q3_K can run on generic HIP without opting into other Q4 optimizations.",
    "        // Respect an explicit rollback and every exact mode, even on a mixed pair.",
    "        const char* kq = std::getenv(\"STRATA_EXPERT_I8_KQUANTS\");",
    "        const char* opt = std::getenv(\"STRATA_Q4_OPT\");",
    "        const bool kq_ok = (!need_q2k || i8_q2k_enabled(kq, L.n_embd, L.n_ff)) &&",
    "                           (!need_q3k || i8_q3k_enabled(kq, L.n_embd, L.n_ff));",
    "        if (!kq_ok || (opt && opt[0] == '0') || strata::core::q4_arch_exact()) return false;",
    "#if defined(__HIPCC__)",
    "        if (strata::core::rdna23_exact() || strata::core::r9700_q4_exact() || strata::core::halo_q4_exact()) return false;",
    "#endif",
    "    }",
    "#endif",
    "    return i8_gu_type(L.gu_type) && i8_d_type(L.d_type) && !L.gu_nib && L.tail_off == 0 && L.had_block == 0 && L.n_embd % 256 == 0 &&",
    "           L.n_ff % 128 == 0 && L.n_ff % i8_block_vals(L.d_type) == 0 && L.n_embd % 64 == 0 && L.bytes < ((size_t) 1 << 32) &&   // 32-bit byte offsets inside one expert's blob",
    "           i8_smem_bytes(L.gu_type, L.d_type, 2) <= i8_smem_limit();                  // the smallest tile fits the device's shared memory per block",
    "}",
    "", ""])
t = t[:start] + new_fn + t[end:]
p.write_text(t, encoding="utf-8", newline="\n")
print("iq_kernels.cu supported() replaced")
