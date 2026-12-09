#!/usr/bin/env bash
# Первичник для правки гейта: структура живого индекса и ВСЕ числовые пороги, зашитые в
# CI-скриптах и workflow. Порог может быть откалиброван по другому артефакту - поэтому
# перечисляем их списком, а не только тот, что поймала мера.
set -u
CI='/c/Projects/Strata-3060Ti/engine/packaging/kit/ci'
CACHE='/e/tmp/kit-ci-dry/redistrib_13.3.1.json'

say() { printf '%s\n' "$*"; }

say '=== 1. Структура индекса: метаданные и число компонентов ==='
[ -f "$CACHE" ] || { say "ОТКАЗ: нет $CACHE - индекс не скачан"; exit 2; }
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 - "$CACHE" <<'PY'
import json, sys
raw = open(sys.argv[1], "rb").read()
print("байт: %d" % len(raw))
idx = json.loads(raw.decode("utf-8-sig"))
scalars = {k: v for k, v in idx.items() if not isinstance(v, dict)}
dicts = [k for k, v in idx.items() if isinstance(v, dict)]
print("скалярных ключей (метаданные): %d" % len(scalars))
for k, v in sorted(scalars.items()):
    print("   %s = %r" % (k, v))
print("компонентов (словари): %d" % len(dicts))
# Годится ли «число компонентов» как критерий и что общего у оконной записи.
win = [k for k in dicts if isinstance(idx[k].get("windows-x86_64"), dict)]
print("с записью windows-x86_64: %d" % len(win))
one = idx["cuda_nvcc"]["windows-x86_64"]
print("поля windows-x86_64 у cuda_nvcc: %s" % ", ".join(sorted(one.keys())))
print("пример: size=%r md5=%s sha256=%s" % (one.get("size"), str(one.get("md5"))[:12], str(one.get("sha256"))[:12]))
print("минимальный размер компонента в индексе: %d Б (zip)" % min(int(str((idx[k].get('windows-x86_64') or {}).get('size', 0) or 0)) for k in win))
PY
rc=$?
[ $rc -eq 0 ] || { say "ОТКАЗ: разбор индекса rc=$rc"; exit 2; }

say
say '=== 2. Все числовые пороги в CI-скриптах ==='
grep -n -E '\-lt [0-9]+|\-gt [0-9]+|>= ?[0-9]{3,}|< [0-9]{3,}|[0-9]{4,}' "$CI"/*.ps1 "$CI"/*.py "$CI"/*.sh 2>/dev/null \
    | grep -v -E '^\S+:[0-9]+:\s*#' | sed 's/^/  /' | head -40

say
say '=== 3. Пороги в workflow (размер, число записей, таймауты сборки) ==='
grep -n -E '\-lt [0-9]+|\-gt [0-9]+|[0-9]{4,}|timeout-minutes' \
    /c/Projects/Strata-3060Ti/engine/.github/workflows/kit-build.yml \
    /c/Projects/Strata-3060Ti/engine/.github/workflows/kit-release.yml \
    /c/Projects/Strata-3060Ti/llama-kit/.github/workflows/kit-build-cuda.yml 2>/dev/null | sed 's/^/  /' | head -30

say
say '=== 4. Свободно на дисках под scratch (474 MiB zip + ~2 GiB распаковка) ==='
for d in /c /e /f; do
    say "  $d: $(df -h "$d" | tail -1 | awk '{print $3" занято, "$4" свободно"}')"
done
say 'ИТОГ: первичник снят'
exit 0
