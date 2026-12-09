#!/bin/bash
# Проверка: мой MSG удалён (чужие не трогаю) и свободен ли GPU для очереди этапов 2-5.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
H="C:/Projects/Strata-3060Ti/harness"

echo "===== мои MSG-файлы (ожидаю 0) ====="
ls "$H/.git/" | grep -c "MSG_profiles-mtp-attr" || true
echo "чужих MSG в .git: $(ls "$H/.git/" | grep -c '^MSG_')"

echo
echo "===== процессы, держящие GPU ====="
tasklist //FI "IMAGENAME eq llama-server.exe" 2>&1 | sed -n '1,8p'
tasklist //FI "IMAGENAME eq strata-q36.exe" 2>&1 | sed -n '1,8p'
tasklist //FI "IMAGENAME eq python.exe" 2>&1 | sed -n '1,10p'

echo
echo "===== состояние видеопамяти ====="
nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader 2>&1 | head -3
