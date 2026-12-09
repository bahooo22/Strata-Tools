#!/bin/bash
# Устанавливаем, что реально подавалось в llama-server в 07.11 против 08.11:
# grid_run.py (--batch/--ub), live_llama_128k.py, каталоги сессий glm.
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
S="C:/Projects/Strata-3060Ti/harness/scripts"

echo "== grid_run.py: аргументы и строка сервера =="
grep -n "add_argument\|\"-b\"\|\"-ub\"\|n-cpu-moe\|cmd = \|SERVER" "$S/grid_run.py" | head -30

echo
echo "== live_llama_128k.py: строка сервера целиком (70-80) =="
sed -n '68,82p' "$G/scripts/live_llama_128k.py"

echo
echo "== каталоги сессий glm =="
ls -d "$G"/2026-11-*_session 2>/dev/null
echo "rc=$?"

echo
echo "== jsonl с тегами 07.11 Q5 (поиск по всем сессиям) =="
grep -rl "llmfan-q5\|heretic-80k\|heretic-128k" "$G"/2026-11-*_session/*.jsonl 2>/dev/null | head
echo "rc=$?"
