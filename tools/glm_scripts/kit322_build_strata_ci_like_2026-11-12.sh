#!/usr/bin/env bash
# CI-верная локальная сборка Страты на redist-тулчейне, собранном install_cuda_redist.ps1.
#
# Зачем: живой прогон в Actions пока невозможно запустить без пуша и аппрува мейнтейнера, а
# «сборка годна вне стенда» обязана быть доказана до публикации. Единственная честная мера -
# вызвать тот же ci/build_kit.ps1 теми же параметрами, что подставляет kit-build.yml, но корнями,
# которые получены из redist (никаких путей стенда), и затем прогнать гейт маркеров теми же
# аргументами, что шаг «Гейт „наши патчи в собранном exe“».
#
# Скрипт НЕ трогает стендовый engine\build-kit: сборка идёт в scratch, иначе приёмка CI-годиости
# перезаписала бы бинарники, на которых сняты замеры сетки.
set -u

WS_ROOT='C:\Projects\Strata-3060Ti'
ENGINE="${WS_ROOT}\\engine"
GGML="${WS_ROOT}\\llama-3cf"
CI="${ENGINE}\\packaging\\kit\\ci"
ROOT='C:\tmp\kit-ci-dry'
CUDA="${ROOT}\\cuda"
OUT="${ROOT}\\kit"
BUILD="${ROOT}\\build-strata"

STORE='E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-12_session'
LOG="${STORE}\\build-strata-ci-like.log"

pwsh_bin=""
for c in pwsh powershell; do
  if command -v "$c" >/dev/null 2>&1; then pwsh_bin="$c"; break; fi
done
if [ -z "$pwsh_bin" ]; then echo "ОТКАЗ: не найден pwsh/powershell - проверка не состоялась"; exit 2; fi
echo "оболочка сборки: $(command -v "$pwsh_bin")"

# Сносим scratch-деревья, но только внутри заранее согласованного префикса. Без этого шага
# повторный прогон мерил бы прошлое: старые объектники дали бы ложное «сборка прошла», а
# прошлый exe прошёл бы гейт маркеров независимо от того, собрался ли новый.
case "$ROOT" in
  C:\\tmp\\kit-ci-dry*)
    rm -rf "/c/tmp/kit-ci-dry/build-strata" "/c/tmp/kit-ci-dry/kit"
    ;;
  *)
    echo "ОТКАЗ: ROOT вне C:\\tmp\\kit-ci-dry - сносить нечего, разбираемся перед прогоном: $ROOT"; exit 2
    ;;
esac
mkdir -p "$(cygpath -u "$STORE")" 2>/dev/null

echo "--- свободное место на C: ---"
df -h /c | tail -1
echo "--- тулчейн, на котором собираем ---"
ls -l "$(cygpath -u "$CUDA")/bin/nvcc.exe" 2>&1 | tail -1
"$(cygpath -u "$CUDA")/bin/nvcc.exe" --version 2>&1 | tail -2 | head -1

# Ровно тот вызов, что делает kit-build.yml (шаг «Сборка серверов Страты»): -StrataSrc, -GgmlDir,
# -Cuda, -Out, -Engines strata, -Arch 86, -SkipProbe. Отличие от CI одно: -StrataBuildDir указывает
# на scratch вместо каталога build-kit по умолчанию, чтобы не перезаписать стендовые бинарники.
"$pwsh_bin" -NoProfile -NonInteractive -File "$(cygpath -u "$CI")\\build_kit.ps1" \
  -StrataSrc "$ENGINE" \
  -GgmlDir "$GGML" \
  -Cuda "$CUDA" \
  -Out "$OUT" \
  -StrataBuildDir "$BUILD" \
  -Engines strata -Arch 86 -SkipProbe 2>&1 | tee "$LOG"
rc_build=${PIPESTATUS[0]}
echo "rc(build_kit) = $rc_build"
if [ "$rc_build" -ne 0 ]; then
  echo "ИТОГ: сборка не состоялась (rc=$rc_build) - гейт маркеров не запускался"
  exit "$rc_build"
fi

echo "--- носители гейта ---"
ls -l "$(cygpath -u "$BUILD")/strata-q36.exe" "$(cygpath -u "$BUILD")/strata.exe" 2>&1 | tail -2

# Тот же шаг, что в workflow: python patch_markers.py --engine strata --bin q36 --bin strata.
python "$(cygpath -u "$CI")\\patch_markers.py" \
  --engine strata \
  --bin "$(cygpath -u "$BUILD")\\strata-q36.exe" \
  --bin "$(cygpath -u "$BUILD")\\strata.exe" \
  --out "$(cygpath -u "$OUT")\\markers-strata.json"
rc_markers=$?
echo "rc(patch_markers) = $rc_markers"

echo "--- сводка мер ---"
python - <<'PY'
import json, os
d = r"C:\tmp\kit-ci-dry\kit"
for name in ("build-measure.partial.json", "elf-proof.partial.json", "markers-strata.json"):
    p = os.path.join(d, name)
    if not os.path.isfile(p):
        print("нет файла", name)
        continue
    t = json.load(open(p, encoding="utf-8-sig"))
    print(name, "верхних ключей", len(t) if isinstance(t, dict) else "не словарь")
    if name == "markers-strata.json":
        for k, v in (t.items() if isinstance(t, dict) else []):
            if isinstance(v, dict):
                print("  ", k, "маркеров:", len(v.get("markers", v.get("found", []))))
    if name == "elf-proof.partial.json":
        for k, v in (t.items() if isinstance(t, dict) else []):
            print("  ", k, "->", v if not isinstance(v, (dict, list)) else json.dumps(v)[:200])
PY

echo "--- размер дерева сборки ---"
du -sk "$(cygpath -u "$BUILD")" 2>/dev/null | awk '{printf "build-strata: %.2f GiB\n", $1/1048576}'
df -h /c | tail -1

if [ "$rc_markers" -ne 0 ]; then
  echo "ИТОГ: CI-верная сборка прошла, гейт маркеров упал (rc=$rc_markers)"
  exit "$rc_markers"
fi
echo "ИТОГ: CI-верная локальная сборка + гейт маркеров зелёные (build rc=0, markers rc=0)"
exit 0
