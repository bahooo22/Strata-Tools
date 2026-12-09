#!/usr/bin/env bash
# Аудит чистоты резолва на финальном дереве: пункты шага 2 плана, которые
# держатся на коде, а не на каталогах. Только меряет, ничего не правит.
set -u
REPO="E:/eXample/Documents/Source/Github/Fork/github_desktop_bahooo"
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session"
LOG="$S/measure_final_series_1126b2tip6.txt"
cd "$REPO" || exit 3

Q=$(printf '\047')          # одинарная кавычка, чтобы не ломать оболочку
ANCHOR="t($Q"

{
  echo "### аудит резолва $(date -Iseconds) на HEAD $(git rev-parse --short HEAD) ###"

  echo '--- снятые always-true флаги (ожидаем 0 файлов) ---'
  for f in enableCustomIntegration enableFormattingPreferences enableHooksEnvironment \
           enableNewStatsEndpoint enableResizingToolbarButtons enableWorktreeSupport; do
    printf '%-32s %s\n' "$f" "$(git grep -l "$f" -- app/src app/test script 2>/dev/null | wc -l)"
  done

  echo '--- живые флаги (sanity, ожидаем >0) ---'
  for f in enableDevelopmentFeatures enableFocusTrap enableHooksByDefault \
           enablePullRequestQuickView; do
    printf '%-32s %s\n' "$f" "$(git grep -l "$f" -- app/src app/test script 2>/dev/null | wc -l)"
  done

  echo '--- корневой package.json: heap limit и форковые скрипты ---'
  grep -n 'max_old_space_size' package.json | head -2
  for s in release-build-info l10n:menu l10n:scaffold l10n:parity l10n:audit \
           l10n:upstream l10n:bundles l10n:untranslated; do
    printf '%-22s %s\n' "$s" "$(grep -c "\"$s\"" package.json)"
  done

  echo '--- app-store.ts: якоря и форковые фичи ---'
  echo "вызовов $ANCHOR : $(grep -o "$ANCHOR" app/src/lib/stores/app-store.ts | wc -l)"
  for m in noteExternalCheck fork-changelog releaseNotes.fork; do
    printf '%-22s %s\n' "$m" "$(grep -c "$m" app/src/lib/stores/app-store.ts)"
  done

  echo '--- checkout.ts: end-of-options и три якоря ---'
  echo "--end-of-options: $(grep -c -- '--end-of-options' app/src/lib/git/checkout.ts)"
  echo "вызовов $ANCHOR : $(grep -o "$ANCHOR" app/src/lib/git/checkout.ts | wc -l)"
  grep -n 'checkingOutBranch\|switchingToBranch\|checkingOutCommit' app/src/lib/git/checkout.ts | head -4

  echo '--- clone.ts: якорь и импорт ---'
  echo "cloningRepository.cloningInto: $(grep -c 'cloningRepository.cloningInto' app/src/lib/git/clone.ts)"
  grep -n 'l10n' app/src/lib/git/clone.ts | head -3

  echo '--- trampoline: что апстрим снял по границе доверия SSH ---'
  git diff --numstat 7d306ba78c 15cb66e584 -- app/src/lib/trampoline/trampoline-askpass-handler.ts
  grep -n 'HostKey\|hostkey\|github.com\|StrictHostKeyChecking' \
    app/src/lib/trampoline/trampoline-askpass-handler.ts | head -8

  echo '--- состояние дерева ---'
  echo "porcelain=$(git status --porcelain | wc -l)"
} >> "$LOG" 2>&1
tail -60 "$LOG"
