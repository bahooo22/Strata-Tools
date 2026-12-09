#!/usr/bin/env bash
# Где именно у kit-all есть строки, которых нет в main, и теряет ли их мерж.
#
# merge-tree --write-tree вернул дерево main. Значит автоматический мерж решает, что во всех этих
# местах kit-all не менял ничего относительно базы. Если это правда - мерж безопасен. Если нет,
# в ветке живёт фикс, который мерж молча сотрёт, и это надо увидеть ДО коммита, а не в гейте.
#
# Метод: для каждого пути, где insertions>0 в diff main->kit-all, взять сами строки и проверить
# грепом по рабочему дереву main: строки, отсутствующие в main, и есть потеря.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
K='C:/Projects/Strata-3060Ti/engine-kit-kitall'
E='C:/Projects/Strata-3060Ti/engine'
LOG='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/kit322-kitall-loss.log'
{
    echo "### потеря строк kit-all при мерже main  $(date -Is)"
    echo "--- пути, где kit-all содержит что-то сверх main"
    git -C "$K" diff --numstat main kit-all | awk '$1>0 {print}' | sed 's/^/  /'
    echo
    total_lost=0
    while read -r ins del path; do
        [ "$ins" = "0" ] && continue
        [ "$del" = "-" ] && continue
        # строки, добавленные в kit-all относительно main (то, что мерж обязан либо сохранить,
        # либо обоснованно решить, что этого не касался)
        lost=0
        while IFS= read -r line; do
            s=${line#+}
            t=$(printf '%s' "$s" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')
            [ -z "$t" ] && continue
            if ! grep -qF -- "$t" "$E/$path" 2>/dev/null; then
                lost=$((lost+1))
                if [ "$lost" -le 4 ]; then echo "    ПОТЕРЯ ($path): $t"; fi
            fi
        done < <(git -C "$K" diff --unified=0 main kit-all -- "$path" | grep '^+' | grep -v '^+++')
        echo "  $path: вставок=$ins вне main=$lost"
        total_lost=$((total_lost+lost))
    done < <(git -C "$K" diff --numstat main kit-all | awk '$1>0 {print $1, $2, $3}')
    echo "--- ИТОГО строк kit-all, которых нет в main: $total_lost"
    echo "  вердикт: $([ "$total_lost" -eq 0 ] && echo 'мерж ничего не теряет' || echo 'мерж теряет — разбираться до коммита')"
} 2>&1 | tee "$LOG"
echo "  лог=$LOG"
