#!/usr/bin/env bash
# Уборка черновиков тел коммитов: удаляются ровно те два файла, что создавались этим вечером,
# имя печатается до и после. Ничего не удаляется молча и ничего не удаляется маской по каталогу.
set -u
E="C:/Projects/Strata-3060Ti/engine"
L="C:/Projects/Strata-3060Ti/llama.cpp"
FILES=("$E/.git/MSG_kit458_run12_docs" "$L/.git/MSG_kit459_run12_weight")

echo "до уборки:"
ls "$E/.git/"MSG_* 2>/dev/null
ls "$L/.git/"MSG_* 2>/dev/null
for f in "${FILES[@]}"; do
  if [ -f "$f" ]; then
    rm -f "$f" && echo "УДАЛЁН: $f"
  else
    echo "НЕТ ФАЙЛА (уже убран или путь неверен): $f"
  fi
done
echo
echo "после уборки:"
n_e=$(ls "$E/.git/"MSG_* 2>/dev/null | wc -l)
n_l=$(ls "$L/.git/"MSG_* 2>/dev/null | wc -l)
echo "engine MSG_*$n_e, llama.cpp MSG_*$n_l"
[ "$n_e" -eq 0 ] && [ "$n_l" -eq 0 ] && echo "ВЕРДИКТ: черновики тел убраны" || echo "ВЕРДИКТ: остались файлы - разобраться"
