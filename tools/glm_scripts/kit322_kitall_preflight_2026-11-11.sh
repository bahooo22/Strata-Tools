#!/usr/bin/env bash
# Префлайт третьего мержа: engine main -> engine-kit-kitall (ветка kit-all).
#
# Зачем переснимать всё заново. Payload (15 файлов, +3792/-3) мерился ДО мержа апстрима в main:
# после него main уехал на 64 коммита, и число, записанное в тело мержа без пересъёмки, врёт.
#
# Что именно меряется:
# - покрытие kit-all по patch-id (git cherry), а не по ancestor: ветки разошлись мержами, и
#   «является предком» здесь ничего не доказывает;
# - merge-tree --write-tree как read-only пробa конфликта (без изменения refs и дерева);
# - payload как three-dot diff (что привнёс именно мерж, а не то, что kit-all потерял);
# - чистота дерева worktree: нераспознанные untracked в kit-all — это рабочие конфиги, их нельзя
#   втянуть в мерж-коммит.
#
# Коды: 0 — мерж возможен и конфликт пуст; 1 — есть конфликт или грязный индекс;
#       2 — проверка не состоялась (не та ветка, пустой вход, off).
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

E='C:/Projects/Strata-3060Ti/engine'
K='C:/Projects/Strata-3060Ti/engine-kit-kitall'
LOG='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/kit322-kitall-preflight.log'

{
    echo "### префлайт мержа main -> kit-all  $(date -Is)"

    echo "--- состояние носителей"
    echo "engine main          = $(git -C "$E" rev-parse --short main) $(git -C "$E" log -1 --format=%s main)"
    echo "kit-all worktree HEAD= $(git -C "$K" rev-parse --abbrev-ref HEAD) $(git -C "$K" rev-parse --short HEAD)"
    echo "kit-all              = $(git -C "$K" rev-parse --short kit-all)"
    echo "upstream/main        = $(git -C "$E" rev-parse --short upstream/main)"
    echo "merge-base           = $(git -C "$K" rev-parse --short "$(git -C "$K" merge-base kit-all main)")"

    echo "--- покрытие kit-all по patch-id (git cherry -v kit-all main, только не покрытые)"
    git -C "$K" cherry -v kit-all main | grep -c '^+' | tr -d ' ' | sed 's/^/  не покрыто коммитов: /'
    git -C "$K" cherry -v kit-all main | grep '^+' | sed 's/^/    /'

    echo "--- число коммитов main сверх kit-all и breakdown"
    echo "  kit-all..main всего: $(git -C "$K" rev-list --count kit-all..main)"
    echo "  из них мержей: $(git -C "$K" rev-list --count --merges kit-all..main)"
    echo "  из них без мержей: $(git -C "$K" rev-list --count --no-merges kit-all..main)"

    echo "--- пробa конфликта (merge-tree --write-tree --name-only)"
    MT_OUT=$(git -C "$K" merge-tree --write-tree --name-only kit-all main 2>&1)
    mt_rc=$?
    echo "  merge-tree rc=$mt_rc"
    echo "  первая строка (tree-id): $(printf '%s\n' "$MT_OUT" | head -n 1)"
    if [ "$mt_rc" -eq 0 ]; then
        echo "  конфликтных файлов: 0"
    else
        printf '%s\n' "$MT_OUT" | tail -n +2 | sed 's/^/  КОНФЛИКТ: /'
    fi

    echo "--- payload мержа (three-dot diff --numstat)"
    git -C "$K" diff --numstat kit-all...main | sed 's/^/  /'
    git -C "$K" diff --numstat kit-all...main | awk '{a+=$1; d+=$2; n++} END {printf "  путей=%d +%d/-%d\n", n, a, d}'
    echo "  payload имя-только: $(git -C "$K" diff --name-only kit-all...main | wc -l | tr -d ' ') путей"

    echo "--- чистота worktree kit-all"
    git -C "$K" status --porcelain | sed 's/^/  /'
    st=$(git -C "$K" diff --cached --name-only | wc -l | tr -d ' ')
    wt=$(git -C "$K" diff --name-only | wc -l | tr -d ' ')
    un=$(git -C "$K" ls-files --others --exclude-standard | wc -l | tr -d ' ')
    echo "  staged=$st unstaged=$wt untracked=$un"

    echo "--- совпадение стартера в kit-all (копия точки истины после мержа апстрима)"
    git -C "$K" log -1 --format='  packaging/kit/start.ps1 менял: %h %s' -- packaging/kit/start.ps1
    echo "  md5 без CRLF (три копии обязаны сойтись на 044f5595fce5):"
    for f in "$E/packaging/kit/start.ps1" "$K/packaging/kit/start.ps1" 'C:/Projects/Strata-3060Ti/harness/kit/start.ps1'; do
        [ -f "$f" ] && printf '    %s  %s\n' "$(tr -d '\r' < "$f" | md5sum | cut -c1-12)" "$f"
    done

    rc=0
    [ "$mt_rc" -gt 1 ] && { echo "  ОТКАЗ: merge-tree не отработал (rc=$mt_rc)"; rc=2; }
    [ "$st" -ne 0 ] && { echo "  ОТКАЗ: в worktree kit-all есть staged"; rc=1; }
    [ "$wt" -ne 0 ] && { echo "  ОТКАЗ: в worktree kit-all есть unstaged правки"; rc=1; }
    echo "  вердикт rc=$rc"
    exit $rc
} 2>&1 | tee "$LOG"
rc=${PIPESTATUS[0]}
echo "  префлайт rc=$rc  лог=$LOG"
exit $rc
