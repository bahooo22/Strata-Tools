#!/usr/bin/env bash
# Живость сборок меряем процессами компилятора, а не mtime логов: буферизация PowerShell
# обновляет файл пакетами, и «лог молчит 3 минуты» не означает, что прогон умер.
# Дополнительно: что реально лежит в носителях мер (холодная Страта, llama-комплект), чтобы
# понять, какой шаг цепочки уже можно запускать.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

R='C:/Projects/Strata-3060Ti'

echo "=== процессы компилятора ==="
tasklist //FI "IMAGENAME eq nvcc.exe" 2>/dev/null | grep -c nvcc.exe
tasklist //FI "IMAGENAME eq ccache.exe" 2>/dev/null | grep -c ccache.exe
powershell -NoProfile -Command "Get-Process -Name nvcc,c1,cxx,link,cl,cmake,ninja,strata-q36,llama-server -ErrorAction SilentlyContinue | Group-Object ProcessName | ForEach-Object { '{0}={1}' -f $_.Name, $_.Count }" 2>/dev/null
echo "(пусто выше = ни одного живого процесса сборки)"

echo
echo "=== носители мер ==="
for d in "$R/engine-kit-kitall/build-kit-cold2" "$R/llama-kit/build-kit" "$R/dist/gpu-infer-kit-measures" "$R/dist/gpu-infer-kit-strata-cold"; do
  echo "--- $d"
  ls -l --time-style=+%H:%M:%S "$d" 2>/dev/null | head -20
done

echo
echo "=== бинарники ==="
python -X utf8 - "$R" <<'PY'
import pathlib, sys, time
r = pathlib.Path(sys.argv[1])
specs = [
    ("strata cold", r / "engine-kit-kitall/build-kit-cold2"),
    ("strata kit", r / "engine-kit-kitall/build-kit"),
    ("llama kit", r / "llama-kit/build-kit/bin"),
]
for label, d in specs:
    print(f"--- {label}: {d}")
    if not d.is_dir():
        print("   каталога нет")
        continue
    for p in sorted(d.iterdir()):
        if p.is_file() and p.suffix in (".exe", ".dll"):
            print("   %-28s %12d  %s" % (p.name, p.stat().st_size,
                  time.strftime("%m-%d %H:%M:%S", time.localtime(p.stat().st_mtime))))
PY

echo
echo "=== хвосты логов сборок ==="
for f in "$R/dist/gpu-infer-kit-measures/build-strata-cold.log" "$R/dist/gpu-infer-kit-measures/pack.log"; do
  echo "--- $f"
  [ -f "$f" ] && tail -6 "$f" || echo "   лога нет"
done
