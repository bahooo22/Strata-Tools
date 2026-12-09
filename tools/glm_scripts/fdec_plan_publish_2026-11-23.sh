#!/usr/bin/env bash
# Публикация утверждённого плана переноса FDEC как артефакта сеанса 2026-11-23.
# Источник — файл плана main-агента, назначение — glm/2026-11-23_session/.
# Режимы: --check (ничего не пишет, только состояние) / --apply (пишет артефакт и прогоняет мерку).
set -u

SRC="/c/Users/eXample/.qoder/plans/wistful-mountain-egret.md"
DST="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session/fdec-porting-plan-2026-11-23.md"
MEASURE="/e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/artifact_measure_2026_11_23.sh"

MODE="${1:---check}"

[ -f "$SRC" ] || { echo "MISSING SRC: $SRC"; exit 1; }
[ -f "$MEASURE" ] || { echo "MISSING MEASURE: $MEASURE"; exit 1; }

src_cr=$(tr -dc '\r' < "$SRC" | wc -c)
echo "src: lines=$(wc -l < "$SRC") bytes=$(wc -c < "$SRC") CR=$src_cr"
[ -f "$DST" ] && echo "dst: существует, будет перезаписан" || echo "dst: ещё нет"
echo "src h1: $(sed -n '1p' "$SRC")"

if [ "$MODE" = "--check" ]; then
  echo "CHECK ONLY: ни файл плана, ни артефакт не тронуты"
  exit 0
fi
[ "$MODE" = "--apply" ] || { echo "usage: $0 [--check|--apply]"; exit 2; }

tmp="$DST.tmp.$$"
{
  echo "# План переноса FDEC под наш q36 (A14) — артефакт сеанса 2026-11-23"
  echo
  echo "Носитель: утверждённый план main-агента (\`wistful-mountain-egret.md\`) по заданию сеанса"
  echo "\`443fddf1-c6a1-4de1-a762-0b61e5ca941c\` от 23.11.2026. HEAD мерок — \`45f1b46a0\`, их клон —"
  echo "\`G:/Research/forks/4gbVramStrata\`. Сборка, прогоны и GPU остаются за заказчицей: здесь только план"
  echo "и ссылки на строки. Разбор их ядра в этом ходе был разделён на 8 параллельных read-only агентов и"
  echo "добирающих двух; все их-сторонние строки сняты ими и пересняты поиском по файлу."
  echo
  echo "---"
  echo
  tail -n +2 "$SRC"
} > "$tmp" 2>/dev/null || { echo "WRITE FAILED"; rm -f "$tmp"; exit 1; }

mv -f "$tmp" "$DST" || { echo "MOVE FAILED"; rm -f "$tmp"; exit 1; }
echo "written: $DST"
bash "$MEASURE" "$DST"
