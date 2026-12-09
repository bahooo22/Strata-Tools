#!/usr/bin/env bash
# Шаг 0 плана синка 16.11: снимок refs, чистота деревьев, теги-страховки, fetch апстримов,
# дельты «что обновилось по коду», зонд unbuffered load, сверка наших PR по коду.
# Коды возврата: 0 — всё состоялось; 2 — fetch/мерка не состоялись; 3 — грязное дерево (останов).
set -u
ENGINE='C:/Projects/Strata-3060Ti/engine'
LLAMA='C:/Projects/Strata-3060Ti/llama.cpp'
GLMDIR='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-16_session'
SCR='E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts'
OUT="$GLMDIR/upstream-delta-2026-11-16b.md"
mkdir -p "$GLMDIR" || exit 2

LLAMATREES=(llama.cpp llama-3cf llama-kit llama-master llama-moecache llama-pr dist-sync-llama)

echo "== префлайт: чистота деревьев =="
for t in "$ENGINE" $(for d in "${LLAMATREES[@]}"; do echo "C:/Projects/Strata-3060Ti/$d"; done); do
  if ! git -C "$t" rev-parse --git-dir >/dev/null 2>&1; then echo "не репозиторий, пропускаю: $t"; continue; fi
  s=$(git -C "$t" status --porcelain 2>&1)
  if [ -n "$s" ]; then echo "ГРЯЗНО: $t"; echo "$s" | head -5; exit 3; fi
  echo "чисто: $t"
done

echo "== снимок refs до =="
{
  echo "# refs до (перед тегами и fetch), $(date '+%F %T')"
  echo "## engine"; git -C "$ENGINE" for-each-ref --format='%(refname) %(objectname:short) %(committerdate:iso8601)'
  echo "## llama"; git -C "$LLAMA" for-each-ref --format='%(refname) %(objectname:short) %(committerdate:iso8601)' refs/heads refs/remotes/fork refs/notes 2>/dev/null
  git -C "$LLAMA" for-each-ref --format='refs/remotes/%(refname:lstrip=2) %(objectname:short) %(committerdate:iso8601)' refs/remotes/origin | head -3
} > "$GLMDIR/refs-before-2026-11-16b.txt" || exit 2
wc -l < "$GLMDIR/refs-before-2026-11-16b.txt"

echo "== теги-страховки =="
tag_at() { # репа имя коммит
  if git -C "$1" rev-parse -q --verify "refs/tags/$2" >/dev/null; then
    echo "уже есть: $2 -> $(git -C "$1" rev-parse --short "$2^{}") (не трогал)"
  else
    git -C "$1" tag "$2" "$3" && echo "создан: $2 -> $(git -C "$1" rev-parse --short "$3")" || { echo "ОШИБКА тега $2"; exit 2; }
  fi
}
tag_at "$ENGINE" backup/engine-main-2026-11-16 82f30fb8
tag_at "$LLAMA" backup/llama-kit-all-sync-2026-11-16 0f94ea775
tag_at "$LLAMA" backup/llama-master-2026-11-16 ff9b2f619

echo "== fetch апстримов =="
git -C "$ENGINE" fetch upstream 2>&1 | tail -2 || exit 2
git -C "$LLAMA" fetch origin 2>&1 | tail -2 || exit 2
echo "engine upstream/main : $(git -C "$ENGINE" log -1 --format='%h %ad %s' --date=iso upstream/main)"
echo "llama origin/master  : $(git -C "$LLAMA" log -1 --format='%h %ad %s' --date=iso origin/master)"

