#!/usr/bin/env bash
# Точный numstat правок рабочего дерева fa-q40 против 9ecacd60 (только чтение git).
set -u
cd /e/tmp/fa-q40 || exit 1
echo "=== numstat (insertions deletions file)"
git diff --numstat 9ecacd60 -- src/qwen35/q36_engine.cu src/qwen35/q36_fa.cuh
echo "=== shortstat"
git diff --shortstat 9ecacd60
echo "=== porcelain"
git status --porcelain
