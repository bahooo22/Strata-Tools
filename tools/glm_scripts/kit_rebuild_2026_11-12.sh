#!/usr/bin/env bash
# Пересборка портативного комплекта после синка 12.11.
# Носитель Страты: engine-kit-kitall снесён 12.11 как dead, поэтому источник - engine (main),
# каталог сборки - engine/build-kit (тёплый, CMAKE_HOME_DIRECTORY=C:/.../engine, arch 86;89;120).
# llama: llama-kit (kit-all-sync) в build-kit-cold. Прогон покрывает ОБА движка, иначе меры
# уходят в *.partial.json и pack_kit не увидит доказательство Страты.
# Прежний gpu-infer-kit-2026-11-12.zip не затирается: новый -Version 2026-11-12b.
set -u
ROOT="C:/Projects/Strata-3060Ti"
SLOG="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session"
BUILD_LOG="$SLOG/build-kit-2026-11-12-rebuild.log"
PACK_LOG="$SLOG/pack-kit-2026-11-12-rebuild.log"

echo "== префлайт =="
for d in engine llama-kit llama-3cf; do
  echo "  $d: $(git -C "$ROOT/$d" rev-parse --short HEAD 2>&1)  [$(git -C "$ROOT/$d" rev-parse --abbrev-ref HEAD 2>&1)]"
done
for p in strata-q36.exe strata.exe llama-server.exe nvcc.exe cmake.exe; do
  n=$(tasklist //FI "IMAGENAME eq $p" 2>/dev/null | grep -c -F "$p"); rc=$?
  echo "  процесс $p: найдено $n (rc=$rc)"
done
df -B1 /c | tail -1 | awk '{printf "  C: свободно %.1f ГБ\n", $4/1e9}'   # /c, а не "C:": MSYS на литерал "C:" печатает пустую строку и мера молчала

echo ""
echo "== сборка (оба движка) =="
pwsh -NoProfile -File "$ROOT/harness/scripts/build_kit.ps1" \
  -Engines "strata,llama" \
  -Arch "86;89;120" \
  -GgmlDir "$ROOT/llama-3cf" \
  -StrataSrc "$ROOT/engine" \
  -StrataBuildDir "$ROOT/engine/build-kit" \
  -LlamaSrc "$ROOT/llama-kit" \
  -LlamaBuildDir "$ROOT/llama-kit/build-kit-cold" \
  > "$BUILD_LOG" 2>&1
rc_build=$?
echo "build rc=$rc_build  лог: $BUILD_LOG"
tail -n 25 "$BUILD_LOG"
[ "$rc_build" -ne 0 ] && { echo "СБОРКА УПАЛА - упаковка не запускается"; exit "$rc_build"; }

echo ""
echo "== упаковка =="
pwsh -NoProfile -File "$ROOT/harness/scripts/pack_kit.ps1" -Version "2026-11-12b" \
  > "$PACK_LOG" 2>&1
rc_pack=$?
echo "pack rc=$rc_pack  лог: $PACK_LOG"
tail -n 20 "$PACK_LOG"
exit "$rc_pack"
