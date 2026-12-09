"""Добавить --load-mode none во все llama-профили (pinned), где есть -fa on."""
import pathlib
import sys

root = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti\harness\scripts")
changed = 0
for p in sorted(root.glob("run_llama_*.bat")):
    t = p.read_text(encoding="utf-8", errors="replace")
    if "-fa on" not in t or "--load-mode" in t:
        continue
    lines = t.splitlines()
    for i, ln in enumerate(lines):
        if "-fa on" in ln:
            lines[i] = ln.replace("-fa on", "-fa on --load-mode none", 1)
            break
    p.write_text("\n".join(lines) + ("\n" if t.endswith("\n") else ""), encoding="utf-8", newline="")
    changed += 1
    print("updated", p.name)
print("total", changed)
