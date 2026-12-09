#!/usr/bin/env bash
# Read-only probe of the upstream diff 6e38f588a..c6f6427d9 for the q36 engine.
# Modes: all (default). No build, no GPU, no writes into the repository.
set -u

REPO="${REPO:-C:/Projects/Strata-3060Ti/engine}"
BASE="${BASE:-6e38f588a}"
TIP="${TIP:-c6f6427d9}"
OUT="${OUT:-C:/Users/eXample/Documents/Qoder/2026-10-26/3568a3e2/tmp/upstream_probe_2026-11-23.txt}"

g() { git -C "$REPO" "$@"; }

mkdir -p "$(dirname "$OUT")"
: > "$OUT"

say() { echo "$@" >> "$OUT"; }

say "== existence =="
for c in "$BASE" "$TIP"; do
  if g cat-file -e "$c^{commit}" 2>/dev/null; then
    say "$c OK $(g log -1 --format='%H %ad %s' --date=iso "$c" 2>/dev/null)"
  else
    say "$c MISSING"
  fi
done

say
say "== version tags around the range =="
g tag --points-at "$TIP" >> "$OUT" 2>/dev/null
say "base tags: $(g tag --points-at "$BASE" 2>/dev/null | tr '\n' ' ')"

say
say "== commit count and diffstat total =="
g rev-list --count "$BASE..$TIP" >> "$OUT" 2>/dev/null
g diff --shortstat "$BASE..$TIP" >> "$OUT" 2>/dev/null

say
say "== our paths only: files touched (name-status) =="
g diff --name-status "$BASE..$TIP" -- \
  engine/src/qwen35 engine/src/prefill engine/src/kernels/cuda \
  engine/src/spec engine/src/split engine/src/quant engine/src/plan \
  >> "$OUT" 2>/dev/null

say
say "== our paths only: diffstat =="
g diff --stat "$BASE..$TIP" -- \
  engine/src/qwen35 engine/src/prefill engine/src/kernels/cuda \
  >> "$OUT" 2>/dev/null

say
say "== commits touching qwen35 (subject + hash) =="
g log --oneline --no-merges "$BASE..$TIP" -- engine/src/qwen35 >> "$OUT" 2>/dev/null

say
say "== commits touching prefill and iq kernels =="
g log --oneline --no-merges "$BASE..$TIP" -- engine/src/prefill engine/src/kernels/cuda/iq_kernels.cu >> "$OUT" 2>/dev/null

say
say "== new ENV switches in the whole range (added lines only) =="
g diff "$BASE..$TIP" | grep -E '^\+' | grep -oE '(getenv|std::getenv|common_get_env|[A-Z][A-Z0-9_]{4,})' | sort | uniq -c | sort -rn | head -80 >> "$OUT" 2>/dev/null

say
say "== sm_86 / arch-specific defaults in the range (added lines) =="
g diff "$BASE..$TIP" | grep -E '^\+' | grep -E 'sm_86|86\)|86;|CC 8\.6|compute_86|__CUDA_ARCH__ *==? *860' | head -60 >> "$OUT" 2>/dev/null

say
say "== FA / attention file hunks in qwen35 (added lines count per file) =="
g diff "$BASE..$TIP" --numstat -- 'engine/src/qwen35/*fa*' 'engine/src/qwen35/*attention*' 'engine/src/kernels/*' >> "$OUT" 2>/dev/null

say
say "== iq_kernels.cu and moe_fused* presence at TIP =="
for f in engine/src/kernels/cuda/iq_kernels.cu; do
  say "$f at TIP: $(g cat-file -e "$TIP:engine/$f" 2>/dev/null && echo yes || echo no) ; at REPO-path: $(g cat-file -e "$TIP:$f" 2>/dev/null && echo yes || echo no)"
done
g ls-tree -r --name-only "$TIP" 2>/dev/null | grep -E 'moe_fused|iq_kernels|q36_fa' | head -40 >> "$OUT"

say
say "== files at TIP under engine/src/qwen35 =="
g ls-tree -r --name-only "$TIP" 2>/dev/null | grep 'src/qwen35/' | head -60 >> "$OUT"

say
say "== done =="
wc -c "$OUT" | sed 's/ .*bytes//' >> /dev/null
echo "probe rc=$? out=$OUT bytes=$(wc -c < "$OUT") lines=$(wc -l < "$OUT")"
