#!/usr/bin/env bash
# Пересечение новых апстрим-коммитов llama.cpp с нашими патчами в kit-all-sync.
set -u
LC="/c/Projects/Strata-3060Ti/llama.cpp"
export LC_ALL=C.UTF-8

echo "=== самый новый апстрим-коммит (поверх 0fb8f1577) ==="
git -C "$LC" show --stat --format='%h %ad %an%n%s' --date=format:'%d.%m %H:%M' 3ba1ce0e2 | head -30

echo
echo "=== наши уникальные коммиты kit-all-sync поверх базы 81f21f4b2 ==="
git -C "$LC" log --oneline --format='%h %s' 81f21f4b2..kit-all-sync
echo "всего: $(git -C "$LC" rev-list --count 81f21f4b2..kit-all-sync)"

echo
echo "=== файлы, которые правим мы ==="
git -C "$LC" diff --name-only 81f21f4b2..kit-all-sync > /tmp/ours.txt
cat /tmp/ours.txt
echo "наших файлов: $(wc -l < /tmp/ours.txt)"

echo
echo "=== файлы, которые тронул апстрим поверх нашей базы ==="
git -C "$LC" diff --name-only 81f21f4b2..origin/master > /tmp/theirs.txt
echo "файлов апстрима: $(wc -l < /tmp/theirs.txt)"

echo
echo "=== пересечение ==="
comm -12 <(sort /tmp/ours.txt) <(sort /tmp/theirs.txt) > /tmp/both.txt
cat /tmp/both.txt
echo "пересечений: $(wc -l < /tmp/both.txt)"

echo
echo "=== наши маркеры живы ли в HEAD апстрима (origin/master) ==="
for m in GGML_CUDA_UPLOAD_STREAM up_wait_event n_copies; do
  a="$(git -C "$LC" grep -c "$m" origin/master -- ggml/src/ggml-cuda 2>/dev/null | wc -l)"
  o="$(git -C "$LC" grep -c "$m" kit-all-sync -- ggml/src/ggml-cuda 2>/dev/null | wc -l)"
  printf '  %-24s ours(файлов)=%s upstream(файлов)=%s\n' "$m" "$o" "$a"
done

echo
echo "=== число конфликтов при тестовом мерже апстрима в kit-all-sync ==="
base="$(git -C "$LC" merge-base kit-all-sync origin/master)"
echo "merge-base = $(git -C "$LC" rev-parse --short=9 "$base")"
n_conf=0; n_files=0
T="$(mktemp -d)"
while IFS= read -r f; do
  [ -z "$f" ] && continue
  n_files=$((n_files+1))
  git -C "$LC" show "kit-all-sync:$f"    > "$T/ours"   2>/dev/null
  git -C "$LC" show "$base:$f"           > "$T/base"   2>/dev/null
  git -C "$LC" show "origin/master:$f"   > "$T/theirs" 2>/dev/null
  git -C "$LC" merge-file -p "$T/ours" "$T/base" "$T/theirs" > /dev/null 2>&1
  code=$?
  if [ "$code" -gt 0 ]; then
    n_conf=$((n_conf+1))
    printf '  конфликт: %s (rc=%s)\n' "$f" "$code"
  fi
done < /tmp/both.txt
rm -rf "$T"
echo "проверено общих файлов: $n_files, конфликтующих: $n_conf"
