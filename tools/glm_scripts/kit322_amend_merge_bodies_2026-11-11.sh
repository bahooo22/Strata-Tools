#!/usr/bin/env bash
# Пересборка тел двух мерж-коммитов синка (llama kit-all-sync, engine main).
#
# Почему amend, а не новый коммит. Числа «наших сверху» в телах были сняты ДО мержа: мерж-коммит
# сам входит в это число (llama 11 -> 12, engine 77 -> 78), а dbb2d168c..main после мержа даёт 142,
# не 77. Тело, описывающее мерж, обязано содержать числа, измеренные после него.
#
# Что доказывает скрипт, кроме «сообщение заменено»:
# - индекс пуст (иначе amend утащил бы чужую staged-работу в общий дерево-коммит);
# - вершина — ровно мерж с двумя родителями, иначе правим не то;
# - дерево после amend байт-в-байт то же: сравниваются tree-объекты и печатается пустой diff.
# Это и есть доказательство нейтральности из ритуала: изменилось только сообщение.
#
# Коды: 0 — оба тела применены, нейтральность доказана, скан тела чистый;
#       2 — префлайт не прошёл (грязный индекс, не та вершина, не тот прогон);
#       иначе — код git/python.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

LEAK='E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py'
SESS='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'

rc_all=0

apply_one() { # $1=worktree $2=ожидаемая ветка $3=файл тела $4=доп.ветка для branch -f (пусто = не надо)
    local WT="$1" BR="$2" BODY="$3" SYNC="$4"

    echo "=== $BR в $WT"
    local head_branch
    head_branch=$(git -C "$WT" rev-parse --abbrev-ref HEAD)
    if [ "$head_branch" != "$BR" ]; then
        echo "  ОТКАЗ: HEAD в $BR лежит на «$head_branch»"
        return 2
    fi

    echo "  git status --short:"
    git -C "$WT" status --short | sed 's/^/    /'

    local staged
    staged=$(git -C "$WT" diff --cached --name-only | wc -l | tr -d ' ')
    echo "  staged=$staged"
    if [ "$staged" -ne 0 ]; then
        echo "  ОТКАЗ: в индексе $staged файлов — amend взял бы их в чужое дерево"
        return 2
    fi

    local nparents
    nparents=$(git -C "$WT" log -1 --format='%P' | wc -w | tr -d ' ')
    echo "  родителей у вершины: $nparents"
    if [ "$nparents" -ne 2 ]; then
        echo "  ОТКАЗ: вершина не мерж (родителей $nparents)"
        return 2
    fi

    if [ ! -s "$BODY" ]; then
        echo "  ОТКАЗ: тело $BODY отсутствует или пустое"
        return 2
    fi
    echo "  тело: $BODY ($(wc -c < "$BODY" | tr -d ' ') байт)"

    local OLD NEW
    OLD=$(git -C "$WT" rev-parse HEAD)
    echo "  old=$OLD $(git -C "$WT" log -1 --format='%s')"

    git -C "$WT" commit --amend -F "$BODY" 2>&1 | sed 's/^/    /'
    local rc=${PIPESTATUS[0]}
    echo "  amend rc=$rc"
    if [ "$rc" -ne 0 ]; then
        echo "  ОТКАЗ: amend не выполнен; вершина осталась $OLD"
        return "$rc"
    fi

    NEW=$(git -C "$WT" rev-parse HEAD)
    echo "  new=$NEW $(git -C "$WT" log -1 --format='%s')"

    local t_old t_new
    t_old=$(git -C "$WT" rev-parse "$OLD^{tree}")
    t_new=$(git -C "$WT" rev-parse "$NEW^{tree}")
    echo "  tree old=$t_old"
    echo "  tree new=$t_new"
    if [ "$t_old" != "$t_new" ]; then
        echo "  ОТКАЗ: дерево изменилось — правка не нейтральна"
        return 2
    fi
    local dv
    dv=$(git -C "$WT" diff "$OLD" "$NEW" --stat)
    if [ -n "$dv" ]; then
        echo "  ОТКАЗ: git diff old new непустой: $dv"
        return 2
    fi
    echo "  НЕЙТРАЛЬНОСТЬ ДОКАЗАНА: дерево то же, diff old new пуст"

    local np
    np=$(git -C "$WT" log -1 --format='%P' | wc -w | tr -d ' ')
    if [ "$np" -ne 2 ]; then
        echo "  ОТКАЗ: после amend родителей $np — мерж превратился в обычный коммит"
        return 2
    fi

    if [ -n "$SYNC" ]; then
        git -C "$WT" branch -f kit-all kit-all-sync
        local rc2=${PIPESTATUS[0]}
        echo "  branch -f kit-all rc=$rc2"
        if [ "$rc2" -ne 0 ]; then return "$rc2"; fi
        echo "  kit-all       = $(git -C "$WT" rev-parse --short kit-all)"
        echo "  kit-all-sync  = $(git -C "$WT" rev-parse --short kit-all-sync)"
    fi

    # Тело коммита — поверхность, невидимая ни в одном diff: скан по факту из git, а не по исходнику.
    local DUMP="$SESS/body-$(basename "$WT")-$BR.txt"
    git -C "$WT" log -1 --format=%B > "$DUMP"
    local bytes
    bytes=$(wc -c < "$DUMP" | tr -d ' ')
    echo "  тело из git: $DUMP ($bytes байт)"
    python -X utf8 "$LEAK" --prose "$DUMP" 2>&1 | tail -n 3 | sed 's/^/    /'
    local lrc=${PIPESTATUS[0]}
    echo "  leakcheck rc=$lrc"
    if [ "$lrc" -ne 0 ]; then
        echo "  ОТКАЗ: протечка в теле коммита (rc=$lrc)"
        return 2
    fi

    local SHORT
    SHORT=$(git -C "$WT" rev-parse --short HEAD)
    cp "$BODY" "$SESS/msg-$SHORT.txt"
    echo "  msg-$SHORT.txt: $([ -s "$SESS/msg-$SHORT.txt" ] && echo ok || echo ОТСУТСТВУЕТ)"
    return 0
}

