#!/bin/bash
# Снимка двух вещей одним прогоном перед правками README-пары (#358):
# 1) где сейчас прогон 12 (шаг компиляции/публикации) - мерой kit406;
# 2) baseline текстового гейта комплекта на текущем дереве - ровно тем вызовом, которым его зовёт
#    Actions (pack_kit.ps1 -TextGate -KitSrc <packaging/kit>), только путь стенда вместо «strata».
# Коды возврата снимаются сразу после каждой команды, из пайпа не берутся. Вывод мер - в файлы,
# здесь печатается только краткое сжатое состояние и оба rc.
set -u
RUN=43444961732
ENGINE="C:/Projects/Strata-3060Ti/engine"
KIT_SRC="$ENGINE/packaging/kit"

echo "== 1. прогон 12: шаги =="
python -X utf8 "E:/tmp/kit406_run_steps_2026-11-13.py" "$RUN" > "E:/tmp/out_kit441_run12_now.txt" 2>&1
rc_run=$?
echo "rc(kit406)=$rc_run"
tail -n 22 "E:/tmp/out_kit441_run12_now.txt"

echo
echo "== 2. baseline -TextGate на текущем дереве =="
if [ ! -d "$KIT_SRC" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет каталога $KIT_SRC"
  exit 2
fi
pwsh -NoProfile -NonInteractive -File "$KIT_SRC/ci/pack_kit.ps1" -TextGate -KitSrc "$KIT_SRC" \
  > "E:/tmp/out_kit441_textgate_baseline.txt" 2>&1
rc_text=$?
echo "rc(pack_kit -TextGate)=$rc_text"
tail -n 20 "E:/tmp/out_kit441_textgate_baseline.txt"

echo
echo "ИТОГ: rc_run=$rc_run rc_text=$rc_text"
