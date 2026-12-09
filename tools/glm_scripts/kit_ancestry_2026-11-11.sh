#!/usr/bin/env bash
# Часть 4.1: «точка истины» строится по факту предковости, а не по закрытым задачам.
# Для каждого набора печатает: покрыт ли он main целиком, сколько коммитов вне main,
# и сколько из них patch-id-не-покрыты (git cherry: «+» = содержимого в main нет).
set -u
ENGINE=${1:-C:/Projects/Strata-3060Ti/engine}
cd "$ENGINE" || exit 2

SETS="fa-mma super-chunk pr-fa-mma pr-super-chunk q4k-down-experts q4k-down-experts-upstream
gdn-step0 q36-oom-diagnostics pr-serve-oom-mib pr-serve-3040 all-build-2026-11-09
fa-q40 lazy-att start-failure-hints"

printf '%-28s %-10s %-11s %-10s %-12s %s\n' НАБОР ВНЕ_MAIN PATCH_ВНЕ MAIN_ПРЕДОК ДАТА_БАЗЫ ТИП
for b in $SETS; do
  git rev-parse --verify -q "$b" >/dev/null || { printf '%-28s %s\n' "$b" "НЕТ_ТАКОЙ_ВЕТКИ"; continue; }
  tip=$(git rev-parse --short "$b")
  if git merge-base --is-ancestor "$b" main; then cov="ПОКРЫТ"; else cov="ВНЕ"; fi
  ahead=$(git rev-list --count main.."$b")
  cherry=$(git cherry main "$b" 2>/dev/null | grep -c '^+')
  mb=$(git log -1 --format=%cs "$(git merge-base main "$b")")
  printf '%-28s %-10s %-8s %-9s %s %s\n' "$b" "$ahead" "$cherry" "$cov" "$mb" "$tip"
done

echo "--- main ---"
git log -1 --format='%h %cs %s' main
echo "--- отставание от апстрима ---"
for r in origin upstream; do
  if git rev-parse --verify -q "$r/main" >/dev/null; then
    base=$(git merge-base main "$r/main")
    printf '%s/main: наших вне %s, их принятых %s (база %s)\n' "$r" \
      "$(git rev-list --count "$r/main"..main)" "$(git rev-list --count main.."$r/main")" \
      "$(git log -1 --format='%h %cs' "$base")"
  fi
done
