#!/usr/bin/env bash
# Прогон байтового учёта (полноты) по первичникам-логам: план northern-forest-tench, маршрут docs/,
# пункт 2. Смысл меры - прежний прогон 09:22 17.11 прочитал 2 файла из 5 и выдал ложный ноль
# (патчей 0 при 84 файлах на диске). Здесь каждый лог мёрится отдельно, rc печатается СРАЗУ после
# меры (не из пайпа), а расхождение байтового учёта обязано быть нулевым.
#
#   bash inbox5_run_2026-11-17.sh            # четыре закрытых лога + живой последним
#   bash inbox5_run_2026-11-17.sh 211f       # только логи, чьё имя начинается с 211f
#
# Выходы: glm/2026-11-17_session/fullness-<id8>.json (сайдеккар) и .txt (учёт).
set -u
STAND="C:/Projects/Strata-3060Ti"
LOGDIR="C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Fork-gpu-unlock"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-17_session"
FILTER="${1:-}"
cd "$STAND" || exit 2
mkdir -p "$OUT"

# Живой лог текущего диалога пишется во время прогона, поэтому он идёт последним: если его
# расхождение окажется ненулевым из-за дописки, это будет видно по суффиксу, а не по щелям.
for id in 211f8688 d1f8d1b8 5b52012a 8fdce3b4 868d0376; do
  [ -n "$FILTER" ] && case "$id" in "$FILTER"*) ;; *) continue ;; esac
  src=$(ls "$LOGDIR"/$id-*.jsonl 2>/dev/null | head -1)
  if [ -z "$src" ]; then
    echo "$id: ПРОВЕРКА НЕ СОСТОЯЛАСЬ - файл не найден в $LOGDIR"
    continue
  fi
  size=$(stat -c %s "$src")
  echo "=== $id ($(date +%H:%M:%S)) вход $size Б ==="
  python -X utf8 docs/parse_inbox.py "$src" --fullness --stats --json "$OUT/fullness-$id.json" \
    > "$OUT/fullness-$id.txt" 2>&1
  rc=$?
  echo "rc=$rc"
  tail -6 "$OUT/fullness-$id.txt"
done
echo "готово $(date +%H:%M:%S)"
