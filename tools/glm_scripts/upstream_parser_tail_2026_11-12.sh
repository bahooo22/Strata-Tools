#!/usr/bin/env bash
# Мерка #7: хвост парсера аргументов их движка (что делает с незнакомым флагом)
# и живой ли у нас наш же errors="replace" в обвязке subprocess.
set -u
E="/c/Projects/Strata-3060Ti/engine"
UP="upstream/main"
git -C "$E" show "$UP:src/qwen35/q36_engine.cu" > /tmp/up_engine.cu 2>/dev/null || { echo "нет файла у апстрима"; exit 2; }
echo "их парсер, строки 3804..3822:"
awk 'NR>=3804 && NR<=3822 {printf "  %d: %s\n", NR, $0}' /tmp/up_engine.cu
echo
echo "наш парсер в том же месте (HEAD):"
grep -n 'a == "--hybrid-rows"' "$E/src/qwen35/q36_engine.cu" | head -2
awk 'NR>=4455 && NR<=4470 {printf "  %d: %s\n", NR, $0}' "$E/src/qwen35/q36_engine.cu"
echo
echo "== наш errors=replace в HEAD: контекст вызова (serve/server.py 1228..1235) =="
awk 'NR>=1228 && NR<=1235 {printf "  %d: %s\n", NR, $0}' "$E/serve/server.py"
echo "== то же у апстрима (1211..1218) =="
git -C "$E" show "$UP:serve/server.py" > /tmp/up_server.py 2>/dev/null
awk 'NR>=1211 && NR<=1218 {printf "  %d: %s\n", NR, $0}' /tmp/up_server.py
rc=$?
echo "rc=$rc"
