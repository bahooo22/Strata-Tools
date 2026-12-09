#!/usr/bin/env bash
# Снимает факты о дереве E:/tmp/fa-q40 для ревью реализации FA q4_0 (read-only).
# Каждая секция печатает заголовок и, если данных нет, явно пишет "НЕТ ДАННЫХ: <почему>".
set -u
W=/e/tmp/fa-q40
out=${1:-/e/tmp/fa_q40_probe.txt}
{
  echo "=== 1. состояние дерева (git status --porcelain)"
  git -C "$W" status --porcelain || echo "НЕТ ДАННЫХ: git status упал"

  echo "=== 2. что изменено против 9ecacd60 (полный --stat, не только два файла)"
  git -C "$W" diff 9ecacd60 --stat || echo "НЕТ ДАННЫХ: diff упал"

  echo "=== 3. коммиты ветки поверх 9ecacd60"
  n=$(git -C "$W" rev-list --count 9ecacd60..HEAD 2>/dev/null || echo "")
  if [ -z "$n" ]; then echo "НЕТ ДАННЫХ: rev-list упал"
  elif [ "$n" = "0" ]; then echo "0 коммитов: правки только в рабочем дереве (HEAD == 9ecacd60)"
  else git -C "$W" log --oneline 9ecacd60..HEAD
  fi

  echo "=== 4. HEAD"
  git -C "$W" log -1 --format='%h %s' || echo "НЕТ ДАННЫХ"

  echo "=== 5. где создаётся поток st (флаги) и все вызовы q36_fa_launch*"
  grep -n "cudaStreamCreate\|q36_fa_launch" "$W/src/qwen35/q36_engine.cu" || echo "НЕТ ДАННЫХ: совпадений нет"

  echo "=== 6. кто вызывает q36_fa_launch* вне движка (тесты, другие файлы)"
  hits=$(grep -rn --include=*.cu --include=*.cpp --include=*.cuh --include=*.cuh --include=*.h "q36_fa_launch" "$W/src" "$W/tests" "$W/include" 2>/dev/null | grep -v "q36_engine.cu\|q36_fa.cuh" || true)
  if [ -z "$hits" ]; then echo "НЕТ ДАННЫХ: других вызовов нет (только q36_engine.cu)"
  else echo "$hits"
  fi

  echo "=== 7. читается ли a.stride_kv_h_bytes хоть где-нибудь"
  c=$(grep -c "stride_kv_h_bytes" "$W/src/qwen35/q36_fa.cuh")
  echo "упоминаний в q36_fa.cuh: $c (1 = только объявление, 2 = объявление + заполнение, поле мёртвое)"
  grep -n "stride_kv_h_bytes" "$W/src/qwen35/q36_fa.cuh"

  echo "=== 8. затенение i0: все объявления i0 в q36_fa.cuh"
  grep -n "int i0" "$W/src/qwen35/q36_fa.cuh"

  echo "=== 9. включён ли -Wshadow в сборку"
  s=$(grep -rn "Wshadow" "$W/CMakeLists.txt" "$W/cmake" 2>/dev/null || true)
  if [ -z "$s" ]; then echo "-Wshadow НЕ встречается ни в CMakeLists.txt, ни в cmake/"; else echo "$s"; fi

  echo "=== 10. размеры аллокаций k16/v16 (init против ленивой) одной строкой"
  grep -n "k16 = dalloc_t\|v16 = dalloc_t" "$W/src/qwen35/q36_engine.cu"
} > "$out" 2>&1
echo "rc=$? out=$out"
