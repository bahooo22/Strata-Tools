#!/bin/bash
# Тело верхнего коммита harness (эталон формата для этого репозитория).
set -u
cd /c/Projects/Strata-3060Ti/harness || exit 1
git log -1 --format=%B
echo "=== ПРЕДЫДУЩИЙ ==="
git log -2 --format=%B | sed -n '1,80p'
