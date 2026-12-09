#!/bin/bash
# Перенос мер сегмента 13.11 из E:/tmp в хранилище glm/scripts с проверкой размеров.
set -u
SRC="E:/tmp"
DST="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
LIST="kit412_doc_gates_2026-11-13.sh
kit413_body_acceptance_2026-11-13.sh
kit414_llama_doc_gates_2026-11-13.sh
kit415_llama_body_acceptance_2026-11-13.sh
kit416_llama_push_runs_2026-11-13.py
kit417_release_body_source_2026-11-13.py"

cd "$SRC" || exit 2
missing=0
for f in $LIST; do
  if [ ! -f "$SRC/$f" ]; then
    echo "НЕТ ВХОДА: $f"
    missing=$((missing + 1))
  fi
done
if [ "$missing" -ne 0 ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: отсутствует $missing файлов входа"
  exit 2
fi

for f in $LIST; do
  a=$(wc -c < "$SRC/$f")
  if [ -f "$DST/$f" ]; then
    b=$(wc -c < "$DST/$f")
    if [ "$a" -eq "$b" ]; then
      echo "УЖЕ ЛЕЖИТ ТАКОЙ ЖЕ: $f ($a байт)"
      continue
    fi
    cp -f "$SRC/$f" "$DST/$f"
    b2=$(wc -c < "$DST/$f")
    echo "ПЕРЕЗАПИСАН: $f было=$b стало=$b2 вход=$a"
  else
    cp "$SRC/$f" "$DST/$f"
    b2=$(wc -c < "$DST/$f")
    echo "СКОПИРОВАН: $f вход=$a выход=$b2"
  fi
done

echo "--- список мер kit41* в хранилище ---"
ls -l "$DST" | grep -c "kit41" || true
echo "ПЕРЕНОС ЗАВЕРШЁН rc=0"
