# -*- coding: utf-8 -*-
"""Полные (без усечения) строки по пяти conflict-точкам + канонические диффы upstream->candidate."""
import subprocess, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
WT=r"C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd"
OURS="5cf895ea93090869262658fada95486d72ddad2f"; UP="f73230dbdb1834a02c9aca7eb00b7eb1f5c150a0"
CAND="50c04c432124ea3428b06091e64307b03c031eae"
def g(a):
    return subprocess.run(["git","-c","core.autocrlf=false","-c","core.fsmonitor=false"]+a,cwd=WT,capture_output=True)
def win(ref,path,a,b):
    r=g(["show","%s:%s"%(ref,path)])
    if r.returncode: print("   %s | файла нет"%ref[:11]); return
    L=r.stdout.decode("utf-8","replace").splitlines()
    for i in range(a-1,min(b,len(L))): print("   %s %5d | %s"%(ref[:11],i+1,L[i]))
def diff(a,b,path):
    r=g(["diff","--no-color","-U3",a,b,"--",path])
    print(r.stdout.decode("utf-8","replace"))
print("=== i8_expert.cuh 57..70 в трёх рефах ===")
for ref in (OURS,UP,CAND): win(ref,"engine/src/kernels/cuda/i8_expert.cuh",57,70); print()
print("=== diff upstream -> candidate: i8_expert.cuh ===")
diff(UP,CAND,"engine/src/kernels/cuda/i8_expert.cuh")
print("=== i8_expert.cuh: ветки Q4_OPT (все #ifdef/#else/#endif строки) в candidate ===")
r=g(["show","%s:engine/src/kernels/cuda/i8_expert.cuh"%CAND])
for i,l in enumerate(r.stdout.decode("utf-8","replace").splitlines(),1):
    if "STRATA_Q4_OPT" in l or l.strip().startswith(("#ifdef","#else","#endif","#if ")): print("   %5d | %s"%(i,l[:200]))