apply_one 'C:/Projects/Strata-3060Ti/llama-kit' kit-all-sync \
    "$SESS/MSG-llama-kitsync.txt" yes
rc=$?
echo "llama rc=$rc"
[ "$rc" -ne 0 ] && rc_all=$rc

apply_one 'C:/Projects/Strata-3060Ti/engine' main \
    "$SESS/MSG-engine-mainsync.txt" ''
rc=$?
echo "engine rc=$rc"
[ "$rc" -ne 0 ] && rc_all=$rc

echo "СВОДКА refs после правки сообщений:"
git -C 'C:/Projects/Strata-3060Ti/llama-kit' log -1 --format='  llama kit-all-sync %h %p %s'
git -C 'C:/Projects/Strata-3060Ti/llama-kit' log -1 --format='  llama HEAD         %h %p %s' --decorate=short
echo "  kit-all -> $(git -C 'C:/Projects/Strata-3060Ti/llama-kit' rev-parse --short kit-all)"
git -C 'C:/Projects/Strata-3060Ti/engine' log -1 --format='  engine main        %h %p %s'
echo "  backup-main      -> $(git -C 'C:/Projects/Strata-3060Ti/engine' rev-parse --short backup-main-20261111-191159 2>/dev/null || echo НЕТ)"
echo "  backup-kitall    -> $(git -C 'C:/Projects/Strata-3060Ti/llama-kit' rev-parse --short backup-kitall-20261111-191159 2>/dev/null || echo НЕТ)"
echo "  backup-kitall-sync -> $(git -C 'C:/Projects/Strata-3060Ti/llama-kit' rev-parse --short backup-kitall-sync-20261111-191159 2>/dev/null || echo НЕТ)"

echo "probe rc=$rc_all"
exit $rc_all
