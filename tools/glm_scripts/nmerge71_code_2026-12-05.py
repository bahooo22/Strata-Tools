# -*- coding: utf-8 -*-
"""Кодовый слой ревью: что реально стоит в трёх рефах по пяти конфликтным файлам."""
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

WT = r"C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd"
OURS = "5cf895ea93090869262658fada95486d72ddad2f"
UP = "f73230dbdb1834a02c9aca7eb00b7eb1f5c150a0"
CAND = "50c04c432124ea3428b06091e64307b03c031eae"
BASE = "4560d03793482ef367294cfbd86a4df8d5679e72"


def g(args):
    return subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.fsmonitor=false"] + args,
                          cwd=WT, capture_output=True)


def blob(ref, path):
    r = g(["show", "%s:%s" % (ref, path)])
    return r.stdout.decode("utf-8", "replace").splitlines() if r.returncode == 0 else None


def show(ref, path, needle, before=3, after=6, limit=4):
    lines = blob(ref, path)
    if lines is None:
        print("      %s: файла нет" % ref[:11])
        return
    hits = [i for i, ln in enumerate(lines, 1) if needle in ln]
    print("      %-11s | %-46s | хитов %d %s" % (ref[:11], path, len(hits), hits[:8]))
    for h in hits[:limit]:
        for k in range(max(0, h - 1 - before), min(len(lines), h + after)):
            mark = "->" if k + 1 == h else "  "
            print("         %s %5d | %s" % (mark, k + 1, lines[k][:168]))
        print("         ....")


def stat(a, b, paths):
    r = g(["diff", "--numstat", a, b, "--"] + paths)
    return r.stdout.decode("utf-8", "replace").strip()


FILES = ["engine/src/kernels/cuda/i8_expert.cuh", "engine/src/kernels/cuda/iq_kernels.cu",
         "engine/src/prefill/moe_fused_iq.cu", "terminal/strata_control/inkling_fit.py",
         "engine/src/qwen35/q36ref.cu", ".gitignore", "docs/SETTINGS.md",
         "terminal/data/settings-register.json", "tools/settings_register.py"]
print("=== numstat: ours->candidate и upstream->candidate (по conflict-файлам) ===")
print("ours -> candidate:"); print(stat(OURS, CAND, FILES) or "(пусто)")
print("upstream -> candidate:"); print(stat(UP, CAND, FILES) or "(пусто)")
print("base -> candidate (всего файлов): %s" % len((g(["diff", "--name-only", BASE, CAND]).stdout.decode('utf-8', 'replace').splitlines())))
print("ours -> candidate (всего файлов): %d | upstream -> candidate: %d"
      % (len(g(["diff", "--name-only", OURS, CAND]).stdout.decode("utf-8", "replace").splitlines()),
         len(g(["diff", "--name-only", UP, CAND]).stdout.decode("utf-8", "replace").splitlines())))

print("\n=== i8_expert.cuh: STRATA_Q4_OPT и наши типы 20 / 23 ===")
for needle in ("STRATA_Q4_OPT", "#ifdef", "#else", "#endif"):
    pass
for ref in (OURS, UP, CAND):
    lines = blob(ref, "engine/src/kernels/cuda/i8_expert.cuh")
    print("   %-11s | строк %d |ifdef %d | else %d | endif %d | Q4_OPT %d"
          % (ref[:11], len(lines), sum(1 for l in lines if l.strip().startswith("#ifdef")),
             sum(1 for l in lines if l.strip().startswith("#else")),
             sum(1 for l in lines if l.strip().startswith("#endif")),
             sum(1 for l in lines if "STRATA_Q4_OPT" in l)))
for needle in ("t == 23", "t == 20", "== 23", "== 20", "IQ4_XS", "IQ4_NL", "STRATA_Q4_OPT", "type 12"):
    print("\n   --- якорь %r ---" % needle)
    for ref in (OURS, UP, CAND):
        show(ref, "engine/src/kernels/cuda/i8_expert.cuh", needle, before=2, after=4, limit=2)

print("\n=== iq_kernels.cu: per[dev] и volta/pascal ===")
for needle in ("per[dev] = {", "volta", "pascal", "cc_major_of", "cc_of("):
    print("\n   --- якорь %r ---" % needle)
    for ref in (OURS, UP, CAND):
        show(ref, "engine/src/kernels/cuda/iq_kernels.cu", needle, before=4, after=5, limit=2)

print("\n=== moe_fused_iq.cu: порядок ветвей w11 ===")
for needle in ("native_w11_kernel<", "T_IQ4_XS>", "T_Q5_K>", "T_Q6_K>", "T_IQ4_NL>", "constexpr"):
    print("\n   --- якорь %r ---" % needle)
    for ref in (OURS, UP, CAND):
        show(ref, "engine/src/prefill/moe_fused_iq.cu", needle, before=2, after=3, limit=3)

print("\n=== inkling_fit.py: resident_parallel ===")
for needle in ("resident_parallel", "fp8_kv=fp8_kv"):
    print("\n   --- якорь %r ---" % needle)
    for ref in (OURS, UP, CAND):
        show(ref, "terminal/strata_control/inkling_fit.py", needle, before=2, after=2, limit=3)

print("\n=== q36ref.cu: ggml_type_name / gguf_type_name ===")
for needle in ("ggml_type_name", "gguf_type_name"):
    print("\n   --- якорь %r ---" % needle)
    for ref in (OURS, UP, CAND):
        show(ref, "engine/src/qwen35/q36ref.cu", needle, before=3, after=3, limit=3)
print("   diff qwen35 upstream->candidate: %r" % stat(UP, CAND, ["engine/src/qwen35", "engine/include/strata/qwen35"]))
print("   diff qwen35 ours->candidate: %r" % stat(OURS, CAND, ["engine/src/qwen35", "engine/include/strata/qwen35"]))

print("\n=== settings_register.py: как считается 1805 и есть ли ручные хвосты ===")
lines = blob(CAND, "tools/settings_register.py")
print("   строк %d | COUNT/limit %s" % (len(lines), [i for i, l in enumerate(lines, 1) if "1805" in l or "MANUAL" in l.upper()][:10]))
print("   diff tools/settings_register.py ours->candidate: %r" % stat(OURS, CAND, ["tools/settings_register.py"]))
print("   diff tools/settings_register.py upstream->candidate: %r" % stat(UP, CAND, ["tools/settings_register.py"]))
print("   diff .gitignore upstream->candidate:\n%s" % stat(UP, CAND, [".gitignore"]))
