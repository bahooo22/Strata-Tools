#!/bin/bash
# Аудит двух сбойных прогонов очереди:
#  1) окончания строк во всех bat harness/scripts: cmd.exe читает батник с переводами только LF
#     с обрывками команд — именно это дало «'ся' is not recognized» в queue-stock-gpu-256.log;
#  2) журнал движка heretic-q4km-96k: чем закончилась загрузка в сборке engine-q4kd и сколько
#     на это отпущено таймаута в needle_run.py.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
H="C:/Projects/Strata-3060Ti/harness"

echo "===== bat с LF-окончаниями (без CRLF) ====="
python - <<'PY'
import pathlib
d = pathlib.Path(r"C:/Projects/Strata-3060Ti/harness/scripts")
bad, ok = [], []
for p in sorted(d.glob("*.bat")):
    raw = p.read_bytes()
    crlf, lf = raw.count(b"\r\n"), raw.count(b"\n")
    lone = lf - crlf
    (bad if lone else ok).append((p.name, crlf, lone))
print("bat всего:", len(bad) + len(ok), "| с одиночными LF:", len(bad), "| чистых CRLF:", len(ok))
for n, c, l in bad:
    print(f"   ПЛОХО {n}: CRLF={c} одиночных LF={l}")
PY

echo
echo "===== есть ли такие же дефекты в glm-скриптах (не bat, справочно) ====="
python - <<'PY'
import pathlib
d = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")
n = sum(1 for p in d.glob("*.bat") if p.read_bytes().count(b"\n") - p.read_bytes().count(b"\r\n"))
print("bat в glm/scripts с одиночными LF:", n)
PY

echo
echo "===== сборка engine-q4kd ====="
ls -l --time-style=+%m-%d_%H:%M "C:/Projects/Strata-3060Ti/engine-q4kd/build/strata-q36.exe" 2>&1

echo
echo "===== журнал движка heretic-q4km-96k: последние 30 строк ====="
python - <<'PY'
import pathlib
p = pathlib.Path(r"C:/Projects/Strata-3060Ti/harness/logs/heretic-q4km-96k.log")
if not p.exists():
    print("НЕТ ФАЙЛА"); raise SystemExit
ls = p.read_bytes().decode("utf-8", "replace").splitlines()
print("строк всего:", len(ls))
for ln in ls[-30:]:
    print("  ", ln)
PY

echo
echo "===== таймауты старта в needle_run.py ====="
grep -nE "timeout|wait|budget|503|health|start" "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/needle_run.py" | head -30

echo
echo "===== GPU сейчас ====="
nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader 2>&1
