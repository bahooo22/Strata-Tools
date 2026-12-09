#!/bin/bash
# Инвентарь: какие bat реально ломаются из-за переводов только LF (те, где есть перенос строки
# кареткой ^ или блок if (...)), и что в harness не тронуто чужой работой. Правку не делает —
# только список и состояние git.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

python - <<'PY'
import pathlib, re
d = pathlib.Path(r"C:/Projects/Strata-3060Ti/harness/scripts")
risky, benign = [], []
for p in sorted(d.glob("*.bat")):
    raw = p.read_bytes()
    lone = raw.count(b"\n") - raw.count(b"\r\n")
    if not lone:
        continue
    txt = raw.decode("utf-8", "replace")
    cont = sum(1 for ln in txt.splitlines() if ln.rstrip().endswith("^"))
    blk = len(re.findall(r"^\s*if\b[^\n]*\)\s*$", txt, re.M)) + len(re.findall(r"\(\s*$", txt, re.M))
    (risky if (cont or blk) else benign).append((p.name, lone, cont, blk))
print("bat с LF и конструкциями, которые cmd рвёт:", len(risky))
for n, l, c, b in risky:
    print(f"   {n}: одиночных LF={l}, строк с ^={c}, открывающих блоков={b}")
print()
print("bat с LF, но без таких конструкций (cmd их переваривает):", len(benign))
for n, l, c, b in benign[:12]:
    print(f"   {n}: LF={l}")
print("   ...")
PY

echo
echo "===== git status harness (коротко) ====="
git -C "C:/Projects/Strata-3060Ti/harness" status --short | head -30
echo "--- всего позиций:"; git -C "C:/Projects/Strata-3060Ti/harness" status --short | wc -l
echo "--- tip:"; git -C "C:/Projects/Strata-3060Ti/harness" log -1 --format="%h %s"
