# -*- coding: utf-8 -*-
"""Сколько ours-строк реально исчезло в candidate и остались ли они где-нибудь в дереве."""
import subprocess, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
WT=r"C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd"
OURS="5cf895ea93090869262658fada95486d72ddad2f"; UP="f73230dbdb1834a02c9aca7eb00b7eb1f5c150a0"
CAND="50c04c432124ea3428b06091e64307b03c031eae"
def g(a): return subprocess.run(["git","-c","core.autocrlf=false","-c","core.fsmonitor=false"]+a,cwd=WT,capture_output=True)
def blob(ref,path):
    r=g(["show","%s:%s"%(ref,path)])
    return r.stdout.decode("utf-8","replace") if r.returncode==0 else None
FILES=["engine/src/kernels/cuda/i8_expert.cuh","engine/src/kernels/cuda/iq_kernels.cu",
       "engine/src/prefill/moe_fused_iq.cu","terminal/strata_control/inkling_fit.py",
       "engine/src/qwen35/q36ref.cu",".gitignore","engine/CMakeLists.txt",
       "engine/cmake/backends/cuda.cmake","engine/cmake/strata_gpu_engine.cmake",
       "engine/src/core/verify.cpp","engine/tests/core/model_family_test.cpp",
       "terminal/setup.py","terminal/tools/strata_mcp.py","terminal/tools/test_setup_model_pins.py",
       "terminal/tools/test_strata_mcp.py","tools/settings_register.py","AGENTS.md","README.md"]
# индекс всех строк candidate по всему дереву (для вопроса «остались ли где-то»)
allf=g(["ls-tree","-r","--name-only",CAND]).stdout.decode("utf-8","replace").splitlines()
cand_lines=collections.Counter()
code=[f for f in allf if f.endswith((".cuh",".cu",".cpp",".h",".hpp",".py",".cmake",".txt",".md",".json",".yml"))]
print("кандидат: файлов %d | анализирую текстовых %d"%(len(allf),len(code)))
for f in code:
    t=blob(CAND,f)
    if t is None: continue
    for ln in t.splitlines():
        s=ln.strip()
        if len(s)>12: cand_lines[s]+=1
print("уникальных непустых строк (длина>12) в дереве кандидата: %d\n"%len(cand_lines))
print("%-46s | строк ours | снято в ours->up | из них нет в candidate | нет в upstream-файле"%"файл")
tot_lost=0
report={}
for f in FILES:
    o=blob(OURS,f); u=blob(UP,f)
    if o is None:
        print("%-46s | файла нет в ours"%f); continue
    ol=[l.strip() for l in o.splitlines()]
    d=g(["diff","--no-color","-U0",OURS,UP,"--",f]).stdout.decode("utf-8","replace").splitlines()
    removed=[l[1:].strip() for l in d if l.startswith("-") and not l.startswith("---")]
    ul=[l.strip() for l in (u.splitlines() if u else [])]
    in_up=sum(1 for l in removed if l in set(ul))
    gone=[l for l in removed if l not in cand_lines]
    tot_lost+=len(gone)
    report[f]=gone
    print("%-46s | %6d | %6d | %4d | %4d"%(f,len(ol),len(removed),len(removed)-in_up,len(gone)))
print("\nВСЕГО ours-строк, которых нет ни в одной текстовой файле кандидата: %d"%tot_lost)
for f,gone in report.items():
    if gone:
        print("\n--- %s (%d) ---"%(f,len(gone)))
        for l in gone[:14]: print("   . %s"%l[:190])
