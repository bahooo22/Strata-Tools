#!/usr/bin/env bash
# P. Раскладка канонического комплекта (#338). Ничего не удаляет: два mv, оба обратимы.
#
# Проблема мерима и доказана инвентарём kit_dist_inventory_2026_11-12.sh: канон §4.4 зовёт комплект
# dist/gpu-infer-kit, а упаковщик пишет в свой дефолт dist/stage/gpu-infer-kit. В каноне поэтому
# лежат БАЙТЫ ПРЕЖНЕГО ночного прогона (build-measure 2026-11-12, strata-q36.exe 225 454 592 Б),
# а свежие (2026-11-12b, 225 444 864 Б, elf-proof [sm_120 sm_120a sm_86 sm_89]) - в stage.
# Точка истины показывала не те байты, что собраны после синка 12.11.
#
# Прежнее дерево уезжает в dist/_superseded/ ПОЛНОСТЬЮ, вместе с пятью файлами сырых мер
# (arch-probe-*.json, build-*.log, kit-weight.json), которых в каноне упаковщик не носит:
# они не воспроизводятся повторной упаковкой, и выбросить их значило бы потерять носитель.
# Дублируют его же и архивы: dist/gpu-infer-kit-2026-11-12.zip (831 205 009 Б) - это то же дерево.
set -u
R="C:/Projects/Strata-3060Ti"
CANON="$R/dist/gpu-infer-kit"
STAGE="$R/dist/stage/gpu-infer-kit"
OLD="$R/dist/_superseded/gpu-infer-kit-2026-11-12-nightly"

sha() { [ -f "$1" ] && certutil -hashfile "$1" SHA256 2>/dev/null | sed -n 2p || echo НЕТ; }

echo "== до =="
for d in "$CANON" "$STAGE"; do
  printf '  %-58s %6s файлов %14s байт  версия меры=%s\n' "${d#$R/}" \
    "$(find "$d" -type f 2>/dev/null | wc -l)" "$(du -sb "$d" 2>/dev/null | cut -f1)" \
    "$(python -c 'import json,sys;print(json.load(open(sys.argv[1],encoding="utf-8")).get("version","?"))' "$d/build-measure.json" 2>/dev/null)"
done
BEFORE_CANON=$(sha "$CANON/bin/strata-q36.exe"); BEFORE_STAGE=$(sha "$STAGE/bin/strata-q36.exe")
echo "  sha strata-q36.exe: канон=$BEFORE_CANON"
echo "                        stage=$BEFORE_STAGE"
[ "$BEFORE_CANON" = "$BEFORE_STAGE" ] && { echo "  ОДИНАКОВЫЕ байты - перекладка не требуется"; exit 0; }
if [ -e "$OLD" ]; then echo "  ОТКАЗ: $OLD уже существует - руками решим, куда девать"; exit 4; fi
case "$BEFORE_STAGE" in *[!0-9A-Fa-f]*|"") echo "  ОТКАЗ: не снят sha свежего бинарника"; exit 4;; esac

mkdir -p "$R/dist/_superseded"
mv "$CANON" "$OLD"; rc1=$?
mv "$STAGE" "$CANON"; rc2=$?
echo "== mv rc: в _superseded=$rc1, stage->канон=$rc2 =="
if [ "$rc1" != 0 ] || [ "$rc2" != 0 ]; then echo "  ОТКАЗ: перекладка не состоялась, чинить руками"; exit 5; fi

echo "== после =="
printf '  канон: %s файлов %s байт, версия меры=%s\n' "$(find "$CANON" -type f | wc -l)" \
  "$(du -sb "$CANON" | cut -f1)" \
  "$(python -c 'import json,sys;print(json.load(open(sys.argv[1],encoding="utf-8")).get("version","?"))' "$CANON/build-measure.json" 2>/dev/null)"
AFTER=$(sha "$CANON/bin/strata-q36.exe")
echo "  sha strata-q36.exe в каноне = $AFTER"
[ "$AFTER" = "$BEFORE_STAGE" ] && echo "  СОВПАЛ со снятым до перекладки (байты не изменились)" || echo "  РАСХОЖДЕНИЕ - проверить!"
printf '  _superseded: %s файлов %s байт\n' "$(find "$OLD" -type f | wc -l)" "$(du -sb "$OLD" | cut -f1)"
echo "  stage теперь: $(ls -A "$R/dist/stage" 2>/dev/null | wc -l) записей"
df -B1 /c | tail -1 | awk '{printf "  C: свободно %.2f ГБ (до перекладки было столько же: удаления нет)\n", $4/1e9}'
echo "  отмена: mv \"$CANON\" \"$STAGE\" && mv \"$OLD\" \"$CANON\""
