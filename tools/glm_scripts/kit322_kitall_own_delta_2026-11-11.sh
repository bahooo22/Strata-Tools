#!/usr/bin/env bash
# Что kit-all менял САМ относительно базы слияния, и жива ли эта правка в main.
#
# Прежняя проба сравнивала kit-all с main целиком и потому меряла отставание ветки от апстрима
# (299 «потерь» в tools/test_setup_* - это старые версии апстримных файлов, а не наши фиксы).
# Честный вопрос другой: относительно merge-base ветка изменила набор файлов A; main изменил набор
# B. Пересечение A и B - места настоящего двустороннего расхождения, и только там мерж, разрешившийся
# в дерево main, мог бы что-то украсть у ветки.
#
# Для каждого файла из A проверяю построчно: добавленные веткой относительно базы строки, которых
# нет в main. Найденные строки печатаются - их надо прочесть глазами, а не суммой.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
K='C:/Projects/Strata-3060Ti/engine-kit-kitall'
E='C:/Projects/Strata-3060Ti/engine'
BASE=7da004a9
LOG='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/kit322-kitall-own.log'
{
    echo "### собственная правка kit-all против базы $BASE  $(date -Is)"
    git -C "$K" diff --name-only "$BASE" kit-all | sed 's/^/  A /'
    echo "  |A|=$(git -C "$K" diff --name-only "$BASE" kit-all | wc -l | tr -d ' ')"
    echo "  |B (main против базы)|=$(git -C "$K" diff --name-only "$BASE" main | wc -l | tr -d ' ')"
    echo "--- пересечение A и B (места двустороннего расхождения)"
    comm -12 <(git -C "$K" diff --name-only "$BASE" kit-all | sort) \
             <(git -C "$K" diff --name-only "$BASE" main | sort) | tee /tmp/kitall_intersect.txt | sed 's/^/  /'
    echo "  |A n B|=$(wc -l < /tmp/kitall_intersect.txt | tr -d ' ')"
    echo "--- строки, добавленные веткой в этих файлах, которых нет в main"
    lost_total=0
    while IFS= read -r path; do
        [ -z "$path" ] && continue
        lost=0
        while IFS= read -r line; do
            t=$(printf '%s' "${line#+}" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')
            [ -z "$t" ] && continue
            if ! grep -qF -- "$t" "$E/$path" 2>/dev/null; then
                lost=$((lost+1)); [ "$lost" -le 6 ] && echo "    [$path] $t"
            fi
        done < <(git -C "$K" diff --unified=0 "$BASE" kit-all -- "$path" | grep '^+' | grep -v '^+++')
        echo "  $path: своих вставок ветки вне main = $lost"
        lost_total=$((lost_total+lost))
    done < /tmp/kitall_intersect.txt
    echo "--- ИТОГО: строк собственной правки kit-all, отсутствующих в main: $lost_total"
    echo "  вердикт: $([ "$lost_total" -eq 0 ] && echo 'мерж в дерево main ничего у ветки не забирает' || echo 'есть что разбирать глазами')"
    echo "--- файлы только ветки (A без B): их мерж не трогает конфликтом"
    comm -23 <(git -C "$K" diff --name-only "$BASE" kit-all | sort) \
             <(git -C "$K" diff --name-only "$BASE" main | sort) | sed 's/^/  /'
} 2>&1 | tee "$LOG"
echo "  лог=$LOG"
