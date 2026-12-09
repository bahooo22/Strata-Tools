"""Носитель чисел для тела мержа: группирует git diff --cached --numstat по префиксам.

Печатает paths/+/− по каждой группе и сверяет сумму групп с общим итогом; расхождение = rc=1.
Вызов: python -X utf8 kit362_merge_numstat_2026-11-14.py [репа]
"""
import subprocess
import sys

REPO = sys.argv[1] if len(sys.argv) > 1 else r"C:\Projects\Strata-3060Ti\llama-kit"

GROUPS = [
    ("ggml-cuda", ("ggml/src/ggml-cuda/",)),
    ("ggml прочее", ("ggml/",)),
    ("src", ("src/",)),
    ("include", ("include/",)),
    ("common", ("common/",)),
    ("tools", ("tools/",)),
    ("tests", ("tests/",)),
    ("docs", ("docs/",)),
    ("examples", ("examples/",)),
    ("conversion", ("conversion/", "convert_")),
    ("scripts", ("scripts/",)),
    ("python-config", ("pyproject.toml", "ty.toml", "requirements")),
    ("ci- Packaging", (".github/", ".devops/", "CMakeLists.txt")),
    ("README", ("README.md",)),
]

raw = subprocess.run(["git", "-C", REPO, "diff", "--cached", "--numstat"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace")
if raw.returncode != 0:
    print(f"[NOT MEASURED] git numstat rc={raw.returncode}: {raw.stderr.strip()[:200]}")
    sys.exit(2)
rows = []
for line in raw.stdout.splitlines():
    parts = line.split("\t")
    if len(parts) != 3:
        continue
    add, dele, path = parts
    rows.append((0 if add == "-" else int(add), 0 if dele == "-" else int(dele), path))
print(f"вход: строк numstat={len(rows)}")
if not rows:
    print("[NOT MEASURED] numstat пуст - индекс не снят")
    sys.exit(2)

used, tot_a, tot_d = set(), 0, 0
bad = 0
for name, prefs in GROUPS:
    sel = [(i, a, d, p) for i, (a, d, p) in enumerate(rows)
           if p.startswith(prefs) and i not in used]
    for i, *_ in sel:
        used.add(i)
    a = sum(x[1] for x in sel)
    d = sum(x[2] for x in sel)
    tot_a += a
    tot_d += d
    print(f"{name:16} путей={len(sel):4} +{a:6} -{d:6}")

rest = [(a, d, p) for i, (a, d, p) in enumerate(rows) if i not in used]
ra, rd = sum(x[0] for x in rest), sum(x[1] for x in rest)
tot_a += ra
tot_d += rd
print(f"{'прочее':16} путей={len(rest):4} +{ra:6} -{rd:6}")
if rest:
    for a, d, p in rest:
        print(f"   - {p} +{a}/-{d}")

paths_total = len(rows)
print(f"итого по группам: +{tot_a} -{tot_d}; сверка с общим: путей={paths_total}")
raw_a = sum(r[0] for r in rows)
raw_d = sum(r[1] for r in rows)
if (tot_a, tot_d) != (raw_a, raw_d):
    print(f"[FAIL] суммы групп не сходятся: группы +{tot_a}/-{tot_d} против всех +{raw_a}/-{raw_d}")
    bad = 1
print("NUMSTAT OK" if not bad else "NUMSTAT MISMATCH")
sys.exit(1 if bad else 0)
