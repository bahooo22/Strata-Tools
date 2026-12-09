#!/bin/bash
# Контроли мерки kit_release_asset_gate: четыре входа с заранее известным кодом возврата.
# Без них зелёный прогон ничего не значит: парсер центрального каталога мог «увидеть»
# записи в любом файле.
set -u
W=/e/tmp/kitzipctl
M="python -X utf8 /e/tmp/kit_release_asset_gate_2026-11-13.py"
rm -rf "$W"; mkdir -p "$W/src/bin" "$W/src/kit"
for f in START.bat build-measure.json elf-proof.json runtime-deps.json \
         bin/strata-q36.exe bin/strata.exe bin/strata_kq.dll bin/ggml-cuda.dll bin/llama-server.exe \
         kit/classify.py kit/detect.py kit/recommend.py; do printf 'x\n' > "$W/src/$f"; done
for i in $(seq 1 9); do printf 'p\n' > "$W/src/kit/pad$i.py"; done
( cd "$W/src" && /c/Windows/System32/tar.exe -a -c -f "$W/real.zip" START.bat bin kit build-measure.json elf-proof.json runtime-deps.json ) >/dev/null 2>&1
( cd "$W/src" && tar cf "$W/fake.zip" . ) >/dev/null 2>&1
head -c 2000 "$W/real.zip" > "$W/trunc.zip"
: > "$W/empty.zip"
ok=0; bad=0
chk() { if [ "$2" = "$3" ]; then ok=$((ok+1)); echo "  ok   $1 (rc=$3)"; else bad=$((bad+1)); echo "FAIL   $1: ждали rc=$2, получили rc=$3"; fi; }
$M --file "$W/real.zip"  >/dev/null 2>&1; chk "настоящий zip принят"            0 $?
$M --file "$W/fake.zip"  >/dev/null 2>&1; chk "tar-под-.zip отклонён по сигнатуре" 1 $?
$M --file "$W/trunc.zip" >/dev/null 2>&1; chk "обрезанный хвост отклонён"        1 $?
$M --file "$W/empty.zip" >/dev/null 2>&1; chk "пустой вход - не состоялось"      2 $?
$M --file "$W/nope.zip"  >/dev/null 2>&1; chk "нет такого файла - не состоялось" 2 $?
$M --file /e/tmp/kit_release_asset_gate_2026-11-13.py >/dev/null 2>&1; chk "не-zip файл отклонён" 1 $?
echo "контроль мерки: ok=$ok bad=$bad"
[ $((ok+bad)) -ge 6 ] || { echo "ОТКАЗ: контролей меньше 6 - мерка деградировала"; exit 2; }
[ "$bad" -eq 0 ] || exit 1
