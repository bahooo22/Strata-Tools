#!/usr/bin/env bash
# Какое обоснование timeout-minutes стоит в README и откуда оно. Для каждого снятого прогона
# печатает: набор архитектур по строкам компиляции (compute_XX), план рёбер ninja, число компиляций
# и линковок, build_s из measure-файла и что говорит сам README. Cold-прогон с другим набором
# архитектур - это уже не то число, которое можно ставить в лимит.
set -u
BASE="/c/Projects/Strata-3060Ti/dist"
DRY="/c/tmp/kit-ci-dry"
ENGINE="/c/Projects/Strata-3060Ti/engine"

probe() {
  local dir="$1" tag="$2"
  local log="$dir/build-llama.log"
  [ -f "$log" ] || log="$dir/build-strata.log"
  if [ ! -f "$log" ]; then echo "$tag: НЕТ ЛОГА в $dir"; return; fi
  local archs plan bytes
  archs=$(grep -oE 'compute_[0-9]+[a-z]*' "$log" | sort -u | tr '\n' ' ')
  plan=$(grep -oE "\[[ 0-9]+/[ 0-9]+\]" "$log" | sed -E 's/.*\/ *([0-9]+)\]/\1/' | sort -n | tail -1)
  bytes=$(stat -c %s "$log")
  local meas="$dir/build-measure.partial.json"
  [ -f "$meas" ] || meas="$dir/build-measure.json"
  local claim="нет measure-файла"
  if [ -f "$meas" ]; then
    claim=$(python -X utf8 -c "
import json,sys
d=json.load(open(sys.argv[1],encoding='utf-8'))
for n,e in d.get('engines',{}).items():
    print('%s: build_s=%s рёбер=%s' % (n, e.get('build_s'),
          (e.get('build_compiles') or 0) + (e.get('build_links') or 0)))
" "$meas" 2>/dev/null | tr '\n' ' ')
  fi
  echo "$tag: ${bytes} Б | арх: ${archs:-не видно} | план: ${plan:-нет} | мера: ${claim:-нет}"
}

probe "$BASE/gpu-infer-kit-llama-cold"   "llama cold 11.11"
probe "$BASE/gpu-infer-kit-llama-sync3"  "llama sync3 12.11"
probe "$BASE/gpu-infer-kit-strata-cold3" "strata cold3 12.11"
probe "$BASE/gpu-infer-kit-strata-cold"  "strata cold 11.11"
probe "$DRY/kit"                         "CI-верная strata 12.11"

echo "--- что утверждает README ---"
grep -n "timeout-minutes\|712.6\|2788.8\|737.7\|3321" \
  "$ENGINE/packaging/kit/README.ru.md" "$ENGINE/.github/workflows/kit-build.yml" |
  sed 's/^/  /'
grep -rn "timeout-minutes" "$ENGINE/.github/workflows/" "$ENGINE/../llama-kit/.github/workflows/" 2>/dev/null |
  sed 's/^/  /'
