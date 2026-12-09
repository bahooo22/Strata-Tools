#!/bin/bash
# Коммит правки profiles.md: leakcheck по телу последним гейтом, затем git commit -F,
# затем архивная копия msg-<hash>.txt.
H="C:/Projects/Strata-3060Ti/harness"
PY="C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe"
LK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
MSG="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/msg-profiles-q5-primary.txt"
cd "$H" || exit 1

echo "== leakcheck по телу коммита (последний гейт) =="
"$PY" -X utf8 "$LK" --prose "$MSG"
lcrk=$?
echo "leakcheck rc=$lcrk"
if [ "$lcrk" -ne 0 ]; then
  echo "КОММИТ НЕ СДЕЛАН: leakcheck не прошёл"
  exit 1
fi

echo
echo "== коммит =="
git commit -F "$MSG"
echo "commit rc=$?"

HASH=$(git rev-parse HEAD)
echo "hash=$HASH"
cp "$MSG" "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-08_session/msg-${HASH}.txt"
echo "cp rc=$?"

echo
echo "== numstat коммита =="
git show --numstat --format= HEAD
echo
echo "== состояние =="
git status -sb | head -6
