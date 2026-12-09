#!/usr/bin/env bash
# Холодная пересборка llama-движка комплекта на мерж-коммите e47ce32cb.
#
# Почему холодная, а не «докомпилировать changed». Мера времени обязана относиться к той вершине,
# байты которой едут в комплект: в тёплом прогоне ggml/ не трогается апстрим-мержем (изменены
# common/, jinja/, src/), и build-measure отдала бы нули по CUDA-компиляции ровно там, где
# план §4.3 требует «время компиляции и линковки каждого движка». Нулевое время, выданное за
# результат сборки, и есть подтасовка; отдельный холодный каталог стоит 50 минут простоя CPU
# и оставляет прежние меры 19:35-20:27 свидетельством дерева aed9175a7.
#
# Каталог мер отдельный (dist/gpu-infer-kit-llama-cold): упаковщик сносит $Stage рекурсивно,
# и в 11.11 сырые меры уже исчезали внутри дерева комплекта.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

R='C:/Projects/Strata-3060Ti'
OUT="$R/dist/gpu-infer-kit-llama-cold"
LOG="$OUT/build-llama-cold.log"

mkdir -p "$OUT" || exit 2

echo "HEAD llama-kit   = $(git -C "$R/llama-kit" rev-parse --short HEAD) ($(git -C "$R/llama-kit" rev-parse --abbrev-ref HEAD))"
echo "dirty llama-kit  = $(git -C "$R/llama-kit" status --porcelain | wc -l) строк"
echo "носитель         = $R/llama-kit/build-kit-cold -> $OUT"

pwsh -NoProfile -ExecutionPolicy Bypass -File "$R/harness/scripts/build_kit.ps1" \
  -Engines llama \
  -Arch "86;89;120" \
  -LlamaSrc "$R/llama-kit" \
  -LlamaBuildDir "$R/llama-kit/build-kit-cold" \
  -Out "$OUT" 2>&1 | tee "$LOG"
rc=${PIPESTATUS[0]}
echo "  llama cold build rc=$rc"
ls -l --time-style=+%H:%M:%S "$OUT" | tail -8
exit $rc
