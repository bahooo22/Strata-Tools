#!/usr/bin/env bash
# Мера холодности по ЛОГАМ, а не по метке build_kind: для каждого снятого лога сборки печатает
# было ли конфигурирование с нуля (строка идентификации компилятора), план рёбер ninja (максимум
# знаменателя в [N/M]), число компиляций и линковок и что про этот прогон утверждает его
# build-measure.partial.json. Нужно для пересъёмки обоснования timeout-minutes в README.
set -u
BASE="/c/Projects/Strata-3060Ti/dist"
DRY="/c/tmp/kit-ci-dry"

probe() {
  local dir="$1" tag="$2"
  local log="$dir/build-llama.log"
  [ -f "$log" ] || log="$dir/build-strata.log"
  if [ ! -f "$log" ]; then echo "$tag: НЕТ ЛОГА в $dir"; return; fi
  local bytes ident plan cxx cu link
  bytes=$(stat -c %s "$log")
  ident=$(grep -c "compiler identification is" "$log")
  plan=$(grep -oE "\[[ 0-9]+/[ 0-9]+\]" "$log" | sed -E 's/.*\/ *([0-9]+)\]/\1/' | sort -n | tail -1)
  cxx=$(grep -cE "^\s*\[[ 0-9]+/[ 0-9]+\] Building CXX object" "$log")
  cu=$(grep -cE "^\s*\[[ 0-9]+/[ 0-9]+\] Building (CUDA|C) object" "$log")
  link=$(grep -cE "^\s*\[[ 0-9]+/[ 0-9]+\] Linking " "$log")
  local meas="$dir/build-measure.partial.json"
  [ -f "$meas" ] || meas="$dir/build-measure.json"
  local claim="нет measure-файла"
  if [ -f "$meas" ]; then
    claim=$(python -X utf8 -c "
import json,sys
d=json.load(open(sys.argv[1],encoding='utf-8'))
for n,e in d.get('engines',{}).items():
    print('%s: build_s=%s compiles=%s links=%s kind=%s' % (
        n, e.get('build_s'), e.get('build_compiles'), e.get('build_links'), e.get('build_kind')))
" "$meas" 2>/dev/null | tr '\n' ' ')
  fi
  echo "$tag: $(basename "$log") ${bytes} Б | строк идентификации компилятора: $ident | план ninja: ${plan:-нет} | компиляций CXX: $cxx, CUDA/C: $cu, линковок: $link"
  echo "     мера утверждает: ${claim:-нет measure}"
}

probe "$BASE/gpu-infer-kit-llama-cold" "llama cold 11.11"
probe "$BASE/gpu-infer-kit-llama-sync3" "llama sync3 12.11"
probe "$BASE/gpu-infer-kit-llama-sync2" "llama sync2 11.11"
probe "$BASE/gpu-infer-kit-strata-cold3" "strata cold3 12.11"
probe "$DRY/kit" "strata CI-верная 12.11"
