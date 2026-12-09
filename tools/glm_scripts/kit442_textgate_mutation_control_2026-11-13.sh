#!/bin/bash
# Контроль текстового гейта на двух входах, чтобы зелёный baseline не был ложным:
# копия 9 файлов манифеста без изменений (ждём rc=0) и та же копия с путём стенда в README.en.md
# (ждём rc=1 и что находка названа этим файлом). Реальное дерево не трогается - меряется копия.
# Коды возврата снимаются сразу после каждого вызова, не из пайпа.
set -u
ENGINE="C:/Projects/Strata-3060Ti/engine"
KIT_SRC="$ENGINE/packaging/kit"
PROBE="E:/tmp/kit442_textgate_probe"

if [ ! -d "$KIT_SRC" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет каталога $KIT_SRC"
  exit 2
fi

FILES=(detect.py classify.py gguf_meta.py recommend.py models.json start.ps1 START.bat README.ru.md README.en.md)

for kind in clean dirty; do
  dir="$PROBE/$kind"
  rm -rf "$dir" 2>/dev/null
  mkdir -p "$dir" || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: не создал $dir"; exit 2; }
  n=0
  for f in "${FILES[@]}"; do
    if [ -f "$KIT_SRC/$f" ]; then
      cp "$KIT_SRC/$f" "$dir/$f" && n=$((n + 1))
    else
      echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет входа $KIT_SRC/$f"
      exit 2
    fi
  done
  echo "копия $kind: файлов=$n"
done

printf 'logs in D:\\tmp\\x\r\n' >> "$PROBE/dirty/README.en.md"

pwsh -NoProfile -NonInteractive -File "$KIT_SRC/ci/pack_kit.ps1" -TextGate -KitSrc "$PROBE/clean" \
  > "$PROBE/out_clean.txt" 2>&1
rc_clean=$?
pwsh -NoProfile -NonInteractive -File "$KIT_SRC/ci/pack_kit.ps1" -TextGate -KitSrc "$PROBE/dirty" \
  > "$PROBE/out_dirty.txt" 2>&1
rc_dirty=$?

echo "rc(clean)=$rc_clean (ждём 0)   rc(dirty)=$rc_dirty (ждём 1)"
echo "--- вывод clean ---"
cat "$PROBE/out_clean.txt"
echo "--- вывод dirty ---"
cat "$PROBE/out_dirty.txt"

verdict=0
[ "$rc_clean" = "0" ] || { echo "ДЕФЕКТ: чистая копия не зелёная"; verdict=1; }
[ "$rc_dirty" = "1" ] || { echo "ДЕФЕКТ: посаженная находка не окрашена (rc=$rc_dirty)"; verdict=1; }
grep -q "README.en.md" "$PROBE/out_dirty.txt" || { echo "ДЕФЕКТ: находка не названа файлом"; verdict=1; }

echo "ИТОГ: контроль гейта rc=$verdict (rc_clean=$rc_clean rc_dirty=$rc_dirty)"
exit $verdict
