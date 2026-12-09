#!/usr/bin/env bash
# Контроль ветки отказа Test-StageSafe: отказ обязан случаться ДО любого Remove-Item, иначе
# защита существует только в тексте функции. Три формы, различающие причины:
# (1) каталог мер и каталог сборки - один путь, (2) меры внутри сносимого stage,
# (3) раздельные каталоги - clash-проверка молчит, а прогон спотыкается позже (пустой stage
#     не проходит по обязательным файлам), что и доказывает: ветка не красная по построению.
# Всё играется в E:/tmp/pack322-stage-safe: к носителям комплекта прогон не имеет касательства.
# Упаковщик - скрипт pwsh 7 (в шапке прямо это сказано), и только поэтому вывод читается как
# UTF-8: powershell.exe 5.1 пишет его в кодовой странице консоли, и grep по русским строкам
# молчал бы, а молчание меры читалось бы как «отказа нет».
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1 LC_ALL=C

H='C:/Projects/Strata-3060Ti/harness'
T='E:/tmp/pack322-stage-safe'
G='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
LOG="$G/kit322-stage-safe.log"
rm -rf "$T"; mkdir -p "$T/src" "$T/measures"
: > "$LOG"

fail=0
probe() {
  local title="$1" meas="$2" stage="$3" want="$4"
  local out="$T/out.txt"
  pwsh -NoProfile -ExecutionPolicy Bypass -File "$H/scripts/pack_kit.ps1" \
    -KitSrc "$T/src" -Measures "$meas" -Stage "$stage" \
    -Zip "$T/out.zip" -Version probe -NoCudaRuntime > "$out" 2>&1
  local rc=$?
  local clash pozdnij
  clash=$(grep -c "ОТКАЗ: каталог" "$out" 2>/dev/null || true)
  pozdnij=$(grep -c "нет обязательных файлов" "$out" 2>/dev/null || true)
  printf '  %-24s rc=%s clash=%s поздний-отказ=%s\n' "$title" "$rc" "$clash" "$pozdnij"
  { echo "=== $title (rc=$rc)"; cat "$out"; } >> "$LOG"
  if [ "$want" = refuse ]; then
    { [ "$rc" -eq 2 ] && [ "$clash" -eq 1 ]; } || { echo "    ПРОВАЛ: ждали rc=2 с одной clash-строкой"; fail=1; }
  else
    { [ "$clash" -eq 0 ] && [ "$pozdnij" -ge 1 ]; } || { echo "    ПРОВАЛ: раздельные каталоги не дошли до позднего отказа"; fail=1; }
  fi
}

probe "меры == stage"       "$T/measures" "$T/measures" refuse
probe "меры внутри stage"   "$T/measures" "$T"          refuse
probe "раздельные каталоги" "$T/measures" "$T/stage"    pass

# Отказ обязан предшествовать разрушительному действию: маркер в каталоге мер должен выжить.
echo mark > "$T/measures/keep.txt"
pwsh -NoProfile -ExecutionPolicy Bypass -File "$H/scripts/pack_kit.ps1" \
  -KitSrc "$T/src" -Measures "$T/measures" -Stage "$T/measures" \
  -Zip "$T/out.zip" -Version probe -NoCudaRuntime > "$T/out2.txt" 2>&1
rc=$?
{ echo "=== сохранность мер (rc=$rc)"; cat "$T/out2.txt"; } >> "$LOG"
if [ -f "$T/measures/keep.txt" ]; then
  echo "  сырые меры целы после отказа rc=$rc - проверка не состоялась иначе"
else
  echo "  ПРОВАЛ: отказ последовал за удалением каталога мер"; fail=1
fi

if [ "$fail" -eq 0 ]; then echo "КОНТРОЛЬ ЗЕЛЁНЫЙ: ветка отказа живая, стоит до разрушения"; exit 0; fi
echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ ИЛИ ПРОВАЛ (лог $LOG)"; exit 1
