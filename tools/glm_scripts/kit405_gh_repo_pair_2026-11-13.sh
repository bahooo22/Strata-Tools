#!/usr/bin/env bash
# Пара для меры «gh знает репозиторий»: рабочий набор workflow (ждём rc=0)
# и копия kit-release.yml без GH_REPO (ждём rc=1) - иначе зелёный вердикт неотличим от «мерка спит».
set -u
MEASURE="E:/tmp/kit404_gh_repo_gate_2026-11-13.py"
SRC="/c/Projects/Strata-3060Ti/engine/.github/workflows"
LL="/c/Projects/Strata-3060Ti/llama-kit/.github/workflows"
SABOTAGE=/e/tmp/kit404_sabotage_no_gh_repo.yml

echo "== рабочий набор =="
OUT=/e/tmp/kit404_work.out
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$MEASURE" > "$OUT" 2>&1; rc_work=$?
echo "rc(work)=$rc_work"; cat "$OUT"; echo

grep -v "GH_REPO:" "$SRC/kit-release.yml" > "$SABOTAGE"
if [ ! -s "$SABOTAGE" ]; then
  echo "ОТКАЗ: посадка не создана - саботаж-контроль не состоялся"
  exit 2
fi
# Мера - python на Windows: ей нужны пути этого вида, /e/... она не понимает (замер: FileNotFoundError).
SABOTAGE_W="$(cygpath -w "$SABOTAGE")"
SRC_W="$(cygpath -w "$SRC")"
LL_W="$(cygpath -w "$LL")"
echo "== посадка: kit-release.yml без GH_REPO =="
OUT2=/e/tmp/kit404_sab.out
KIT404_FILES="$SABOTAGE_W;$SRC_W/kit-build.yml;$LL_W/kit-build-cuda.yml" \
  PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$MEASURE" > "$OUT2" 2>&1; rc_sab=$?
echo "rc(sabotage)=$rc_sab"; cat "$OUT2"; echo

if [ "$rc_work" -eq 0 ] && [ "$rc_sab" -eq 1 ]; then
  echo "ГЕЙТ GH-РЕПОЗИТОРИЙ OK: набор чист, копия без GH_REPO краснеет"
  exit 0
fi
echo "ГЕЙТ GH-РЕПОЗИТОРИЙ НЕ ПРОЙДЕН: rc(work)=$rc_work rc(sabotage)=$rc_sab"
exit 1
