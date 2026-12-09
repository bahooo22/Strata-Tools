#!/usr/bin/env bash
# Разбор ложного «нет бинарника из меры» в kit322_deps_resnap.
# Вопрос один: путь из elf-proof.json приходит в bash с обратным слэшем или с прямым, и
# проверяет ли `[ -f ]` тот и другой. Ответ определяет, чинить ли нормализацию в мере или
# тест файла в оболочке.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
ELF='C:/Projects/Strata-3060Ti/dist/gpu-infer-kit-measures/elf-proof.json'

echo "=== что печатает python БЕЗ нормализации ==="
python -X utf8 -c "import json,pathlib; d=json.loads(pathlib.Path(r'$ELF').read_text(encoding='utf-8-sig')); [print(repr(str(b.get('path')))) for b in d['binaries']]"

echo "=== что печатает python С нормализацией (как в мере) ==="
python -X utf8 - "$ELF" <<'PY' | cat -A | head -8
import json, pathlib, sys
d = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
for b in d["binaries"]:
    print(str(b.get("path", "")).replace("\\", "/"))
PY

echo "=== тест [ -f ] по обоим вариантам separators ==="
P1='C:/Projects/Strata-3060Ti/engine-kit-kitall/build-kit-cold\strata.exe'
P2='C:/Projects/Strata-3060Ti/engine-kit-kitall/build-kit-cold/strata.exe'
[ -f "$P1" ] && echo "  с обратным слэшем: файл виден" || echo "  с обратным слэшем: НЕ виден"
[ -f "$P2" ] && echo "  с прямым слэшем: файл виден"    || echo "  с прямым слэшем: НЕ виден"
echo "=== loop-_variant: read -r из вывода python ==="
python -X utf8 - "$ELF" <<'PY' > /tmp/paths.txt
import json, pathlib, sys
d = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
for b in d["binaries"]:
    print(str(b.get("path", "")).replace("\\", "/"))
PY
while IFS= read -r p; do
  [ -z "$p" ] && continue
  if [ -f "$p" ]; then echo "  OK   $p"; else echo "  MISS $p"; fi
done < /tmp/paths.txt
