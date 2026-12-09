#!/bin/bash
# A/B по кодировке и окончаниям bat СПОСОБОМ ОЧЕРЕДИ (#267): печатает, раскрываются ли
# %PY%/%GATE% и появляется ли мусор из rem-строк. Серверы не поднимаются: в копиях исполняемая
# часть заменена печатью переменных.
set -u
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session"
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
OUT="$G/bat-encoding-ab.txt"
mkdir -p E:/tmp/bat-ab2
{
  echo "== активная кодовая страница =="
  cmd //c "chcp"
  powershell -NoProfile -Command "\$OutputEncoding.WebName; (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Nls\CodePage').OemCP"
  echo "== сборка вариантов из настоящего bat =="
  "$PY" -X utf8 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/mk_bat_variants_2026_11_08.py"
  echo "== прогон вариантов вызовом, как в очереди =="
  for v in v-utf8-lf v-utf8-crlf v-cp866-lf v-cp866-crlf v-ascii-crlf v-empty-crlf; do
    win="E:\\tmp\\bat-ab2\\$v.bat"
    log="E:/tmp/bat-ab2/$v.out"
    MAXT=256 TAG=stock-gpu-256 cmd //c "$win" > "$log" 2>&1
    rc=$?
    noise=$(grep -c -E "is not recognized|cannot find" "$log")
    vars=$(grep -o -E "VARS PY=\[[^]]*\] SP=\[[^]]*\] GATE=\[[^]]*\]" "$log" | head -1)
    echo "--- $v rc=$rc мусорных_строк=$noise"
    echo "    $vars"
    sed -n '1,4p' "$log" | sed 's/^/    | /'
  done
  echo "== вердикт =="
  "$PY" -X utf8 - <<'PYCHECK'
import pathlib, re
names = ["v-utf8-lf", "v-utf8-crlf", "v-cp866-lf", "v-cp866-crlf", "v-ascii-crlf", "v-empty-crlf"]
rows = []
for n in names:
    t = pathlib.Path(rf"E:\tmp\bat-ab2\{n}.out").read_text(encoding="utf-8", errors="replace")
    noise = len(re.findall(r"is not recognized|cannot find", t))
    m = re.search(r"VARS PY=\[([^\]]*)\] SP=\[([^\]]*)\] GATE=\[([^\]]*)\]", t)
    py, sp, gate = (m.groups() if m else ("", "", ""))
    rows.append((n, noise, bool(py), bool(sp), bool(gate)))
print("%-16s %6s %5s %5s %5s" % ("вариант", "мусор", "PY", "SP", "GATE"))
for n, noise, p, s, g in rows:
    print("%-16s %6d %5s %5s %5s" % (n, noise, "да" if p else "НЕТ", "да" if s else "НЕТ", "да" if g else "НЕТ"))
ctrl = [r for r in rows if r[0] == "v-empty-crlf"][0]
good = [r for r in rows if r[0] != "v-empty-crlf" and r[1] == 0 and r[2] and r[3] and r[4]]
print()
print("контроль (пустые set) раскрыл переменные? %s -> %s" % (
    "НЕТ, как и надо" if not (ctrl[2] or ctrl[3] or ctrl[4]) else "ДА, мера слепая",
    "мера работает" if not (ctrl[2] or ctrl[3] or ctrl[4]) else "мере нельзя верить"))
print("чистых вариантов: %d/%d -> %s" % (len(good), len(rows) - 1,
      ", ".join(r[0] for r in good) if good else "ни одного: live-сбой воспроизводится во всех"))
PYCHECK
} > "$OUT" 2>&1
echo "written: $OUT"
cat "$OUT"
