#!/usr/bin/env bash
# Перед amend: переписываем ли мы запушенное? e47ce32cb обязан быть только локальным.
set -u
R='C:/Projects/Strata-3060Ti'
K="$R/llama-kit"
echo "HEAD = $(git -C "$K" log -1 --format='%h %ci %s')"
echo "=== ветки и их upstream ==="
git -C "$K" for-each-ref --format='%(refname:short) | upstream=%(upstream:short) | track=%(upstream:track)' \
  refs/heads/kit-all refs/heads/kit-all-sync refs/heads/master refs/heads/bench-3060ti
echo "=== дальние refs, содержащие e47ce32cb (пусто = не запушен) ==="
git -C "$K" branch -r --contains e47ce32cb 2>&1
echo "rc_contains=$?"
echo "=== теги-страховки ==="
git -C "$K" tag --list 'backup-kit*' --format='%(refname:short) %(objectname:short)'
