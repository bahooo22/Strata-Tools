#!/usr/bin/env bash
# Гейты перед коммитом в клоне llama.cpp: утечки по трём файлам и по телу, сверка цифр тела.
set -u
LL="C:/Projects/Strata-3060Ti/llama.cpp"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
BODY="$LL/.git/MSG_kitdoc_links_llama_2026-11-13"
cd "$LL" || { echo "НЕ ЧИТАЛИ: нет дерева $LL"; exit 2; }

echo "=== файлы правки:.workflow сборки комплекта в клоне (ожидаем ноль) ==="
ls .github/workflows/ | grep -ci "kit-.*\.yml"
rc_ls=$?
echo "rc(grep kit workflow)=$rc_ls (1 = ни одного совпадения)"

echo
for f in README.md bench-3060ti/kit/README.ru.md bench-3060ti/kit/README.en.md "$BODY"; do
  echo "=== leakcheck: $f байт=$(wc -c <"$f") ==="
  PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose "$f"
  rc=$?
  echo "rc(leakcheck $(basename "$f"))=$rc"
done

echo
echo "=== сверка цифр тела с индексом ==="
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "C:/Users/eXample/.qoder/skills/russian-commit-body-ritual/scripts/check_body.py" "$BODY" -- README.md bench-3060ti/kit/README.ru.md bench-3060ti/kit/README.en.md
echo "rc(check_body)=$?"
