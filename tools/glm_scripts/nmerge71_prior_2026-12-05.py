# -*- coding: utf-8 -*-
"""Якоря предыдущего принятого плана (UPSTREAM-4560D0379) против current candidate."""
import subprocess, sys, json
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
WT=r"C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd"
OURS="5cf895ea93090869262658fada95486d72ddad2f"; CAND="50c04c432124ea3428b06091e64307b03c031eae"
def g(a): return subprocess.run(["git","-c","core.autocrlf=false","-c","core.fsmonitor=false","-C",WT]+a,capture_output=True)
plan=json.loads(g(["show","%s:docs/workflow/tasks/UPSTREAM-4560D0379/merge-plan.json"%OURS]).stdout.decode("utf-8"))
print("предыдущий план: строк матрицы %d | решения: %s"%(len(plan["matrix"]),
      json.dumps({d:sum(1 for x in plan["matrix"] if x["decision"]==d) for d in set(x["decision"] for x in plan["matrix"])})))
def anchor_exists(ref, a):
    r=g(["grep","-I","-F","-q","-e",a,ref,"--"])
    return {0:True,1:False}.get(r.returncode, None)
kept=[]; lost=[]; na=[]
for it in plan["matrix"]:
    if it["decision"] not in ("ours","delta","hybrid"): continue
    a=it.get("oursAnchor","")
    o=anchor_exists(OURS,a); c=anchor_exists(CAND,a)
    ca=it.get("candidateAnchor"); alt=anchor_exists(CAND,ca) if ca else None
    rec=(it["id"],it["decision"],a[:60],o,c,alt)
    (kept if c else (na if o is None else lost)).append(rec)
print("\n строк с решением ours/delta/hybrid: %d | якорь есть в candidate: %d | нет: %d | якорь не нашёлся даже в ours: %d"%(
    len(kept)+len(lost)+len(na),len(kept),len(lost),len(na)))
print("\n== НЕ НАЙДЕНЫ в кандидате (возможная потеря прошлых fork-решений) ==")
for i,d,a,o,c,alt in lost: print("  %-26s ours=%s cand=%s adapted=%s | %s"%(i,o,c,alt,a))
print("\n== найдены, справочно (первые 12) ==")
for i,d,a,o,c,alt in kept[:12]: print("  %-26s | %s"%(i,a))
print("\n== якоря, которых нет уже и в ours (ушли до этого мержа) ==")
for i,d,a,o,c,alt in na: print("  %-26s ours=%s | %s"%(i,o,a))
