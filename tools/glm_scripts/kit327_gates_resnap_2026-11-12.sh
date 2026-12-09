#!/usr/bin/env bash
# Пересъём мер после правки recommend.py (#327): selftest гейта, утечки, переносимость.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
R='C:/Projects/Strata-3060Ti'
PY="$R/engine/.venv/Scripts/python.exe"
[ -x "$PY" ] || PY=python
LEAK='E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py'

echo "=== 1. selftest гейта окна (число контролей) ==="
out="$(cd "$R/harness/kit" && "$PY" -X utf8 recommend.py --selftest 2>&1)"
rc=$?
ok=$(printf '%s\n' "$out" | grep -c '\[ok  \]')
bad=$(printf '%s\n' "$out" | grep -c '\[FAIL\]')
echo "  rc=$rc, контролей ok=$ok, FAIL=$bad"
printf '%s\n' "$out" | tail -2

echo "=== 2. утечки в текстах комплекта (и в исходнике правки) ==="
files=()
for f in "$R"/dist/gpu-infer-kit/kit/*.py "$R"/dist/gpu-infer-kit/kit/*.md \
         "$R"/dist/gpu-infer-kit/kit/*.ps1 "$R"/dist/gpu-infer-kit/kit/*.bat \
         "$R"/dist/gpu-infer-kit/kit/*.json "$R"/harness/kit/recommend.py; do
  [ -f "$f" ] && files+=("$f")
done
echo "  вход: файлов ${#files[@]}"
"$PY" -X utf8 "$LEAK" --prose "${files[@]}" 2>&1 | tail -5
echo "  leakcheck rc=${PIPESTATUS[0]}"

echo "=== 3. переносимость: пути стенда в дереве комплекта ==="
hits=$(grep -rIl -e 'D:\\' -e 'F:\\' -e 'C:\\Users' "$R/dist/gpu-infer-kit/kit" 2>/dev/null | wc -l)
echo "  файлов с путём стенда: $hits"
