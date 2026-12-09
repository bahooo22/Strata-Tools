#!/bin/bash
# Два замера перед коммитом удаления workflow в bench-3060ti.
# 1) Ссылки: ищет по всему дереву (кроме самого .github/workflows) упоминания имён удалённых
#    файлов - если живая ссылка осталась, удаление ломает её носителя, а не только CI.
# 2) Разбивка удалённого по префиксам имён - нужна для цифр в теле коммита.
# Коды: 0 - ссылок нет, разбивка снята; 1 - найдены ссылки на удалённые файлы; 2 - проверка не состоялась.
set -u
REPO="C:/Projects/Strata-3060Ti/llama.cpp"
OUT="E:/tmp/out_kit470_numstat.txt"
if [ ! -s "$OUT" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет numstat $OUT"
  exit 2
fi
n=$(wc -l < "$OUT")
echo "файлов в индексе удаления: $n  строк: +$(awk '{a+=$1} END {print a+0}' "$OUT")/-$(( $(awk '{a+=$2} END {print a+0}' "$OUT") ))"
echo "=== разбивка по группам (для цифр в теле) ==="
names=$(awk '{print $3}' "$OUT" | sed 's|.*/||')
for pat in '^build-' '^ui' '^server' '^python'; do
  printf '  %s: %s\n' "$pat" "$(printf '%s\n' "$names" | grep -c "$pat")"
done
printf '  прочие (ai-issues, check-vendor, close-issue, code-style, copilot-setup-steps, docker,\n'
printf '  editorconfig, fusion, gguf-publish, hip-quality-check, labeler, make-release,\n'
printf '  pr-draft-label, pre-tokenizer-hashes, release, update-ops-docs, winget): '
printf '%s\n' "$names" | grep -vc -e '^build-' -e '^ui' -e '^server' -e '^python'
echo "=== строки по группам ==="
awk '{n=$3; sub(/.*\//,"",n); if (n ~ /^build-/) b+=$2; else if (n ~ /^ui/) u+=$2;
     else if (n ~ /^server/) s+=$2; else if (n ~ /^python/) p+=$2; else o+=$2}
     END {printf "  build-*.yml=-%d  ui*=-%d  server*=-%d  python*=-%d  прочие=-%d\n", b,u,s,p,o}' "$OUT"
echo "=== ссылки на удалённые имена вне .github/workflows ==="
leaks=0
for f in $(awk '{print $3}' "$OUT"); do
  b=${f##*/}
  hits=$(git -C "$REPO" grep --cached -l -F "$b" -- . ':(exclude).github/workflows' 2>/dev/null)
  rc=$?
  if [ $rc -gt 1 ]; then
    echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: git grep по $b вернул rc=$rc"
    exit 2
  fi
  if [ -n "$hits" ]; then
    echo "  ССЫЛКА: $b ->"
    printf '    %s\n' $hits
    leaks=$((leaks + 1))
  fi
done
echo "итого имён со ссылками: $leaks"
case $leaks in
  0) echo "ВЕРДИКТ: ни один файл дерева не ссылается на удалённые workflow"; exit 0 ;;
  *) echo "ВЕРДИКТ: найдены ссылки - сначала править их носители"; exit 1 ;;
esac
