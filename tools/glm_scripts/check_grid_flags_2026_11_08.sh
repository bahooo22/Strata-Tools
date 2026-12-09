#!/bin/bash
# Как grid_run.py / llama_grid.py собирают строку llama-server: что попадает в -b и -ub.
S="C:/Projects/Strata-3060Ti/harness/scripts"
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"

echo "== grid_run.py: флаги сервера =="
grep -n '"-b"\|"-ub"\|-b \|-ub \|batch\|ubatch' "$S/grid_run.py" | head -25
echo "rc=$?"

echo
echo "== llama_grid.py: как вызывает grid_run (контекст строк 60-90) =="
sed -n '55,90p' "$G/llama_grid.py"

echo
echo "== кто такие -b в 07.11: ищем запуск Q5 80k/128k 07.11 в скриптах glm =="
grep -rln "llama-heretic-80k.log\|llama-heretic-128k.log" "$G" "$S" 2>/dev/null | head -10
