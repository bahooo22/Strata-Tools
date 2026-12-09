#!/bin/bash
# Съёмка состояния ветки engine перед коммитами A и B.
# Вызов: bash kit348_state_engine_2026-11-12.sh [work|index]
# work  — numstat рабочего дерева против HEAD (что планируем в A и B)
# index — numstat индекса против HEAD (после git add, цифры для тела)
set -u
REPO=/c/Projects/Strata-3060Ti/engine
MODE=${1:-work}

echo "== git-dir =="
git -C "$REPO" rev-parse --git-dir
echo "== branch/head =="
git -C "$REPO" rev-parse --abbrev-ref HEAD
git -C "$REPO" log -1 --format='%h %s'
echo "== ahead/behind =="
git -C "$REPO" status -sb | head -1

FILES=(packaging/kit/ci/build_kit.ps1 packaging/kit/README.ru.md packaging/kit/README.en.md \
       .github/workflows/kit-build.yml .github/workflows/kit-release.yml)

if [ "$MODE" = work ]; then
  echo "== numstat worktree vs HEAD =="
  git -C "$REPO" diff --numstat -- "${FILES[@]}"
  echo "== untracked (должно быть пусто) =="
  git -C "$REPO" ls-files --others --exclude-standard | head -20
else
  echo "== numstat index vs HEAD =="
  git -C "$REPO" diff --cached HEAD --numstat
  echo "== статус индекса (что реально в коммите) =="
  git -C "$REPO" diff --cached HEAD --name-status
fi
echo "== всего файлов в рабочем дифе =="
git -C "$REPO" diff --name-only | wc -l
