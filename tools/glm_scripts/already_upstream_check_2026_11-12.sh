#!/usr/bin/env bash
# Мерка #6: точечная сверка кандидатов «уже у апстрима» + что из их кода не доехало до нас.
set -u
E="/c/Projects/Strata-3060Ti/engine"
UP="upstream/main"

echo "== A. 4f0b1248 (serve: errors=replace) — что добавили мы и есть ли это у них =="
git -C "$E" show --stat --format='%h %ad %s' --date=short 4f0b1248 | head -8
echo "  наши добавленные строки (serve/server.py):"
git -C "$E" show --format= --unified=0 4f0b1248 -- serve/server.py | grep '^+' | grep -v '^+++' | sed 's|^|    |' | head -8
echo "  есть ли такая же строка в $UP:"
git -C "$E" grep -n -F -e 'stdout=subprocess.PIPE, stderr=self.log, text=True, encoding="utf-8", errors="replace"' "$UP" -- serve/server.py | sed 's|^|    |'

echo
echo "== B. b8d4b58d (страж qwen35moe без MTP-ключа) — их версия gguf_reader.hpp =="
git -C "$E" show --format= --unified=0 b8d4b58d -- include/strata/artifact/gguf_reader.hpp | grep -E '^[+-]' | grep -v '^\(---\|+++\)' | sed 's|^|    |' | head -14
echo "  diff HEAD vs $UP по этому файлу:"
git -C "$E" diff HEAD "$UP" -- include/strata/artifact/gguf_reader.hpp | head -20

echo
echo "== C. что у апстрима есть в q36_engine.cu, а у нас нет (94 строки) =="
git -C "$E" diff HEAD "$UP" -- src/qwen35/q36_engine.cu | grep '^+' | grep -v '^+++' | \
  sed 's|^+||' | grep -v '^[[:space:]]*$' | head -30

echo
echo "== D. реакция их движка на незнакомый аргумент (хвост парсера) =="
git -C "$E" show "$UP:src/qwen35/q36_engine.cu" 2>/dev/null > /tmp/up_engine.cu
wc -l < /tmp/up_engine.cu | sed 's|^|  строк в их движке: |'
grep -n 'for (size_t i = 2\|else if (a ==\|unknown\|return 2' /tmp/up_engine.cu | tail -14
echo "  наш хвост парсера:"
grep -n 'unknown\|неизвестн\|a == "--kv' "$E/src/qwen35/q36_engine.cu" | head -8

echo
echo "== E. их хост передаёт --vram-reserve-mib: есть ли у них движок, который его читает =="
git -C "$E" grep -l -F -e '--vram-reserve-mib' "$UP" | sed 's|^|    |' | head -12
rc=$?
echo "rc=$rc"
