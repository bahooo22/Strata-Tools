#!/bin/bash
# Инвентарь llama-kit перед коммитом C: git-объект (репа или worktree), ветка, HEAD, грязь,
# diff workflow и список ci-скриптов, которые могут нести ту же метрику холодности.
# Вызов: bash kit348_state_llamakit_2026-11-12.sh
set -u
REPO=/c/Projects/Strata-3060Ti/llama-kit

echo "== git-dir =="
git -C "$REPO" rev-parse --git-dir
echo "== ветка и HEAD =="
git -C "$REPO" rev-parse --abbrev-ref HEAD
git -C "$REPO" log -1 --format='%h %s'
echo "== upstream =="
git -C "$REPO" status -sb | head -1
echo "== numstat рабочего дерева =="
git -C "$REPO" diff --numstat
echo "== имя изменённого файла =="
git -C "$REPO" diff --name-only
echo "== ci-скрипты в дереве =="
git -C "$REPO" ls-files 'packaging/kit/ci/*' '.github/workflows/*'
