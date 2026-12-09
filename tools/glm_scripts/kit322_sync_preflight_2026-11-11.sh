#!/usr/bin/env bash
# Префлайт синка под комплект: числа должны быть сняты СЕЙЧАС, а не по памяти прежнего замера.
# Апстримы двигаются в реальном времени (11.11: Strata дала +15 коммитов между двумя fetch'ами),
# поэтому мерж «по прежнему списку» закрыл бы не тот разрыв.
#
# Ничего не двигает: fetch + read-only разбор. Продвижение веток - отдельный прогон с
# backup-тегами, после того как здесь сойдутся числа и отсутствие конфликтов.
#
# Мержи меряются git merge-tree --write-tree (не трогает рабочее дерево и refs), покрытие -
# git cherry по patch-id (наличие коммита в ветке как предка ничего не доказывает).
#
# Коды: 0 - префлайт сошёлся, мержи законны; 1 - есть конфликты или грязные деревья;
# 2 - проверка не состоялась (fetch упал, ref не найден).
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1 LC_ALL=C

E='C:/Projects/Strata-3060Ti/engine'
EK='C:/Projects/Strata-3060Ti/engine-kit-kitall'
L='C:/Projects/Strata-3060Ti/llama.cpp'
LK='C:/Projects/Strata-3060Ti/llama-kit'
G='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
LOG="$G/kit322-sync-preflight.log"
: > "$LOG"
say() { echo "$@" | tee -a "$LOG"; }

FAIL=0
for d in "$E" "$EK" "$L" "$LK"; do
  [ -d "$d" ] || { say "ОТКАЗ: нет дерева $d"; exit 2; }
done

say "=== fetch (только чтение refs) ==="
git -C "$E" fetch --quiet upstream  || { say "ОТКАЗ: fetch upstream engine не прошёл"; exit 2; }
git -C "$L" fetch --quiet origin    || { say "ОТКАЗ: fetch origin llama не прошёл"; exit 2; }
say "  оба fetch rc=0"

say
say "=== чистота рабочих деревьев ==="
for pair in "engine-kit-kitall|$EK" "llama-kit|$LK" "engine|$E" "llama.cpp|$L"; do
  n=${pair%%|*}; d=${pair#*|}
  c=$(git -C "$d" status --porcelain | wc -l)
  say "  $n: $(git -C "$d" rev-parse --abbrev-ref HEAD), грязных путей $c"
  [ "$c" -eq 0 ] || { say "    ПРОВАЛ: $n не чистое - мерж задела бы незакоммиченное"; FAIL=1; }
done

say
say "=== Strata: main против upstream/main ==="
UP=$(git -C "$E" rev-parse --short upstream/main)
MAIN=$(git -C "$E" rev-parse --short main)
BEHIND=$(git -C "$E" rev-list --count main..upstream/main)
AHEAD=$(git -C "$E" rev-list --count upstream/main..main)
say "  upstream/main=$UP  main=$MAIN  вне main: $BEHIND  своих сверху: $AHEAD"
say "  merge-base: $(git -C "$E" merge-base main upstream/main | cut -c1-9)"
say "  затрагиваемые пересечением файлы:"
comm -12 <(git -C "$E" diff --name-only "$(git -C "$E" merge-base main upstream/main)" upstream/main | sort) \
         <(git -C "$E" diff --name-only "$(git -C "$E" merge-base main upstream/main)" main | sort) \
  | sed 's/^/    /' | tee -a "$LOG"
MT=$(git -C "$E" merge-tree --write-tree --name-only main upstream/main); rc=$?
say "  merge-tree rc=$rc"
[ "$rc" -eq 0 ] && say "  конфликтов нет" || { say "  ПРОВАЛ: конфликты:"; echo "$MT" | tail -n +2 | sed 's/^/    /' | tee -a "$LOG"; FAIL=1; }

say
say "=== llama: kit-all против origin/master ==="
OM=$(git -C "$L" rev-parse --short origin/master)
KA=$(git -C "$L" rev-parse --short kit-all)
KS=$(git -C "$L" rev-parse --short kit-all-sync)
BEHINDL=$(git -C "$L" rev-list --count kit-all..origin/master)
AHEADL=$(git -C "$L" rev-list --count origin/master..kit-all)
say "  origin/master=$OM  kit-all=$KA  kit-all-sync=$KS"
say "  вне kit-all: $BEHINDL  своих сверху: $AHEADL  merge-base: $(git -C "$L" merge-base kit-all origin/master | cut -c1-9)"
say "  kit-all-sync относительно kit-all: cherry = $(git -C "$L" cherry kit-all kit-all-sync | grep -c '^+' || true) коммита(ов) вне kit-all"
MT=$(git -C "$L" merge-tree --write-tree --name-only kit-all origin/master); rc=$?
say "  merge-tree rc=$rc"
[ "$rc" -eq 0 ] && say "  конфликтов нет" || { say "  ПРОВАЛ: конфликты:"; echo "$MT" | tail -n +2 | sed 's/^/    /' | tee -a "$LOG"; FAIL=1; }

say
say "=== Strata: kit-all против main (после мержа в main kit-all обязан догнать) ==="
BEHINDK=$(git -C "$E" rev-list --count kit-all..main)
say "  вне kit-all (по descendant-мерке): $BEHINDK"
say "  покрытие по patch-id (git cherry kit-all main): $(git -C "$E" cherry kit-all main | grep -c '^+' || true) коммита(ов)"

if [ "$FAIL" -eq 0 ]; then say "ПРЕФЛАЙТ ЗЕЛЁНЫЙ: мержи законны, конфликтов нет"; exit 0; fi
say "ПРЕФЛАЙТ КРАСНЫЙ (лог $LOG)"; exit 1
