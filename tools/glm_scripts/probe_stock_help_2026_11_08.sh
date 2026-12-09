#!/bin/bash
# Проверка фактического списка флагов стоковой сборки:help-текст бинарника, а не греп по дереву.
# Дерево стока содержит Python-обвязку user_args, где --vram-reserve-mib упоминается, поэтому
# вывод «флага нет» обязан быть снят с самого exe.
set -u
EXE="C:/Projects/Strata-3060Ti/engine-stock/build-stock/strata-q36.exe"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/stock-q36-help.txt"
"$EXE" --help > "$OUT" 2>&1
echo "rc_help=$?"
echo "строк help: $(wc -l < "$OUT")"
for f in kv-type vram-reserve-mib att-mb prefill mtp draft-vocab chunk batch no-graph max-context native serve; do
  n=$(grep -c -- "$f" "$OUT")
  printf "    %-18s %s\n" "--$f" "$n"
done
