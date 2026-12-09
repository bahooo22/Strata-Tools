#!/usr/bin/env bash
# Гейты перед коммитом документации комплекта: переносимость текстов (-TextGate) и утечки (leakcheck).
# Печатает размер входа и rc каждой меры отдельно; rc из пайпа не берётся.
set -u
ENGINE="C:/Projects/Strata-3060Ti/engine"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
LLAMA="C:/Projects/Strata-3060Ti/llama.cpp"
FILES=("$ENGINE/packaging/kit/README.ru.md" "$ENGINE/packaging/kit/README.en.md" "$ENGINE/README.md"
       "$ENGINE/packaging/README.md"
       "$LLAMA/bench-3060ti/kit/README.ru.md" "$LLAMA/bench-3060ti/kit/README.en.md")

echo "=== 1. pack_kit.ps1 -TextGate по дереву packaging/kit ==="
LOG=/tmp/kit412_textgate.log
pwsh -NoProfile -NonInteractive -File "$ENGINE/packaging/kit/ci/pack_kit.ps1" -TextGate -KitSrc "$ENGINE/packaging/kit" >"$LOG" 2>&1
rc_text=$?
tail -n 12 "$LOG"

echo
echo "=== 2. leakcheck по трём изменённым файлам ==="
for f in "${FILES[@]}"; do
  if [ -f "$f" ]; then
    echo "-- $(basename "$f"): байт=$(wc -c <"$f")"
    PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" "$f"
    rc_leak=$?
    echo "rc(leakcheck $(basename "$f"))=$rc_leak"
  else
    echo "НЕ ЧИТАЛИ: нет файла $f"
    rc_text=2
  fi
done

echo
echo "=== 3. обе ссылки на релиз: есть ли в каждом из трёх файлов ==="
for f in "${FILES[@]}"; do
  n_tag=$(grep -c 'releases/tag/kit-2026-11-13' "$f")
  n_dl=$(grep -c 'releases/download/kit-2026-11-13/gpu-infer-kit-2026-11-13.zip' "$f")
  echo "$(basename "$f"): tag=$n_tag download=$n_dl"
done

echo
echo "ВЕРДИКТ: rc(pack_kit -TextGate)=$rc_text"
