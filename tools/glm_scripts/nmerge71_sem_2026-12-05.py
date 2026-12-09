# -*- coding: utf-8 -*-
"""Семантическая сверка по маркерам: ours / upstream / candidate."""
import subprocess, sys, re
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
WT=r"C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd"
OURS="5cf895ea93090869262658fada95486d72ddad2f"; UP="f73230dbdb1834a02c9aca7eb00b7eb1f5c150a0"; CAND="50c04c432124ea3428b06091e64307b03c031eae"
def blob(ref,path):
    r=subprocess.run(["git","-c","core.autocrlf=false","-c","core.fsmonitor=false","-C",WT,"show","%s:%s"%(ref,path)],capture_output=True)
    return r.stdout.decode("utf-8","replace") if r.returncode==0 else None
MARK={
 "engine/src/kernels/cuda/iq_kernels.cu":[r"cc_major_of",r"cc_of\(",r"\bvolta\b",r"\bpascal\b",r"sm_70",r"compute_70",r"\bVDR_",r"kvalues_fp4",r"vec_dot_q2_K_q8_1_impl_mmvq",r"get_int_from_table_16",r"per\[dev\]",r"struct .*per|Per[DS]",r"IQ4_XS",r"IQ4_NL",r"Q5_K",r"Q6_K",r"\bdev\b"],
 "engine/src/prefill/moe_fused_iq.cu":[r"T_IQ4_XS",r"T_IQ4_NL",r"T_Q5_K",r"T_Q6_K",r"native_w11_kernel",r"constexpr",r"down",r"gate",r"up\b",r"fallback",r"type == 23",r"type == 20",r"w11",r"switch"],
 "terminal/strata_control/inkling_fit.py":[r"resident_parallel",r"fp8_kv",r"def ",r"parallel"],
 "engine/src/qwen35/q36ref.cu":[r"ggml_type_name",r"gguf_type_name"],
 ".gitignore":[r"llama\.cpp",r"_tmp_audit"],
}
for f,pats in MARK.items():
    print("=== %s"%f)
    srcs={"ours":blob(OURS,f),"upstream":blob(UP,f),"candidate":blob(CAND,f)}
    for n in ("ours","upstream","candidate"):
        if srcs[n] is None: print("  %-9s ФАЙЛА НЕТ"%n); continue
    hdr="  %-9s"%"маркер"
    for p in pats: hdr+=" %14s"%p[:14]
    print(hdr)
    for n in ("ours","upstream","candidate"):
        t=srcs[n]
        if t is None: continue
        row="  %-9s"%n
        for p in pats: row+=" %14d"%len(re.findall(p,t))
        print(row)
    if all(srcs[n] is not None for n in ("upstream","candidate")):
        same = srcs["upstream"]==srcs["candidate"]
        print("  candidate == upstream по байтам: %s"%same)
