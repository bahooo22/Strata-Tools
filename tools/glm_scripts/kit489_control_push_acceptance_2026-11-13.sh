#!/usr/bin/env bash
# kit489: саботаж-контроль меры kit488 (приёмка пуша байтовым равенством живых копий).
# Зелёный вердикт ничего не стоит, пока не показано, что мера падает на трёх подменах
# входа и различает «проверка не состоялась» с неверным ref.
# Коды: 0 - все три контроля пойманы и эталон зелёный; 1 - контроль не пойман; 2 - сбой запуска.
set -o pipefail
M=E:/tmp/kit488_push_acceptance_bytes_2026-11-13.py
run() { # $1=метка $2=REF $3=PREV $4=ожидаемый rc
  out=E:/tmp/kit489_out_$(echo "$1" | tr -cd 'a-z0-9').txt
  PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$M" "$2" "$3" > "$out" 2>&1
  rc=$?
  if [ "$rc" = "$4" ]; then
    echo "  $1: rc=$rc (ждали $4) - $([ "$4" = "0" ] && echo "эталон зелёный" || echo "поймано")"
    grep -m1 -E 'НАХОДКА|ПРОВЕРКА НЕ СОСТОЯЛАСЬ' "$out" | cut -c1-150
    return 0
  fi
  echo "  $1: rc=$rc (ждали $4) - КОНТРОЛЬ НЕ ПОЙМАНА"
  tail -3 "$out"
  return 1
}

[ -f "$M" ] || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет меры $M"; exit 2; }
caught=0
run etalon_a820_vs_f89f a820bcba f89f40d5 0 && : || { echo "ВЕРДИКТ: эталон не зелёный"; exit 1; }
run same_ref_prev a820bcba a820bcba 1 && caught=$((caught+1))
run other_tip_not_pushed f89f40d5 371d29be 1 && caught=$((caught+1))
run bogus_ref_deadbeef deadbeef1111 a820bcba 2 && caught=$((caught+1))
if [ "$caught" != "3" ]; then
  echo "ВЕРДИКТ: поймано контролей $caught из 3"
  exit 1
fi
echo "ВЕРДИКТ: эталон зелёный, подмены пойманы 3 из 3"
exit 0
