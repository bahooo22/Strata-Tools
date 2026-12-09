#!/usr/bin/env bash
# Артефакт RU+EN по коммиту engine, затем коммит двух копий описания в llama.cpp по тому же
# ритуалу: numstat до add, скан тела последним вызовом перед commit -F, перечитка тела после.
set -u
E="C:/Projects/Strata-3060Ti/engine"
L="C:/Projects/Strata-3060Ti/llama.cpp"
SESS="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-13_session"
MSG_L="$L/.git/MSG_kit459_run12_weight"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"

echo "=== 1. артефакт msg-<hash>.txt по коммиту engine ==="
SHORT_E=$(git -C "$E" rev-parse --short HEAD)
echo "engine HEAD=$SHORT_E"
cp "$E/.git/MSG_kit458_run12_docs" "$SESS/msg-$SHORT_E.txt" || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: артефакт не записан"; exit 2; }
echo "артефакт: msg-$SHORT_E.txt байт=$(wc -c <"$SESS/msg-$SHORT_E.txt")"

echo
echo "=== 2. llama.cpp: что в дереве ==="
git -C "$L" status --short

echo
echo "=== 3. llama.cpp: numstat до add ==="
git -C "$L" diff --numstat -- bench-3060ti/kit/README.ru.md bench-3060ti/kit/README.en.md 2>/dev/null | grep -v '^warning'

echo
echo "=== 4. llama.cpp: скан тела (последний вызов перед коммитом) ==="
if [ ! -f "$MSG_L" ]; then echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет тела $MSG_L"; exit 2; fi
echo "вход: $MSG_L байт=$(wc -c <"$MSG_L") строк=$(wc -l <"$MSG_L")"
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose "$MSG_L"
rc_leak=$?
echo "rc(leakcheck тела)=$rc_leak"
case $rc_leak in
  0) ;;
  1) echo "ОСТАНОВЛЕНО: в теле находки"; exit 1 ;;
  *) echo "ОСТАНОВЛЕНО: проверка не состоялась (rc=$rc_leak)"; exit 2 ;;
esac

echo
echo "=== 5. llama.cpp: add, индекс, коммит ==="
git -C "$L" add -- bench-3060ti/kit/README.ru.md bench-3060ti/kit/README.en.md || { echo "ОСТАНОВЛЕНО: add не прошёл"; exit 2; }
git -C "$L" status --short
git -C "$L" commit -F "$MSG_L"
rc_commit=$?
echo "rc(commit)=$rc_commit"
[ "$rc_commit" -ne 0 ] && exit 1

echo
echo "=== 6. llama.cpp: numstat снятого коммита и перечитка тела ==="
git -C "$L" show --numstat --format="%h %s" HEAD | grep -v '^warning'
git -C "$L" log -1 --format=%B >/tmp/kit460_body_llama.txt
echo "вход: /tmp/kit460_body_llama.txt байт=$(wc -c </tmp/kit460_body_llama.txt)"
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose /tmp/kit460_body_llama.txt
echo "rc(leakcheck после коммита llama)=$?"

echo
echo "=== 7. артефакт msg-<hash>.txt по коммиту llama.cpp ==="
SHORT_L=$(git -C "$L" rev-parse --short HEAD)
cp "$MSG_L" "$SESS/msg-$SHORT_L.txt" || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: артефакт llama не записан"; exit 2; }
echo "артефакт: msg-$SHORT_L.txt байт=$(wc -c <"$SESS/msg-$SHORT_L.txt")"

echo
echo "=== 8. незакоммиченное в обоих репозиториях ==="
echo "-- engine:"; git -C "$E" status --short
echo "-- llama.cpp:"; git -C "$L" status --short
echo
echo "ВЕРДИКТ: коммиты engine=$SHORT_E llama=$SHORT_L"
