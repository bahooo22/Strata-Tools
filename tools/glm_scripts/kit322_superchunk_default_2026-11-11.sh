#!/usr/bin/env bash
# Проверяем, не включён ли super-chunk в kit-all дефолтом (тогда профиль без env честный),
# и кто вообще ссылается на имена strata-kitall-* (переименование было бы сломанным шагом).
# Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
E='C:/Projects/Strata-3060Ti/engine-kit-kitall'
H='C:/Projects/Strata-3060Ti/harness'

echo "=== дефолт super-chunk в kit-all ==="
grep -rn 'SUPER_CHUNK' "$E/src" "$E/include" 2>/dev/null | head -12 | sed 's/^/  /'
echo "  (всего упоминаний: $(grep -rn 'SUPER_CHUNK' "$E/src" "$E/include" 2>/dev/null | wc -l))"

echo
echo "=== дефолт FA_LAYER в kit-all ==="
grep -rn 'FA_LAYER' "$E/src" "$E/include" 2>/dev/null | head -8 | sed 's/^/  /'

echo
echo "=== кто ссылается на strata-kitall- за пределами config/ ==="
for D in "$H" 'C:/Projects/Strata-3060Ti/docs' 'E:/eXample/Documents/Source/Github/_work_with_llm/glm'; do
  n=$(grep -rIl --exclude-dir=.git --exclude-dir=__pycache__ --exclude='*.jsonl' 'strata-kitall-' "$D" 2>/dev/null | wc -l)
  echo "  $D: файлов со ссылкой = $n"
  grep -rIl --exclude-dir=.git --exclude-dir=__pycache__ --exclude='*.jsonl' 'strata-kitall-' "$D" 2>/dev/null | head -8 | sed 's/^/      /'
done

echo
echo "=== прогоны по этим профилям: есть ли логи и результаты ==="
ls -1 "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/kitall-smoke" 2>/dev/null | sed 's/^/  /' | head -20
