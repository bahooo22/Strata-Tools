#!/usr/bin/env bash
# Пре-пуш-скан веток llama.cpp: что именно уйдёт на GitHub и нет ли в этом секретов/личного.
set -u
L="/c/Projects/Strata-3060Ti/llama.cpp"
BASE="origin/master"

for b in kit-all-sync bench-3060ti fix-moe-cache-tune-room; do
  echo "===== ветка $b ====="
  mb=$(git -C "$L" merge-base "$b" "$BASE" 2>/dev/null)
  echo "  merge-base с origin/master: $(git -C "$L" rev-parse --short "$mb")"
  echo "  наших коммитов: $(git -C "$L" rev-list --count "$mb..$b")"
  echo "  файлов в дельте: $(git -C "$L" diff --name-only "$mb..$b" | wc -l)"
  echo "  новые файлы (добавлены нами):"
  git -C "$L" diff --name-status --diff-filter=A "$mb..$b" | sed 's/^/      /' | head -14
  echo "  --- поиск секретов и приватного пути в дельте ---"
  git -C "$L" diff "$mb..$b" > "/tmp/delta-$b.diff" 2>/dev/null
  echo "      размер дельты: $(wc -c < "/tmp/delta-$b.diff") байт"
  pat='ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|ghs_[A-Za-z0-9]{20,}|xox[baprs]-|-----BEGIN|Authorization:|passwd|password=|secret|token=[A-Za-z0-9]|api[_-]?key'
  hits=$(LC_ALL=C grep -E -i -c "$pat" "/tmp/delta-$b.diff")
  echo "      секретов-хитов: $hits"
  LC_ALL=C grep -E -i -n "$pat" "/tmp/delta-$b.diff" | head -8 | sed 's/^/        /'
  echo "      приватные пути (C:/Users, домашний каталог, D:\ Strata\Models):"
  LC_ALL=C grep -E -c -e 'C:\\\\Users' -e 'C:/Users' -e 'D:\\\\Strata' -e 'D:/Strata' -e 'E:\\\\eXample' -e 'E:/eXample' "/tmp/delta-$b.diff"
  LC_ALL=C grep -E -n -e 'C:/Users' -e 'D:/Strata' -e 'E:/eXample' -e 'C:\\\\Projects' "/tmp/delta-$b.diff" | head -6 | sed 's/^/        /'
  echo
done

echo "##### что уже лежит в форке (сверка) #####"
git -C "$L" for-each-ref --format='  %(refname:short) -> %(objectname:short)' refs/remotes/fork | head -12
