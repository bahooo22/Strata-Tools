#!/usr/bin/env bash
# kit483: пуш main в engine (свой форк) после зелёного префлайта kit465.
# Пуш держится ОТДЕЛЬНО от коммита. Гейт перед пушем: префлайт kit465 обязан дать rc=0,
# иначе пуш не делается. Коды возврата снимать без пайпа.
# Коды: 0 - пуш состоялся и origin/main == HEAD; 1 - префлайт не разрешил пуш;
#       2 - проверка не состоялась (нет репозитория, git-команда отказала).
set -u
REPO="C:/Projects/Strata-3060Ti/engine"
PREFLIGHT=E:/tmp/kit465_engine_push_preflight_2026-11-13.sh
OUT=E:/tmp/out_push483.txt

bash "$PREFLIGHT" > E:/tmp/out_preflight483.txt 2>&1
rc_pre=$?
tail -1 E:/tmp/out_preflight483.txt
if [ "$rc_pre" != "0" ]; then
  echo "ВЕРДИКТ: префлайт вернул rc=$rc_pre - пуш не делается"
  exit 1
fi

cd "$REPO" || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет дерева $REPO"; exit 2; }
head_sha=$(git rev-parse HEAD)
before=$(git rev-parse origin/main)
echo "до пуша: HEAD=$head_sha origin/main=$before"

git push origin main > "$OUT" 2>&1
rc_push=$?
echo "git push origin main: rc=$rc_push"
cat "$OUT"

after=$(git rev-parse origin/main)
echo "после пуша: origin/main=$after"
if [ "$after" != "$head_sha" ]; then
  echo "ВЕРДИКТ: пуш не принят - origin/main=$after вместо $head_sha (rc_push=$rc_push)"
  exit 1
fi
echo "ВЕРДИКТ: origin/main == HEAD ($head_sha)"
exit 0