{
echo "# Дельта апстримов на 16.11 второй цикл (после fetch)"
echo
echo "## Strata engine (upstream/main, Niko1221/Strata)"
echo "head апстрима: $(git -C "$ENGINE" log -1 --format='%h %ad %s' --date=short upstream/main)"
mbE=$(git -C "$ENGINE" merge-base main upstream/main)
echo "merge-base: $(git -C "$ENGINE" log -1 --format='%h %ad %s' --date=short "$mbE")"
echo "новых коммитов апстрима поверх нашей базы: $(git -C "$ENGINE" rev-list --count "$mbE"..upstream/main)"
echo "наших коммитов, которых нет у апстрима: $(git -C "$ENGINE" rev-list --count upstream/main..main)"
echo
echo "### новые коммиты апстрима"
git -C "$ENGINE" log --oneline "$mbE"..upstream/main | head -80
echo
echo "### дельта по каталогам верхнего уровня (numstat, база..head апстрима)"
git -C "$ENGINE" diff --numstat "$mbE"..upstream/main \
  | awk -F'\t' '{split($3,a,"/"); d=(a[1]==""?"?":a[1]); add[d]+=$1; del[d]+=$2; n[d]++} END{for (k in add) printf "%-24s файлов=%d +%d/-%d\n", k, n[k], add[k], del[k]}' | sort
echo
echo "## llama.cpp (origin/master, ggml-org)"
echo "head апстрима: $(git -C "$LLAMA" log -1 --format='%h %ad %s' --date=short origin/master)"
mbL=$(git -C "$LLAMA" merge-base kit-all-sync origin/master)
echo "merge-base kit-all-sync: $(git -C "$LLAMA" log -1 --format='%h %ad %s' --date=short "$mbL")"
echo "новых коммитов апстрима поверх базы kit-all-sync: $(git -C "$LLAMA" rev-list --count "$mbL"..origin/master)"
echo "в т.ч. трогали mmap/load: $(git -C "$LLAMA" log --oneline "$mbL"..origin/master -- src/llama-mmap.cpp ggml/src/ggml-cuda/ggml-cuda.cpp | wc -l)"
echo
echo "### новые коммиты апстрима (последние 120)"
git -C "$LLAMA" log --oneline "$mbL"..origin/master | head -120
echo
echo "### дельта по каталогам верхнего уровня"
git -C "$LLAMA" diff --numstat "$mbL"..origin/master \
  | awk -F'\t' '{split($3,a,"/"); d=(a[1]==""?"?":a[1]); add[d]+=$1; del[d]+=$2; n[d]++} END{for (k in add) printf "%-24s файлов=%d +%d/-%d\n", k, n[k], add[k], del[k]}' | sort
echo
echo "## зонд unbuffered load (#26014) в head апстрима llama"
echo "коммиты апстрима с номером 26014: $(git -C "$LLAMA" log origin/master --oneline --grep='26014' | wc -l)"
git -C "$LLAMA" log origin/master --oneline --grep='26014' | head -3
if git -C "$LLAMA" cat-file -e origin/master:tests/test-llama-mmap.cpp 2>/dev/null; then
  echo "tests/test-llama-mmap.cpp в head ЕСТЬ => код unbuffered load живёт в апстриме, реверт нужен и дальше"
else
  echo "tests/test-llama-mmap.cpp в head НЕТ => апстрим сам убрал (#26014) или не содержит"
fi
echo "упоминание unbuffered в истории последних 400 коммитов: $(git -C "$LLAMA" log origin/master -n 400 --oneline --grep -i unbuffered | wc -l)"
} > "$OUT" 2>&1 || exit 2
wc -c < "$OUT"

echo "== сверка наших PR по коду (оффлайн-мерка по свежим ref) =="
python -X utf8 "$SCR/check_upstream_took_our_prs_2026_11-12.py" > "$GLMDIR/prs-vs-upstream-2026-11-16b.txt" 2>&1
rc=$?
echo "rc=$rc, размер=$(wc -c < "$GLMDIR/prs-vs-upstream-2026-11-16b.txt") Б"
tail -40 "$GLMDIR/prs-vs-upstream-2026-11-16b.txt"

echo "== ВЕРДИКТ ШАГА 0 =="
echo "дельта: $OUT"
echo "refs до: $GLMDIR/refs-before-2026-11-16b.txt"
exit 0
