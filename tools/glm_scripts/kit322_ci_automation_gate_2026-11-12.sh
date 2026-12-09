#!/bin/bash
# Пересъём приёмки автоматики после точечных правок: workflow-мера по трём файлам и двум деревьям
# плюс мутационный контроль самой меры. Ничего не меняет в репозиториях.
# Коды: 0 - обе меры зелёные, иначе - код упавшей меры.

set -u
GLM=/e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts
E=/c/Projects/Strata-3060Ti/engine
L=/c/Projects/Strata-3060Ti/llama-kit

python -X utf8 "$GLM/kit322_ci_workflow_check_2026-11-12.py" \
    --workflow "$E/.github/workflows/kit-build.yml" \
    --workflow "$E/.github/workflows/kit-release.yml" \
    --workflow "$L/.github/workflows/kit-build-cuda.yml" \
    --tree "strata=$E" --tree "llama=$L"
rc1=$?
echo "rc(workflow-check)=$rc1"
[ $rc1 -eq 0 ] || exit $rc1

bash "$GLM/kit322_ci_workflow_selfcheck_2026-11-12.sh"
rc2=$?
echo "rc(workflow-selfcheck)=$rc2"
[ $rc2 -eq 0 ] || exit $rc2
echo "AUTOMATION GATE OK"
exit 0
