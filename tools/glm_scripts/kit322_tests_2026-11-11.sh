#!/usr/bin/env bash
# Чем меряются тесты на собранном дереве llama и что сейчас в частичных мерах. Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
L='C:/Projects/Strata-3060Ti/llama-kit'
KD='C:/Projects/Strata-3060Ti/dist/gpu-infer-kit-kitall'
S='E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts'

echo "=== сборки в llama-kit ==="
ls -1d "$L"/build* 2>/dev/null | sed 's/^/  /'
for b in "$L"/build*; do
  [ -d "$b" ] || continue
  echo "  $(basename "$b"): CTestTestfile=$(find "$b" -maxdepth 2 -name 'CTestTestfile.cmake' 2>/dev/null | wc -l) тестов в bin=$(ls "$b/bin" 2>/dev/null | grep -ci test)"
done

echo
echo "=== включение тестов в build_kit.ps1 ==="
grep -n "TEST\|test" /c/Projects/Strata-3060Ti/harness/scripts/build_kit.ps1 | head -20 | sed 's/^/  /'

echo
echo "=== чем запускались тесты ранее (параметр -Tests / отдельный скрипт) ==="
ls -1 /c/Projects/Strata-3060Ti/harness/scripts | grep -i "test\|parity" | sed 's/^/  /'

echo
echo "=== частичные меры llama (sync) ==="
python -X utf8 - <<'PY'
import json, pathlib
for name in ("elf-proof.partial.json", "build-measure.partial.json"):
    p = pathlib.Path(r"C:/Projects/Strata-3060Ti/dist/gpu-infer-kit-kitall") / name
    print("---", name, p.stat().st_size, "байт, мтремя", __import__("datetime").datetime.fromtimestamp(p.stat().st_mtime))
    d = json.loads(p.read_text(encoding="utf-8-sig"))
    print(json.dumps(d, ensure_ascii=False, indent=1)[:1400])
print("=== сводные меры (что уже лежат) ===")
for name in ("elf-proof.json", "build-measure.json"):
    p = pathlib.Path(r"C:/Projects/Strata-3060Ti/dist/gpu-infer-kit-kitall") / name
    d = json.loads(p.read_text(encoding="utf-8-sig"))
    keys = list(d.keys()) if isinstance(d, dict) else "список %d" % len(d)
    print(name, "верхний уровень:", keys)
    if isinstance(d, dict):
        for k, v in d.items():
            if isinstance(v, dict):
                print("   ", k, "->", list(v.keys())[:8])
PY

echo
echo "=== merge_kit_measures: остальное тело ==="
sed -n '30,90p' "$S/merge_kit_measures_2026-11-11.py" | sed 's/^/  /'
