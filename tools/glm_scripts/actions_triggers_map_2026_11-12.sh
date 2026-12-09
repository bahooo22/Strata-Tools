#!/usr/bin/env bash
# Компактная карта: имена workflow, их триггеры и признаки сборки/публикации portable-комплекта.
set -u
E="/c/Projects/Strata-3060Ti/engine"
L="/c/Projects/Strata-3060Ti/llama.cpp"
export LC_ALL=C.UTF-8

for pair in "Strata:$E" "llama.cpp:$L"; do
  name="${pair%%:*}"; repo="${pair#*:}"
  echo "############ $name ############"
  for f in $(git -C "$repo" ls-tree -r --name-only HEAD -- .github/workflows 2>/dev/null | grep -E '\.(yml|yaml)$'); do
    body="$(git -C "$repo" show "HEAD:$f")"
    trig="$(printf '%s\n' "$body" | grep -E '^(on:|  push:|  pull_request:|  workflow_dispatch:|  release:|  schedule:|  workflow_call:)' | tr -d ' ' | tr '\n' ',' )"
    rel="$(printf '%s\n' "$body" | grep -c -E 'softprops/action-gh-release|gh release (create|upload)|actions/upload-artifact')"
    win="$(printf '%s\n' "$body" | grep -c -E 'windows-2022|windows-latest')"
    zip="$(printf '%s\n' "$body" | grep -c -Ei 'tar\.exe|\.zip')"
    printf '  %-42s trig=%-58s release=%s win=%s zip=%s\n' "$(basename "$f")" "${trig%,}" "$rel" "$win" "$zip"
  done
  echo
done

echo "### есть ли в форке Strata workflow, собирающий portable-комплект комплекта gpu-infer-kit ###"
git -C "$E" grep -l -i -E 'gpu-infer-kit|build-kit|START\.bat' HEAD -- .github 2>/dev/null || echo "  ни одного упоминания"

echo
echo "### чем собирается комплект локально (кто пишет dist/gpu-infer-kit) ###"
git -C "$E" ls-files | grep -i -E 'kit' | head -30
echo "  --- вне git (untracked скрипты стенда) ---"
ls -1 /c/Projects/Strata-3060Ti/*.ps1 /c/Projects/Strata-3060Ti/*.py /c/Projects/Strata-3060Ti/*.bat 2>/dev/null | head -10
find /c/Projects/Strata-3060Ti/harness -maxdepth 2 -iname '*kit*' 2>/dev/null | head -20

echo
echo "### теги релизов в локальном зеркале форка Страты ###"
git -C "$E" for-each-ref --sort=-creatordate --format='  %(refname:short) %(objectname:short)' refs/tags | head -8
