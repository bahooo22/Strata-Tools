# -*- coding: utf-8 -*-
import subprocess, sys, re, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
WT=r"C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd"
OURS="5cf895ea93090869262658fada95486d72ddad2f"; UP="f73230dbdb1834a02c9aca7eb00b7eb1f5c150a0"; CAND="50c04c432124ea3428b06091e64307b03c031eae"
def g(a): return subprocess.run(["git","-c","core.autocrlf=false","-c","core.fsmonitor=false","-C",WT]+a,capture_output=True)
def blob(ref,path):
    r=g(["show","%s:%s"%(ref,path)])
    return r.stdout.decode("utf-8","replace") if r.returncode==0 else None
def count(ref,path,pat):
    t=blob(ref,path); return 0 if t is None else len(re.findall(pat,t))
print("### A. Судьба fork-хелперов iq_kernels.cu (паттерн -> ours/upstream/candidate по ВСЕМУ дереву)")
F="engine/src/kernels/cuda/iq_kernels.cu"
def tree_count(ref,pat):
    r=g(["grep","-I","-c","-E",pat,ref,"--"])
    if r.returncode not in (0,1): return -1
    tot=0
    for line in r.stdout.decode("utf-8","replace").splitlines():
        try: tot+=int(line.rsplit(":",1)[1])
        except Exception: pass
    return tot
for pat in [r"vec_dot_q2_K_q8_1_impl_mmvq", r"VDR_Q2_K", r"vec_dot_q2_K", r"\bQ2_K\b", r"kvalues_fp4", r"get_int_from_table_16", r"cc_major_of", r"\bvolta\b", r"\bpascal\b", r"cc_of\("]:
    print("  %-34s файл: %2d/%2d/%2d | дерево: %3d/%3d/%3d"%(pat,
        count(OURS,F,pat),count(UP,F,pat),count(CAND,F,pat),
        tree_count(OURS,pat),tree_count(UP,pat),tree_count(CAND,pat)))
print("\n### B. Потерянные ours-строки iq_kernels.cu (уникальные, длина>=16, не в дереве кандидата)")
def lost_lines(path, minlen=16, limit=28):
    d=g(["diff","--no-color","-U0",OURS,UP,"--",path]).stdout.decode("utf-8","replace").splitlines()
    cand_tree=set()
    allf=g(["ls-tree","-r","--name-only",CAND]).stdout.decode("utf-8","replace").splitlines()
    for f in [x for x in allf if x.endswith((".cuh",".cu",".cpp",".h",".hpp",".py"))][:4000]:
        t=blob(CAND,f)
        if t: cand_tree.update(l.strip() for l in t.splitlines() if len(l.strip())>=minlen)
    seen=[]
    for l in d:
        if l.startswith("-") and not l.startswith("---"):
            s=l[1:].strip()
            if len(s)>=minlen and s not in cand_tree and s not in seen: seen.append(s)
    return seen
for f in ["engine/src/kernels/cuda/iq_kernels.cu","engine/src/prefill/moe_fused_iq.cu","terminal/strata_control/inkling_fit.py"]:
    ls=lost_lines(f)
    print("--- %s: %d уникальных потерь"%(f,len(ls)))
    for s in ls[:limit]: print("   . %s"%s[:170])
