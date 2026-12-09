#!/usr/bin/env bash
# Файлы и объём по кандидатам нашей серии в PR-пакет (git show --stat, только чтение).
set -u
D=/c/Projects/Strata-3060Ti/engine
for s in 3ae7d409b aea22e2f0 5571da031 2fe24691d 4f0b12487 30d71e316 d53ebc8fb 0678f6ff6 27bb3db8c 49e57b681 cc820825d 9a1700f22 f9c1c8d5f 8852b3276 72fd50138; do
  echo "=== $s  $(git -C "$D" log -1 --format='%ad %s' --date=short "$s")"
  git -C "$D" show --stat --format='' "$s" | tail -12
done
