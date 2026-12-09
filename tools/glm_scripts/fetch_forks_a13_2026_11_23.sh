#!/usr/bin/env bash
# R8: скачивание нужных форков в g:/Research/forks (разрешено пользователем 23.11.2026).
# Режимы: --preflight (только осмотр, ничего не пишет) | --clone (по одному git clone на репо, анонимно)
#         | --report (tip, merge-base против c6f6427d9, греп содержимого, вердикт «полезно нам / нет»)
# Правилa: ни rm, ни перезаписи, ни fetch/pull/checkout внутри чужих клонов; существующие 8 директорий не трогаем.
set -uo pipefail

DEST="${DEST:-/g/Research/forks}"
OURS="${OURS:-/c/Projects/Strata-3060Ti/engine}"
BASE="c6f6427d9"   # merge-base с Niko1221/Strata, против которого меряется дельта чужих форков

# owner/repo | имя целевой директории | флаги clone | зачем
declare -a SPECS=(
  "hjotha/Strata|hjotha-Strata|--single-branch --depth 20|слой hf-stream: blame, боковые ветки, diff 92a4b4f0c целиком"
  "xrip/Strata|xrip-Strata|--no-single-branch --depth 50|head-repo его PR 1821/2140/2290: чем правил decode"
  "st0rer/RustingStrata|st0rer-RustingStrata|--single-branch --depth 50|calibrate и --chunk: как выбирается размер чанка"
)

spec_field() { local IFS='|'; local -a f=($1); echo "${f[$2]}"; }

preflight() {
  echo "== R8 preflight =="
  echo "dest: $DEST"
  if [ ! -d "$DEST" ]; then echo "DEST_MISSING: $DEST — создавать каталог вне рабочего дерева не буду, скажи «создай»"; return 1; fi
  echo "существующие директории ($(ls -1 "$DEST" | wc -l)):"
  ls -1 "$DEST"
  echo "-- целевые: уже есть / нет --"
  local s name
  for s in "${SPECS[@]}"; do
    name=$(spec_field "$s" 1)
    if [ -e "$DEST/$name" ]; then echo "ЕСТЬ     $name — клонировать не буду"
    else echo "не хватает  $name"; fi
  done
  echo "-- имя по конвенции каталога? --"
  ls -1 "$DEST" | grep -q '-' && echo "конвенция <owner>-<repo> встречается в существующих именах" || echo "конвенции не видно"
  echo "-- место на G: --"
  df -h "$DEST" | tail -1
  echo "-- сеть (только HEAD, без тела) --"
  curl -s -o /dev/null -m 10 -w 'github HTTP %{http_code}\n' https://github.com/hjotha/Strata || echo "curl недоступен"
}

clone() {
  local s url name flags
  for s in "${SPECS[@]}"; do
    url=$(spec_field "$s" 0); name=$(spec_field "$s" 1); flags=$(spec_field "$s" 2)
    if [ -e "$DEST/$name" ]; then echo "ПРОПУСК $name (уже есть)"; continue; fi
    echo "== clone $url -> $name ($flags) =="
    # shellcheck disable=SC2086
    git clone --quiet $flags "https://github.com/$url" "$DEST/$name"
    echo "rc=$? $name"
  done
}

report() {
  local s url name why hits
  for s in "${SPECS[@]}"; do
    url=$(spec_field "$s" 0); name=$(spec_field "$s" 1); why=$(spec_field "$s" 3)
    echo "== $name =="
    [ -d "$DEST/$name/.git" ] || { echo "нет клона — мерка не снималась"; continue; }
    echo "tip     : $(git -C "$DEST/$name" rev-parse --short=10 HEAD)  $(git -C "$DEST/$name" log -1 --format=%cd --date=iso)"
    echo "ветки   : $(git -C "$DEST/$name" branch -r | wc -l)"
    echo "строк   : $(git -C "$DEST/$name" log --oneline | wc -l) (с ограничением глубины)"
    echo "база $BASE: $(git -C "$DEST/$name" merge-base --is-ancestor "$BASE" HEAD 2>/dev/null && echo 'предок' || echo 'не в истории (глубина или другой корень)')"
    for pat in hf_stream DOWN_SUB8 calibrate super_chunk; do
      hits=$(git -C "$DEST/$name" grep -il "$pat" HEAD 2>/dev/null | wc -l)
      printf '  греп %-12s %s файлов\n' "$pat" "$hits"
    done
    echo "зачем: $why"
  done
  echo "== дельта hf-stream против нашей базы, если клон есть =="
  if [ -d "$DEST/hjotha-Strata/.git" ]; then
    git -C "$DEST/hjotha-Strata" log --oneline -4
    git -C "$DEST/hjotha-Strata" show --numstat --format='%h %s' 92a4b4f0c 2>/dev/null | head -20
  fi
}

