#!/bin/bash
# Сверяю шесть повторов этапа C (super N=8, 96k) по первичнику: pp и tg каждого прогона.
for F in "E:/tmp/gpu-queue-2026-11-08.log" "E:/tmp/gpu-queue-2026-11-08b.log"; do
  echo "== $F =="
  grep -n -E "n8|N=8|этап C" "$F" 2>&1 | cut -c1-200
done
echo
echo "== logs/strata-kat-iq4xs-96k-n8.log: строки DONE/tg/pp =="
grep -n -E "pp|tg|DONE|slot|free" "C:/Projects/Strata-3060Ti/harness/logs/strata-kat-iq4xs-96k-n8.log" 2>&1 | tail -25
