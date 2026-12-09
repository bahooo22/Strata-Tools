#!/usr/bin/env bash
# Инвентарь GitHub Actions: какие workflow-файлы есть локально и в запушенных ref-ах.
set -u
E="/c/Projects/Strata-3060Ti/engine"
L="/c/Projects/Strata-3060Ti/llama.cpp"
export LC_ALL=C.UTF-8

for pair in "Strata:$E" "llama.cpp:$L"; do
  name="${pair%%:*}"; repo="${pair#*:}"
  echo "############ $name ############"
  echo "--- файлы в рабочем дереве .github/workflows ---"
  ls -1 "$repo/.github/workflows" 2>/dev/null || echo "каталога нет"
  echo
  echo "--- файлы в HEAD (закоммиченные) ---"
  git -C "$repo" ls-tree -r --name-only HEAD -- .github/workflows 2>/dev/null | sed 's/^/  /'
  echo
  echo "--- триггеры закоммиченных workflow ---"
  for f in $(git -C "$repo" ls-tree -r --name-only HEAD -- .github/workflows 2>/dev/null | grep -E '\.(yml|yaml)$'); do
    echo "  === $f"
    git -C "$repo" show "HEAD:$f" 2>/dev/null | awk 'NR<=24' | sed 's/^/      /'
  done
  echo
done

echo "############ признаки portable-релиза в workflow ############"
for pair in "Strata:$E" "llama.cpp:$L"; do
  name="${pair%%:*}"; repo="${pair#*:}"
  hits="$(git -C "$repo" grep -l -E 'softprops/action-gh-release|gh release|actions/upload-artifact|ncipollo/release-action' HEAD -- .github/workflows 2>/dev/null)"
  printf '  %s: %s\n' "$name" "${hits:-нет ни одного workflow с публикацией/артефактами}"
done

echo
echo "############ на чём собирался portable локально ############"
ls -1 /c/Projects/Strata-3060Ti/dist 2>/dev/null
echo
ls -1 /c/Projects/Strata-3060Ti/engine/tools 2>/dev/null | grep -i -E 'kit|portab' || echo "  в engine/tools kit-скриптов нет"
for d in engine harness; do
  echo "  --- $d: скрипты сборки комплекта ---"
  git -C "/c/Projects/Strata-3060Ti/$d" ls-files 2>/dev/null | grep -i -E 'kit|portab' | head -20
done
