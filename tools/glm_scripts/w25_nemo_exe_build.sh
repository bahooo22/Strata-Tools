#!/usr/bin/env bash
# Конфигурация/сборка выделенного стенда strata-nemotron.exe в уже настроенном бинарном дереве.
# cl.exe без INCLUDE не видит стандартных заголовков, а vcvars64.bat из Git Bash вызывается битый
# (MSYS съедает кавычки) - поэтому окружение поднимается bat-обёрткой на диске, как в
# kit322_testgate_2026-11-11.sh:43-47.
#
# usage: w25_nemo_exe_build.sh <configure|build> [дополнительные флаги cmake --build]
set -u
MODE="${1:-configure}"
shift 1 2>/dev/null || true

BUILD='F:/tmp/build-w25'
SRC='C:/Projects/Strata-3060Ti/tmp/wt-w25-1225/engine'
LOGDIR='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-25_session/w25-g4'
VS='F:/Program Files/Microsoft Visual Studio/18/Professional'
VCVARS="$VS/VC/Auxiliary/Build/vcvars64.bat"
WRAP_WIN='C:\\Projects\\Strata-3060Ti\\tmp\\w25-nemo-vcvars-wrap.bat'
CMAKE='C:/Users/eXample/AppData/Local/Programs/Python/Python312/Scripts/cmake.exe'

mkdir -p "$LOGDIR" 'C:/Projects/Strata-3060Ti/tmp'
[ -f "$VCVARS" ] || { echo "ОТКАЗ: не найден $VCVARS"; exit 2; }
[ -f "$BUILD/CMakeCache.txt" ] || { echo "ОТКАЗ: нет кэша $BUILD"; exit 2; }

printf '@echo off\r\ncall "%s" >nul 2>&1\r\nset\r\n' "$(tr '/' '\\' <<< "$VCVARS")" > "$(cygpath -u "$WRAP_WIN")"
VCENV="$LOGDIR/nemo-vcvars-env.txt"
cmd //c "$WRAP_WIN" > "$VCENV" 2>&1
rc=$?
[ $rc -eq 0 ] || { echo "ОТКАЗ: vcvars64 rc=$rc"; exit 2; }
grep -q '^INCLUDE=' "$VCENV" || { echo "ОТКАЗ: vcvars64 не дал INCLUDE"; exit 2; }
for k in INCLUDE LIB LIBPATH; do
  v=$(grep -m1 "^$k=" "$VCENV" | cut -d= -f2-)
  [ -n "$v" ] || { echo "ОТКАЗ: vcvars64 не дал $k"; exit 2; }
  export "$k=$v"
done
export PATH="$(dirname "$CMAKE"):$(grep -m1 '^PATH=' "$VCENV" | cut -d= -f2-):$PATH"
export TMP='F:\tmp\nvcc-tmp' TEMP='F:\tmp\nvcc-tmp'
mkdir -p 'F:/tmp/nvcc-tmp'

case "$MODE" in
  configure)
    "$CMAKE" -S "$SRC" -B "$BUILD" > "$LOGDIR/nemo-configure.log" 2>&1
    rc=$?
    echo "RC_CONFIGURE=$rc"
    tail -6 "$LOGDIR/nemo-configure.log"
    grep -c "strata-nemotron" "$BUILD/build.ninja" 2>/dev/null | sed 's/^/NINJA_LINES_STRATA_NEMOTRON=/'
    ;;
  build)
    "$CMAKE" --build "$BUILD" --target strata-nemotron -j 3 "$@" > "$LOGDIR/nemo-build.log" 2>&1
    rc=$?
    echo "RC_BUILD=$rc"
    tail -12 "$LOGDIR/nemo-build.log"
    ls -la "$BUILD/strata-nemotron.exe" 2>/dev/null || echo "НЕТ АРТЕФАКТА strata-nemotron.exe"
    ;;
  *) echo "ОТКАЗ: режим $MODE (ждёт configure|build)"; exit 2 ;;
esac
