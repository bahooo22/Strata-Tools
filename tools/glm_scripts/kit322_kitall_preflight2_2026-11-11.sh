#!/usr/bin/env bash
# Дополнение к префлайту: чем kit-all отличается от main СОДЕРЖИМОМ, а не историей.
#
# Зачем. merge-tree --write-tree предсказал деревом результата b7dfd7d3 — это дерево main. Если
# совпадает, мерж несёт в kit-all ровно содержимое main и ничего своего не теряет: тогда в теле
# мержа нельзя писать про «сохранение ветки», а гейт покрытия после мержа обязан дать 0 непокрытых.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
K='C:/Projects/Strata-3060Ti/engine-kit-kitall'
E='C:/Projects/Strata-3060Ti/engine'
LOG='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/kit322-kitall-preflight2.log'
{
    echo "### содержательный зазор main <-> kit-all  $(date -Is)"
    echo "  tree main   = $(git -C "$E" rev-parse 'main^{tree}')"
    echo "  tree kit-all= $(git -C "$K" rev-parse 'kit-all^{tree}')"
    echo "--- коммиты kit-all сверх main (что ветка держит своего)"
    echo "  main..kit-all = $(git -C "$K" rev-list --count main..kit-all)"
    git -C "$K" log --oneline main..kit-all | head -n 25 | sed 's/^/    /'
    echo "  из них мержей: $(git -C "$K" rev-list --count --merges main..kit-all)"
    echo "  из них без мержей: $(git -C "$K" rev-list --count --no-merges main..kit-all)"
    echo "--- diff содержимого (two-dot, main -> kit-all)"
    git -C "$K" diff --stat main kit-all | tail -n 3 | sed 's/^/  /'
    echo "  путей: $(git -C "$K" diff --name-only main kit-all | wc -l | tr -d ' ')"
    git -C "$K" diff --name-only main kit-all | head -n 20 | sed 's/^/    /'
    echo "--- есть ли в kit-all пути, которых нет в main (наш комплект, configs)"
    git -C "$K" ls-tree -r --name-only kit-all | grep -E '^(packaging/kit|config/strata-kitall)' | sed 's/^/  kit-all: /' | head -n 10
    echo "  в main:"
    git -C "$E" ls-tree -r --name-only main | grep -E '^(packaging/kit|config/strata-kitall)' | sed 's/^/    /' | head -n 10
    echo "--- кто есть в kit-all из наших серий (patch-id против main)"
    echo "  cherry kit-all main (непокрыто): $(git -C "$K" cherry -v kit-all main | grep -c '^+')"
    echo "  cherry main kit-all (непокрыто): $(git -C "$K" cherry -v main kit-all | grep -c '^+')"
    git -C "$K" cherry -v main kit-all | grep '^+' | head -n 12 | sed 's/^/    /'
} 2>&1 | tee "$LOG"
echo "  лог=$LOG"
