#!/bin/bash
# PATCH.diff для DIT-STREAM-Q8: изменённые файлы против HEAD + новые файлы против /dev/null.
set -u
R="C:/Projects/Strata-3060Ti/engine"
T="docs/workflow/tasks/DIT-STREAM-Q8"
OUT="$R/$T/PATCH.diff"
cd "$R" || exit 1
: > "$OUT"
tmp="$(mktemp -d)"
for f in engine/src/image/dit/qi21_dit.cu engine/include/strata/image/qi21_dit.hpp engine/src/image/qi21_image_main.cpp terminal/serve/images.py terminal/fork_setup.py docs/IMAGES.md; do
  git --no-pager show "HEAD:$f" > "$tmp/old" 2>/dev/null || { echo "no HEAD version of $f" >&2; continue; }
  diff -u --label "a/$f" --label "b/$f" "$tmp/old" "$f" >> "$OUT" || true
done
for f in engine/include/strata/image/qi21_dit_stream.hpp engine/src/image/dit/qi21_dit_stream.cu terminal/tools/image/sakura.py; do
  diff -u --label "/dev/null" --label "b/$f" /dev/null "$f" >> "$OUT" || true
done
rm -rf "$tmp"
echo "PATCH.diff: $(wc -l < "$OUT") lines, $(stat -c%s "$OUT") bytes"
