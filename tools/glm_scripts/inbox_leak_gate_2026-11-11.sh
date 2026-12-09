#!/bin/bash
# Гейт §2.5 «CJK-утечки» по области автоматики.
# Скоуп гейта — то, что автоматика пишет сама: сайдеккар, записанные по реестру документы,
# нарезки прежнего прогона и её собственный код. Сырой экспорт в inbox — данные, а не моя проза:
# по нему снимается отдельной строкой, сколько находок в исходнике, и доказывается, что
# в записанные документы они не попали (иначе «чисто» было бы пустой меркой).
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
ROOT=/c/Projects/Strata-3060Ti
DOCS=$ROOT/docs
SESS='/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
LEAK='/e/eXample/Documents/Source/Github/leakcheck/leakcheck.py'
LIST="$SESS/leak-scope-gate.txt"
RAWW="$SESS/leak-scope-raw.txt"

python - "$DOCS" "$LIST" "$RAWW" <<'PY'
import json, sys
from pathlib import Path
docs = Path(sys.argv[1]); gate_p = Path(sys.argv[2]); raw_p = Path(sys.argv[3])
def rel(p):
    return str(p).replace("\\", "/")
gate = ["docs/inbox-index.js", "docs/inbox_autopilot.py", "docs/app.js", "docs/style.css"]
for f in sorted((docs / "inbox").glob("*")):
    if f.is_file() and f.suffix == ".md" and f.stat().st_size < 1_000_000:
        gate.append(rel(f.relative_to(docs.parent)))
reg = docs / "inbox" / "adopted.json"
n_rec = n_file = n_miss = 0
if reg.is_file():
    for rec in json.loads(reg.read_text(encoding="utf-8")).values():
        n_rec += 1
        for path in rec.get("files", {}):
            p = Path(path)
            if p.is_file():
                gate.append(rel(p.relative_to(docs.parent)))
                n_file += 1
            else:
                n_miss += 1
                print("!нет на диске:", path)
for f in sorted(docs.rglob("*13-23md-*.md")):
    if f.is_file():
        gate.append(rel(f.relative_to(docs.parent)))
gate = sorted(set(gate))
with gate_p.open("w", encoding="utf-8", newline="\n") as fh:
    fh.write("\n".join(gate) + "\n")
raw = sorted(rel(f.relative_to(docs.parent)) for f in (docs / "inbox").glob("*.md")
             if f.stat().st_size > 1_000_000)
with raw_p.open("w", encoding="utf-8", newline="\n") as fh:
    fh.write("\n".join(raw) + "\n" if raw else "")
print("записей в adopted.json %d, файлов по реестру %d, отсутствует %d" % (n_rec, n_file, n_miss))
print("целей гейта: %d" % len(gate))
for g in gate:
    print("   ", g)
print("сырых первичников (>1 МиБ): %d" % len(raw))
for r in raw:
    print("   ", r)
PY
rc_scope=$?
echo "rc(scope)=$rc_scope"

echo
echo '=== 1. гейт: сайдеккар + записанные документы + код автоматики ==='
cd "$ROOT" || exit 9
xargs -d "\n" -a "$LIST" python -X utf8 "$LEAK" --prose
rc_gate=$?
echo "rc(gate)=$rc_gate"

echo
echo '=== 2. инвентарь: что в сыром первичнике (данные, не моя проза) ==='
if [ -s "$RAWW" ]; then
  xargs -d "\n" -a "$RAWW" python -X utf8 "$LEAK" --prose 2>&1 | tail -n 6
  echo "rc(raw)=${PIPESTATUS[0]}"
else
  echo "сырых первичников нет — пропуск"
  rc_raw=0
fi

echo
echo "ИТОГ: scope=$rc_scope gate=$rc_gate"