deep() {
  # Добираем то, чего code search не видит: боковые ветки, blame, кто чем правил decode, как calibrate выбирает чанк.
  if [ -d "$DEST/hjotha-Strata/.git" ]; then
    echo "== hjotha: ветки =="
    git -C "$DEST/hjotha-Strata" branch -r
    echo "== hjotha: blame hf_stream.cpp (кто трогал файл) =="
    git -C "$DEST/hjotha-Strata" ls-files engine/src/core/hf_stream.cpp >/dev/null 2>&1 &&
      git -C "$DEST/hjotha-Strata" blame --line-porcelain engine/src/core/hf_stream.cpp 2>/dev/null |
        grep -c '^author '
    git -C "$DEST/hjotha-Strata" blame --line-porcelain engine/src/core/hf_stream.cpp 2>/dev/null |
      grep '^author ' | sort | uniq -c | sort -rn
    echo "== hjotha: что делает hf_stream.cpp (сигнатуры и ключевые syscall) =="
    grep -nE '^[a-zA-Z_].*\(|pthread_create|std::thread|Range|206|curl|http|cudaMemcpy|pread|fread' \
      "$DEST/hjotha-Strata/engine/src/core/hf_stream.cpp" | head -60
    echo "== hjotha: хвост 92a4b4f0c — как включается (флаги/env) =="
    git -C "$DEST/hjotha-Strata" show 92a4b4f0c -- engine/src/core/native_dense.cpp | grep -nE '^\+.*(hf_stream|Range|cudaMemcpy|offset)' | head -25
  fi
  if [ -d "$DEST/xrip-Strata/.git" ]; then
    echo "== xrip: список веток и дельта каждой против базы $BASE =="
    local b n
    for b in $(git -C "$DEST/xrip-Strata" for-each-ref --format='%(refname:short)' refs/remotes/origin); do
      n=$(git -C "$DEST/xrip-Strata" rev-list --count "$BASE..$b" 2>/dev/null || echo na)
      printf '%-46s ahead=%s\n' "$b" "$n"
    done
    echo "== xrip: греп sub8 / TQ_ / DOWN по всем веткам =="
    for b in $(git -C "$DEST/xrip-Strata" for-each-ref --format='%(refname:short)' refs/remotes/origin); do
      hits=$(git -C "$DEST/xrip-Strata" grep -ilE 'sub8|STRATA_TQ_' "$b" -- 'engine/*' 2>/dev/null | wc -l)
      [ "$hits" != 0 ] && printf '  %-46s %s файлов\n' "$b" "$hits"
    done
    echo "== xrip: чем он реально правит (numstat его веток против merge-base с апстримом) =="
    for b in $(git -C "$DEST/xrip-Strata" for-each-ref --format='%(refname:short)' refs/remotes/origin | head -12); do
      mb=$(git -C "$DEST/xrip-Strata" merge-base "$BASE" "$b" 2>/dev/null)
      [ -z "$mb" ] && continue
      echo "--- $b (mb ${mb:0:9}) ---"
      git -C "$DEST/xrip-Strata" log --oneline "$mb..$b" | head -8
      git -C "$DEST/xrip-Strata" diff --numstat "$mb..$b" | sort -k1 -rn | head -6
    done
  fi
  if [ -d "$DEST/st0rer-RustingStrata/.git" ]; then
    echo "== st0rer: носители calibrate =="
    git -C "$DEST/st0rer-RustingStrata" grep -il calibrate HEAD | sed 's/^/  /'
    echo "== st0rer: как выбирается чанк =="
    git -C "$DEST/st0rer-RustingStrata" grep -nE 'chunk|calibrate' HEAD -- '*.rs' 'README.md' 'docs/*' | head -50
  fi
  echo "== против нашего HEAD: сколько общих коммитов у каждого клона =="
  for name in hjotha-Strata xrip-Strata st0rer-RustingStrata; do
    [ -d "$DEST/$name/.git" ] || continue
    printf '%-22s ' "$name"
    git -C "$OURS" rev-parse HEAD >/dev/null 2>&1 || { echo "нет нашего дерева"; continue; }
    echo "наш tip $(git -C "$OURS" rev-parse --short=9 HEAD) / у клона $(git -C "$DEST/$name" rev-parse --short=9 HEAD)"
  done
}

case "${1:---preflight}" in
  --preflight) preflight ;;
  --clone)     clone ;;
  --report)    report ;;
  --deep)      deep ;;
  *) echo "rezhim: --preflight | --clone | --report | --deep"; exit 2 ;;
esac
