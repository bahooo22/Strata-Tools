#!/usr/bin/env bash
# Инвентарь бинарников: что собрано, из какого дерева, и устарело ли относительно ветки.
# Мерки: mtime exe, CMakeCache (домашний каталог исходников этого build-дерева), маркеры патчей
# прямо в байтах exe (ASCII-литералы), и число коммитов ветки, вышедших позже даты сборки.
set -u
ROOT="C:/Projects/Strata-3060Ti"
RAW="E:/tmp/binaries-inventory-2026-11-12.txt"
: > "$RAW"
say() { echo "$@" | tee -a "$RAW"; }

say "== A. кончики веток =="
for r in engine:main engine:upstream/main llama-kit:kit-all-sync llama-kit:origin/master bench:bench-3060ti; do
  d=${r%%:*}; ref=${r#*:}
  case "$d" in bench) d=llama.cpp;; esac
  out=$(git -C "$ROOT/$d" log -1 --format='%h %ad %s' --date=format:'%Y-%m-%d %H:%M' "$ref" 2>&1); rc=$?
  say "$d $ref -> rc=$rc ${out}"
done
say "-- dirty (porcelain, только первые 10) --"
for d in engine llama.cpp llama-kit harness; do
  n=$(git -C "$ROOT/$d" status --porcelain 2>/dev/null | wc -l); rc=$?
  say "$d: rc=$rc изменённых/неотслеженных = $n"
  git -C "$ROOT/$d" status --porcelain 2>/dev/null | head -10 | sed 's/^/    /' | tee -a "$RAW"
done

say ""
say "== B. build-деревья и их исходы =="
for bd in "$ROOT"/engine/build* "$ROOT"/llama-kit/build* "$ROOT"/llama.cpp/build*; do
  [ -d "$bd" ] || continue
  home=$(grep -m1 -E '^CMAKE_HOME_DIRECTORY' "$bd/CMakeCache.txt" 2>/dev/null); rc=$?
  say "--- $bd  (cache rc=$rc) ${home:-<нет CMakeCache>}"
  find "$bd" -maxdepth 3 -type f \( -name '*.exe' -o -name '*.dll' \) -printf '%TY-%Tm-%Td %TH:%TM  %10s  %p\n' 2>/dev/null \
    | sort -r | head -12 | tee -a "$RAW"
done

say ""
say "== C. portable-кит (что отдаём пользователю) =="
for k in "$ROOT"/engine/build-kit-portable "$ROOT"/kit* "$ROOT"/dist*; do
  [ -e "$k" ] || continue
  say "--- $k"
  find "$k" -maxdepth 2 -printf '%TY-%Tm-%Td %TH:%TM  %y %p\n' 2>/dev/null | sort -r | head -20 | tee -a "$RAW"
done

say ""
say "== D. маркеры наших патчей прямо в байтах exe =="
MARK_STRATA='STRATA_Q36_SUPER_CHUNK|STRATA_Q36_FA_LAYER|need %.1f MiB, free %.1f MiB|super_chunk|q36_fa'
MARK_LLAMA='upload stream|upload_stream|GGML_CUDA_UPLOAD_STREAM|moe-cache-tune'
for exe in "$ROOT"/engine/build/strata-q36.exe "$ROOT"/engine/build-kit/strata-q36.exe \
           "$ROOT"/llama-kit/build-kit-cold/bin/llama-server.exe; do
  [ -f "$exe" ] || { say "--- $exe : НЕТ ФАЙЛА"; continue; }
  mt=$(date -r "$exe" '+%F %H:%M'); sz=$(stat -c %s "$exe")
  say "--- $exe ($mt, $sz байт)"
  m=$([ -n "$(echo "$exe" | grep llama-server)" ] && echo "$MARK_LLAMA" || echo "$MARK_STRATA")
  IFS='|'
  for tok in $m; do
    c=$(grep -a -c -F "$tok" "$exe" 2>/dev/null); rc=$?
    say "    [$tok] rc=$rc hits=$c"
  done
  unset IFS
done

say ""
say "== E. устарело ли: коммиты ветки позже mtime главного exe =="
pair_check() {
  local label="$1" dir="$2" ref="$3" exe="$4"
  [ -f "$exe" ] || { say "$label: exe нет"; return; }
  local mt; mt=$(date -r "$exe" '+%Y-%m-%d %H:%M')
  local n; n=$(git -C "$dir" rev-list --count --since="$mt" "$ref" 2>/dev/null); local rc=$?
  say "$label: exe $mt, коммитов $ref позже = ${n:-?} (rc=$rc)"
  git -C "$dir" log --format='    %h %ad %s' --date=format:'%m-%d %H:%M' --since="$mt" "$ref" 2>/dev/null | head -6 | tee -a "$RAW"
}
pair_check "Strata build      " "$ROOT/engine"    main          "$ROOT/engine/build/strata-q36.exe"
pair_check "Strata build-kit  " "$ROOT/engine"    main          "$ROOT/engine/build-kit/strata-q36.exe"
pair_check "llama kit-all-sync" "$ROOT/llama-kit" kit-all-sync  "$ROOT/llama-kit/build-kit-cold/bin/llama-server.exe"
say "raw: $RAW"
