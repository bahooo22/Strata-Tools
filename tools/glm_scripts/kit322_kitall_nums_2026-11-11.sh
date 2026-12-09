#!/usr/bin/env bash
# Добор цифр для тела мержа main -> kit-all (то, что ещё не снято).
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
K='C:/Projects/Strata-3060Ti/engine-kit-kitall'
E='C:/Projects/Strata-3060Ti/engine'
LOG='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/kit322-kitall-nums.log'
{
    echo "### добор цифр  $(date -Is)"
    echo "  packaging/kit в main: $(git -C "$E" ls-tree -r --name-only main | grep -c '^packaging/kit/')"
    echo "  packaging/kit в kit-all: $(git -C "$K" ls-tree -r --name-only kit-all | grep -c '^packaging/kit/')"
    echo "  config/strata-kitall в main: $(git -C "$E" ls-tree -r --name-only main | grep -c '^config/strata-kitall')"
    echo "  config/strata-kitall в kit-all: $(git -C "$K" ls-tree -r --name-only kit-all | grep -c '^config/strata-kitall')"
    echo "--- разбивка payload (three-dot diff main...kit-all по статусам)"
    for s in A M D R; do
        echo "  $s: $(git -C "$K" diff --name-status --find-renames 'main...kit-all' 2>/dev/null | grep -c "^$s")"
    done
    echo "  (three-dot от kit-all: что мерж принёс бы из main)"
    git -C "$K" diff --name-status main...main >/dev/null 2>&1
    echo "  путей payload: $(git -C "$K" diff --name-only kit-all...main | wc -l | tr -d ' ')"
    echo "  добавлено путей (есть в main, нет в kit-all): $(comm -13 <(git -C "$K" ls-tree -r --name-only kit-all | sort) <(git -C "$E" ls-tree -r --name-only main | sort) | wc -l | tr -d ' ')"
    echo "  удалено путей (есть в kit-all, нет в main): $(comm -23 <(git -C "$K" ls-tree -r --name-only kit-all | sort) <(git -C "$E" ls-tree -r --name-only main | sort) | wc -l | tr -d ' ')"
    echo "--- группы payload по верхним каталогам"
    git -C "$K" diff --name-only kit-all...main | awk -F/ '{print $1}' | sort | uniq -c | sort -rn | sed 's/^/  /'
    echo "--- тестовые пути в payload"
    echo "  tests/: $(git -C "$K" diff --name-only kit-all...main | grep -c '^tests/')"
    echo "  tools/: $(git -C "$K" diff --name-only kit-all...main | grep -c '^tools/')"
    echo "  src/:   $(git -C "$K" diff --name-only kit-all...main | grep -c '^src/')"
    echo "  docs/:  $(git -C "$K" diff --name-only kit-all...main | grep -c '^docs/')"
    echo "  README*: $(git -C "$K" diff --name-only kit-all...main | grep -c '^README')"
    echo "  CMakeLists.txt: $(git -C "$K" diff --name-only kit-all...main | grep -c '^CMakeLists.txt')"
    echo "--- собственные правки ветки (для формулировки в теле)"
    git -C "$K" diff --numstat 7da004a9 kit-all | sed 's/^/  /'
    echo "--- проверка, что main содержит наш фикс стартера и после мержа копия совпадёт"
    echo "  harness md5   = $(tr -d '\r' < "$E/../harness/kit/start.ps1" | md5sum | cut -c1-12)"
    echo "  main md5      = $(tr -d '\r' < "$E/packaging/kit/start.ps1" | md5sum | cut -c1-12)"
    echo "  llama md5     = $(tr -d '\r' < 'C:/Projects/Strata-3060Ti/llama.cpp/bench-3060ti/kit/start.ps1' | md5sum | cut -c1-12)"
    echo "--- состояние worktree kit-all перед мержем"
    git -C "$K" status --porcelain | sed 's/^/  /'
    echo "  staged=$(git -C "$K" diff --cached --name-only | wc -l | tr -d ' ') untracked=$(git -C "$K" ls-files --others --exclude-standard | wc -l | tr -d ' ')"
    echo "  HEAD=$(git -C "$K" rev-parse --abbrev-ref HEAD) $(git -C "$K" rev-parse --short HEAD)"
} 2>&1 | tee "$LOG"
echo "  лог=$LOG"
