#!/usr/bin/env bash
# sync1623_delete_2026-11-16.sh — удаление по подтверждённому списку A + engine-kit-kitall.
# Порядок: снимок до -> удаление с individal-вердиктом по каждому объекту -> снимок после.
# Чужие research-ветки не трогаем (не подтверждены); llama-clean — по зонду живости дерева.
# Коды: 0 — все пункты удалены; 1 — часть пунктов не удалась (список печатается);
# 2 — префлайт не прошёл.
set -u
E=/c/Projects/Strata-3060Ti/engine
L=/c/Projects/Strata-3060Ti/llama.cpp
SES="/e/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-16_session"
FAIL=0
note() { echo "$@"; echo "$@" >> "$SES/sync1623-delete-log.txt"; }
snap() {
  note "--- $1 ---"
  df -h /c /e /f | tail -3 >> "$SES/sync1623-delete-log.txt"
  df -h /c /e /f | tail -3
}
: > "$SES/sync1623-delete-log.txt"
snap "снимок ДО"

say_ok() { note "УДАЛЕНО: $1"; }

# 1. prune мёртвых worktree-записей
n0=$(git -C $E worktree list | wc -l); m0=$(git -C $L worktree list | wc -l)
git -C $E worktree prune; rcE=$?
git -C $L worktree prune; rcL=$?
[ $rcE -eq 0 ] && [ $rcL -eq 0 ] && say_ok "worktree prune (engine rc=$rcE, llama rc=$rcL)" || { note "ПРОВАЛ: prune rc=$rcE/$rcL"; FAIL=1; }

# 2. ветки-предки
for b in all-build-2026-11-09 fa-q40 lazy-att pr-serve-3040; do
  git -C $E branch -d "$b" > /e/tmp/sync1623-br.out 2>&1; rc=$?
  [ $rc -eq 0 ] && say_ok "engine ветка $b" || { note "ПРОВАЛ: engine ветка $b rc=$rc: $(cat /e/tmp/sync1623-br.out)"; FAIL=1; }
done
git -C $L branch -d kit-all > /e/tmp/sync1623-br.out 2>&1; rc=$?
[ $rc -eq 0 ] && say_ok "llama ветка kit-all" || { note "ПРОВАЛ: llama ветка kit-all rc=$rc: $(cat /e/tmp/sync1623-br.out)"; FAIL=1; }

# 3. scratch-worktree через git worktree remove --force (реестр+дир)
remove_wt() { # $1=repo $2=path $3=label
  git -C "$1" worktree list --porcelain | grep -q "worktree $2" || { note "пропуск: $3 не в реестре"; return; }
  git -C "$1" worktree remove --force "$2" > /e/tmp/sync1623-wt.out 2>&1; rc=$?
  [ $rc -eq 0 ] && say_ok "$3" || { note "ПРОВАЛ: $3 rc=$rc: $(cat /e/tmp/sync1623-wt.out)"; FAIL=1; }
}
remove_wt $E "E:/tmp/sync1611-engine" "E:/tmp/sync1611-engine (139 МиБ)"
remove_wt $E "E:/tmp/verify-strata-pr" "E:/tmp/verify-strata-pr (103 МиБ)"
remove_wt $E "E:/tmp/pr-fa-mma" "E:/tmp/pr-fa-mma (103 МиБ)"
remove_wt $E "E:/tmp/engine-q4k-up" "E:/tmp/engine-q4k-up (685 МиБ)"
remove_wt $L "E:/tmp/verify-llama-pr" "E:/tmp/verify-llama-pr (2159 МиБ)"
remove_wt $L "E:/tmp/llama-main3" "E:/tmp/llama-main3 (186 МиБ)"
remove_wt $E "C:/Projects/Strata-3060Ti/engine-kit-kitall" "engine-kit-kitall (~3 ГиБ)"

# 3б. llama-clean — только если дерево живо ОТСТАЛО (живость меряем по самым свежим
# записям рабочего дерева, не по UI): newest mtime старше 24 ч -> удаление.
if [ -d /e/tmp/llama-clean ]; then
  new=$(find /e/tmp/llama-clean -type f -newermt '24 hours ago' 2>/dev/null | head -1); rc=$?
  if [ $rc -ne 0 ]; then note "ПРОВАЛ: зонд живости llama-clean (find rc=$rc — проверка не состоялась)"; FAIL=1;
  elif [ -n "$new" ]; then note "ПРОПУСК (сознательно): llama-clean живо (свежая запись: $new) — соседка держит, не удаляем";
  else remove_wt $L "E:/tmp/llama-clean" "E:/tmp/llama-clean (1049 МиБ, mtime > 24 ч)"; fi
else note "пропуск: E:/tmp/llama-clean уже нет"; fi

# 4. не-git мусор и прежние build-деревья C:
[ -e /c/Projects/Strata-3060Ti/dist-sync-llama ] && { rm -rf /c/Projects/Strata-3060Ti/dist-sync-llama; rc=$?; [ $rc -eq 0 ] && say_ok "dist-sync-llama (10 МиБ)" || { note "ПРОВАЛ: dist-sync-llama rc=$rc"; FAIL=1; }; } || note "пропуск: dist-sync-llama уже нет"
for d in "C:/Projects/Strata-3060Ti/engine/build-kit" "C:/Projects/Strata-3060Ti/engine/build"; do
  p=/c/Projects/Strata-3060Ti/engine/$(basename "$d")
  if [ -d "$p" ]; then
    rm -rf "$p"; rc=$?
    [ $rc -eq 0 ] && say_ok "$d (бывш. 1646/748 МиБ)" || { note "ПРОВАЛ: $d rc=$rc"; FAIL=1; }
  else note "пропуск: $d уже нет"; fi
done

# 5. контроль: ветки-предки исчезли, чужие НЕ тронуты
left=$(git -C $E branch --format='%(refname:short)' | grep -c -E '^(all-build-2026-11-09|fa-q40|lazy-att|pr-serve-3040)$')
[ "$left" -eq 0 ] && say_ok "инженерные ветки-предки: 0 в списке" || { note "ПРОВАЛ: осталось $left"; FAIL=1; }
keep=$(git -C $E branch --format='%(refname:short)' | grep -c -E '^(a-only|b2-a|c-only|decode-optim|gdn-step0|fa-mma|q8-kv|kit-all)$')
note "контроль чужого: research-ветки на месте ($keep из 8; kit-all engine сознательно сохранена)"
kl=$(git -C $L branch --format='%(refname:short)' | grep -c -E '^kit-all$')
[ "$kl" -eq 0 ] && say_ok "llama kit-all снята" || { note "ПРОВАЛ: llama kit-all жива"; FAIL=1; }

snap "снимок ПОСЛЕ"
if [ $FAIL -eq 0 ]; then note "ИТОГ: всё из подтверждённого списка удалено"; exit 0; fi
note "ИТОГ: есть ПРОВАЛы выше"; exit 1
