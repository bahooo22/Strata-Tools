#!/usr/bin/env bash
# Мутационный контроль меры kit322_ci_workflow_check_2026-11-12.py.
#
# Зачем: зелёный снимок на настоящем файле ничего не доказывает сам по себе. Мера обязана
# падеть на посаженном дефекте (опечатка в имени CI-скрипта, некавыченное имя шага с
# двоеточием) и возвращать «проверка не состоялась» на пустом или отсутствующем входе.
#
# Контроли (ожидаем ровно эти коды возврата):
#   1 настоящий workflow            -> 0
#   2 опечатка в имени CI-скрипта   -> 1
#   3 name: с двоеточием без кавычек-> 1
#   4 файла нет                     -> 2
#   5 пустой файл                   -> 2
#
# Запуск: bash kit322_ci_workflow_selfcheck_2026-11-12.sh
set -uo pipefail

CHECK="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/kit322_ci_workflow_check_2026-11-12.py"
WF="C:/Projects/Strata-3060Ti/engine/.github/workflows/kit-build.yml"
TREE_S="strata=C:/Projects/Strata-3060Ti/engine"
TREE_L="llama=C:/Projects/Strata-3060Ti/llama-kit"
WORK="E:/tmp/kit322-wfcheck"

run() {
    python -X utf8 "$CHECK" --workflow "$1" --tree "$TREE_S" --tree "$TREE_L" >/dev/null 2>&1
    echo $?
}

ok=0; bad=0
expect() {  # expect <имя> <ждали rc> <файл>
    local rc
    rc="$(run "$3")"
    if [ "$rc" = "$2" ]; then ok=$((ok + 1)); echo "  ok   $1: rc=$rc"
    else bad=$((bad + 1)); echo "FAIL   $1: ждали rc=$2, получили rc=$rc"; fi
}

[ -f "$CHECK" ] || { echo "ОТКАЗ: нет меры $CHECK - контроль не состоялся"; exit 2; }
[ -f "$WF" ] || { echo "ОТКАЗ: нет эталонного workflow $WF - контроль не состоялся"; exit 2; }

mkdir -p "$WORK" || { echo "ОТКАЗ: не создан $WORK - контроль не состоялся"; exit 2; }
sed 's/build_kit\.ps1/build_kit_typo.ps1/g' "$WF" > "$WORK/mutation-path.yml"
sed 's/- name: Реестр маркеров и формат-гейт zip/- name: Реестр маркеров: формат-гейт zip/' \
    "$WF" > "$WORK/mutation-yaml.yml"
: > "$WORK/empty.yml"

for f in "$WORK/mutation-path.yml" "$WORK/mutation-yaml.yml" "$WORK/empty.yml"; do
    [ -s "$f" ] || [ "$f" = "$WORK/empty.yml" ] || {
        echo "ОТКАЗ: мутация не записана ($f) - контроль не состоялся"; exit 2; }
done
# контроль 3 обязан быть настоящей мутацией: если sed ничего не поменял, тест пустой
if cmp -s "$WF" "$WORK/mutation-yaml.yml"; then
    echo "ОТКАЗ: мутация YAML не изменила файл - контроль не состоялся"; exit 2
fi

expect "1 настоящий workflow"        0 "$WF"
expect "2 опечатка в имени скрипта"  1 "$WORK/mutation-path.yml"
expect "3 name без кавычек"          1 "$WORK/mutation-yaml.yml"
expect "4 файла нет"                 2 "$WORK/no-such-file.yml"
expect "5 пустой файл"               2 "$WORK/empty.yml"

echo "selfcheck workflow-меры: ok=$ok bad=$bad"
[ $((ok + bad)) -ge 5 ] || { echo "ОТКАЗ: контролей меньше 5 - мерка деградировала"; exit 2; }
[ "$bad" -eq 0 ] || exit 1
rm -rf "$WORK"
echo "WORKFLOW CHECK GATE OK"
