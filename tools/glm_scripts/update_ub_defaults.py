"""Перевод llama-профилей на -ub 2048 по итогам замеров 03.11.2026."""
import json
import pathlib
import re

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
scripts = sorted((ROOT / "harness" / "scripts").glob("run_llama_*.bat"))
for p in scripts:
    text = p.read_text(encoding="utf-8")
    new = text.replace("-ub 512 -b 2048", "-ub 2048 -b 2048")
    if new != text:
        p.write_text(new, encoding="utf-8")
        print(f"bat: {p.name}")

cfg = ROOT / "harness" / "gateway" / "config.json"
text = cfg.read_text(encoding="utf-8")
new, n = re.subn(r'("-ub",\s*\n\s*)"512"', r'\1"2048"', text)
if n:
    cfg.write_text(new, encoding="utf-8")
print(f"gateway -ub replacements: {n}")
