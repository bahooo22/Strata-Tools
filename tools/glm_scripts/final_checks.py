import hashlib
import pathlib
import re
import subprocess
import sys

TARGETS = {
    "plan": r"C:\Users\eXample\.qoder\plans\steady-river-mink.md",
    "index": r"C:\Users\eXample\.qoder\projects\E--eXample-Documents-Source-Github-Strata-3060Ti\memory\MEMORY.md",
    "note-A-reg": r"C:\Projects\Strata-3060Ti\tmp\plan94-n\note-A-94-basis-provenance-registration.md",
    "note-owner": r"C:\Projects\Strata-3060Ti\tmp\plan94-n\note-to-owner-94-basis-provenance.md",
}
LEAK = r"E:\eXample\Documents\Source\Github\leakcheck\leakcheck.py"
MIXED = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\mixed_script_scan.py"
NEEDLES = ["побайтовом", "116/71/1", "116 / 71 / 1", "116 / 71 / 16", "116/71/16"]

for label, raw in TARGETS.items():
    p = pathlib.Path(raw)
    b = p.read_bytes()
    sha = hashlib.sha256(b).hexdigest()[:12]
    cr = b.count(b"\r")
    lf = b.count(b"\n")
    hits = ", ".join(f"{n}={b.decode('utf-8').count(n)}" for n in NEEDLES)
    print(f"{label:11s} | {len(b)} Б | CR {cr} | LF {lf} | sha {sha} | {hits}")

print("--- меры ---")
env_ok = True
for label, raw in TARGETS.items():
    for tool, name in ((LEAK, "leakcheck"), (MIXED, "mixed")):
        args = [sys.executable, "-X", "utf8", tool, "--prose", raw] if name == "leakcheck" else [sys.executable, "-X", "utf8", tool, raw]
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
        first = (r.stdout or "").strip().splitlines()
        tail = (first[-1] if first else "")[:110]
        print(f"{label:11s} | {name:9s} | rc={r.returncode} | {tail}")
        if name == "leakcheck" and r.returncode != 0:
            env_ok = False
print("ИТОГ leakcheck:", "ЧИСТО" if env_ok else "ЕСТЬ НАХОДКИ")
