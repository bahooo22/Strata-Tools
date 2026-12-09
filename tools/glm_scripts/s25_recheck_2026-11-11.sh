#!/usr/bin/env bash
# Компактная пересъёмка трёх спорных мерок §2.5 после починки носителя: витрина, бюджет,
# справочные числа manifest.js. Печатает только вердикты и rc, без длинных списков автозаписей.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
P='C:/Projects/Strata-3060Ti'
D="$P/docs"
S='E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts'
L='E:/tmp/s25fix'
mkdir -p "$L"

run() {  # имя|команда; rc и последние 6 непустых строк, длинные строки обрезаются до 200
  local name="$1"; shift
  local log="$L/$(echo "$name" | tr ' /' '__').log"
  "$@" > "$log" 2>&1
  local rc=$?
  printf '%-34s rc=%d\n' "$name" "$rc"
  awk 'NF' "$log" | tail -n 6 | cut -c1-200 | sed 's/^/      /'
}

run "автоскан витрины"   python "$D/build_manifest.py" --check
run "бюджет витрины"     python "$D/build_manifest.py" --check-budget
run "справочные числа"   python "$S/manifest_counts_gate_2026-11-11.py"
