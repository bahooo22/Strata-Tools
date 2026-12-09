#!/bin/bash
# Контекст всех мест, где README говорят про прогон 11, загрузку ассета и публикацию в Actions:
# нужно убедиться, что ни одна фраза не приписывает Actions публикацию архива, которого там не было.
# Прежняя редакция меряла утверждения о публикации только по двум файлам из пяти и резала вывод
# `head -n 30` без пометки, поэтому «пусто» нельзя было отличить от «не смотрели».
set -u
FILES=(
  "C:/Projects/Strata-3060Ti/engine/packaging/kit/README.ru.md"
  "C:/Projects/Strata-3060Ti/engine/packaging/kit/README.en.md"
  "C:/Projects/Strata-3060Ti/llama.cpp/bench-3060ti/kit/README.ru.md"
  "C:/Projects/Strata-3060Ti/llama.cpp/bench-3060ti/kit/README.en.md"
  "C:/Projects/Strata-3060Ti/engine/README.md"
)
for f in "${FILES[@]}"; do
  if [ ! -f "$f" ]; then
    echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет файла $f"
    exit 2
  fi
done

echo "### кто публикует: строки про публикацию, загрузку и ассет ###"
total_pub=0
for f in "${FILES[@]}"; do
  n=$(grep -c -i -E "публик|загруз|upload|ассет|asset" "$f")
  total_pub=$((total_pub + n))
  echo "--- $f: совпадений=$n"
  grep -n -i -E "публик|загруз|upload|ассет|asset" "$f" | head -n 12
  [ "$n" -gt 12 ] && echo "    (обрезано: показаны 12 из $n)"
done
echo
echo "### упоминания прогонов 6/11/12 с контекстом ###"
total_run=0
for f in "${FILES[@]}"; do
  n=$(grep -c -E "43388763285|43422717479|43444961732|№6|№11|прогона 6|прогона 11|run 6|run 11" "$f")
  total_run=$((total_run + n))
  echo "--- $f: совпадений=$n"
  grep -n -E "43388763285|43422717479|43444961732|№6|№11|прогона 6|прогона 11|run 6|run 11" "$f" | head -n 12
  [ "$n" -gt 12 ] && echo "    (обрезано: показаны 12 из $n)"
done
echo "ИТОГ: строк о публикации=$total_pub, строк о прогонах=$total_run"
# Пустой вход - провал меры, а не «находок нет».
if [ "$total_pub" -eq 0 ] && [ "$total_run" -eq 0 ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ни одного совпадения во всех пяти файлах"
  exit 2
fi
exit 0
