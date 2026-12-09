#!/usr/bin/env bash
# Где ещё в harness (кроме config/) встречаются пути kit-all-носителя, который удалён.
# Только чтение.
set -u
H=/c/Projects/Strata-3060Ti/harness
echo "== совпадения engine-kit-kitall вне config/ =="
grep -rn -F "engine-kit-kitall" "$H" --include='*.md' --include='*.py' --include='*.ps1' --include='*.sh' --include='*.json' 2>/dev/null \
  | grep -v '/config/' | head -30
echo "  (пусто = носитель упоминается только в профилях)"
echo ""
echo "== сколько профилей содержат engine-kit-kitall =="
grep -rl -F "engine-kit-kitall" "$H/config" | wc -l
echo "== какие именно =="
grep -rl -F "engine-kit-kitall" "$H/config" | sed 's|.*/||' | sort
echo ""
echo "== байты одного файла: перевод строк и финальный newline =="
f=$(grep -rl -F "engine-kit-kitall" "$H/config" | head -1)
echo "  файл: $f"
file "$f"
tail -c 20 "$f" | od -c | tail -3
echo ""
echo "== git status harness (должно быть пусто до правки) =="
git -C "$H" status --porcelain | head -5
echo "  строк статуса: $(git -C "$H" status --porcelain | wc -l)"
echo ""
echo "== README/reports: как описан носитель профилей =="
ls "$H"/*.md "$H"/reports/*.md 2>/dev/null | head -20
grep -rln -F "build-kit" "$H" --include='*.md' 2>/dev/null | head -10
