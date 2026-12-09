#!/usr/bin/env bash
# Живость холодной llama-сборки. Меряется процессами тулчейна через tasklist, а не PowerShell:
# bash подставляет `$_` в inline-вызове, и правка тела команды превращает мерку в_parser error_.
# mtime логов не ориентир - PowerShell пишет пакетами.
# Дополнительно: сколько единиц уже скомпилировано в build-kit-cold и есть ли меры на носителе.
# Коды: 0 - прогон жив, 1 - ни одного процесса компилятора, 2 - нет ни лога, ни дерева сборки.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

R='C:/Projects/Strata-3060Ti'
BUILD="$R/llama-kit/build-kit-cold"
CAR="$R/dist/gpu-infer-kit-llama-cold"

have=0
[ -d "$BUILD" ] && have=1
[ -f "$CAR/build-llama.log" ] && have=1
if [ "$have" = 0 ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет ни $BUILD, ни лога $CAR"
  exit 2
fi

echo "=== процессы тулчейна (tasklist) ==="
alive=0
for exe in nvcc.exe c1xx.exe cl.exe link.exe cmake.exe ninja.exe msbuild.exe ccache.exe; do
  n=$(tasklist //FI "IMAGENAME eq $exe" 2>/dev/null | grep -c -i "^$exe" || true)
  printf '  %-12s %s\n' "$exe" "$n"
  [ "${n:-0}" -gt 0 ] && alive=1
done
echo "живых процессов компилятора: $([ "$alive" = 1 ] && echo да || echo нет)"

echo
echo "=== ход сборки: $BUILD ==="
python -X utf8 - "$BUILD" "$CAR" <<'PY'
import pathlib, sys, time
build, car = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
if build.is_dir():
    objs = list(build.rglob('*.obj'))
    print('   .obj файлов: %d' % len(objs))
    fresh = sorted(objs, key=lambda p: p.stat().st_mtime)[-3:]
    now = time.time()
    for p in fresh:
        print('   %-58s %4d с назад' % (p.name, now - p.stat().st_mtime))
    for name in ('bin/ggml-cuda.dll', 'bin/llama-server.exe', 'bin/llama.dll'):
        q = build / name
        print('   %-24s %s' % (name, '%d Б' % q.stat().st_size if q.is_file() else 'нет'))
else:
    print('   каталога сборки нет')
print('--- носитель мер %s' % car)
if car.is_dir():
    for p in sorted(car.iterdir()):
        print('   %-34s %10d Б' % (p.name, p.stat().st_size))
PY

echo
echo "=== хвост build-llama.log ==="
tail -8 "$CAR/build-llama.log" 2>/dev/null || echo "   лога нет"

[ "$alive" = 1 ] && exit 0
exit 1
