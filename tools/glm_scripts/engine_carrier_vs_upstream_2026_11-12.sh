#!/usr/bin/env bash
# Мерка 6: носитель Страты против апстрима — не устарел ли собранный exe относительно upstream/main.
set -u
S="/c/Projects/Strata-3060Ti"
E="$S/engine"
X="$E/build-kit/strata-q36.exe"

echo "  exe: $(ls -l --time-style=long-iso "$X" 2>/dev/null | awk '{print $5" Б  "$6" "$7}')"
echo "  tree HEAD     : $(git -C "$E" rev-parse HEAD)"
echo "  tree upstream : $(git -C "$E" rev-parse upstream/main)"
echo "  одинаковые ли деревья (пусто = идентичны):"
git -C "$E" diff --stat HEAD upstream/main
echo "  наши коммиты, тронувшие src/qwen35 или include/strata (HEAD 83 поверх базы):"
git -C "$E" log --format='      %h %cd %s' --date=short -8 upstream/main..HEAD -- src/qwen35 include/strata packaging/kit
echo
echo "  есть ли в exe маркер гейта окна, починенного сегодня (#5715):"
for m in 'kv_tok_f32' 'STRATA_Q36_SUPER_CHUNK' '--vram-reserve-mib'; do
  n=$(LC_ALL=C grep -c -a -F -e "$m" "$X" 2>/dev/null)
  echo "      $m : $n"
done
