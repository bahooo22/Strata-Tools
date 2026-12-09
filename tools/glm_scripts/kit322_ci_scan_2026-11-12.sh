#!/usr/bin/env bash
# Единая мера утечек для файлов автоматики комплекта (12.11).
#
# Канон - E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py --prose: он ловит CJK,
# склейки кириллицы с латиницей и нелатинские алфавиты внутри русских слов. Для workflow это
# не косметика: строка лога Actions с примесью чужого алфавита - то, что пользователь видит
# вместо вердикта.
#
# Код возврата каждого файла печатается сразу после меры и не берётся из пайпа: в пайпе rc
# принадлежит хвосту конвейера, а не сканеру.
#
# Запуск:
#   bash kit322_ci_scan_2026-11-12.sh <файл> [<файл> ...]
# Коды возврата: 0 - все файлы чисты; 1 - в каком-то есть находки;
# 2 - проверка не состоялась (нет канона, пустой вход, rc=2 у сканера).
set -uo pipefail

LC="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
[ $# -ge 1 ] || { echo "ОТКАЗ: ни одного файла на входе - проверка не состоялась"; exit 2; }
[ -f "$LC" ] || { echo "ОТКАЗ: канон не найден ($LC) - проверка не состоялась"; exit 2; }

echo "канон: $(python -X utf8 "$LC" --version 2>&1)"
bad=0; noshow=0; n=0
for f in "$@"; do
    n=$((n + 1))
    if [ ! -f "$f" ]; then
        echo "ОТКАЗ: файла нет ($f) - проверка не состоялась"
        noshow=$((noshow + 1)); continue
    fi
    python -X utf8 "$LC" --prose "$f"
    rc=$?
    echo "rc($(basename "$f"))=$rc"
    case $rc in
        0) ;;
        1) bad=$((bad + 1)) ;;
        *) noshow=$((noshow + 1)) ;;
    esac
done
echo "файлов: $n, с находками: $bad, несостоявшихся проверок: $noshow"
[ "$noshow" -eq 0 ] || exit 2
[ "$bad" -eq 0 ] || exit 1
echo "SCAN GATE OK"
