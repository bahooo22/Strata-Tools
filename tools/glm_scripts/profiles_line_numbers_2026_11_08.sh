#!/bin/bash
# Точные номера строк двух правок в profiles.md после редактирования.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
grep -n "prefill 2048, reserve 512 во всех пяти окнах\|96k–160k — att 256 при MTP 0\|80k.log:23\|KAT нельзя ставить рядом напрямую\|с \`--att-mb 256\` (первичник\|IQ4_XS, и потолок окна" \
  "C:/Projects/Strata-3060Ti/harness/reports/profiles.md"
