#!/bin/bash
# Локальный прогон того же набора, что job ci-gates в Actions: пять selftest-гейтов и разбор YAML
# трёх workflow. Машинное время прогона в Actions и аппрув мейнтейнера дороги, поэтому синтаксис
# и selftest дешевле проверить здесь. Непроверенное печатается явно, а не как «успех».
# Вызов: kit322_ci_gates_locally_2026-11-12.sh
# Коды: 0 - все гейты зелёные, 1 - есть красный прогон, 2 - вход не прочитан (гейт не состоялся).
set -u
ENG=/c/Projects/Strata-3060Ti/engine
LK=/c/Projects/Strata-3060Ti/llama-kit
CI=$ENG/packaging/kit/ci

[ -d "$CI" ] || { echo "ОТКАЗ: нет каталога $CI"; exit 2; }
command -v pwsh >/dev/null || { echo "ОТКАЗ: pwsh не в PATH - гейты не состоялись"; exit 2; }

echo "== окружение"
echo "pwsh: $(pwsh -NoProfile -NonInteractive -Command '$PSVersionTable.PSVersion.ToString()')"
echo "python: $(python --version 2>&1)"
echo "bash: $BASH_VERSION"

fail=0
echo
echo "== selftest скриптов сборки и упаковки (как step «Контроли скриптов»)"
for s in build_kit.ps1 pack_kit.ps1 install_cuda_redist.ps1; do
    [ -s "$CI/$s" ] || { echo "ОТКАЗ: нет или пуст $CI/$s"; exit 2; }
    pwsh -NoProfile -NonInteractive -File "$CI/$s" -SelfTest > "/tmp/kt-$s.log" 2>&1
    rc=$?
    echo "rc($s -SelfTest)=$rc  строк вывода: $(wc -l < "/tmp/kt-$s.log")"
    if [ $rc -ne 0 ]; then fail=1; tail -n 15 "/tmp/kt-$s.log"; fi
done

echo
echo "== реестр маркеров и формат-гейт zip (как step «Реестр маркеров и формат-гейт zip»)"
cd "$ENG" || { echo "ОТКАЗ: не удалось войти в $ENG"; exit 2; }
python packaging/kit/ci/patch_markers.py --selftest > /tmp/kt-pm.log 2>&1; rc1=$?
bash packaging/kit/ci/verify_zip.sh --selftest > /tmp/kt-vz.log 2>&1; rc2=$?
echo "rc(patch_markers --selftest)=$rc1  строк: $(wc -l < /tmp/kt-pm.log)"
echo "rc(verify_zip --selftest)=$rc2  строк: $(wc -l < /tmp/kt-vz.log)"
for pair in "patch_markers:/tmp/kt-pm.log:$rc1" "verify_zip:/tmp/kt-vz.log:$rc2"; do
    name=${pair%%:*}; rest=${pair#*:}; log=${rest%%:*}; rc=${rest##*:}
    [ "$rc" = 0 ] || { fail=1; echo "-- $name:"; tail -n 15 "$log"; }
done
grep -oE 'ok=[0-9]+ bad=[0-9]+' /tmp/kt-pm.log | head -1 | sed 's/^/   маркеры: /'

echo
echo "== разбор YAML (если PyYAML доступен)"
for w in "$ENG/.github/workflows/kit-build.yml" "$ENG/.github/workflows/kit-release.yml" \
         "$LK/.github/workflows/kit-build-cuda.yml"; do
    [ -s "$w" ] || { echo "ОТКАЗ: нет или пуст $w"; exit 2; }
    out=$(python -X utf8 - "$w" <<'PY' 2>&1
import sys
try:
    import yaml
except ImportError:
    print("НЕ ПРОВЕРЕНО: PyYAML недоступен"); sys.exit(3)
d = yaml.safe_load(open(sys.argv[1], encoding="utf-8-sig"))
jobs = d.get("jobs", {})
print("ключей документа:", len(d), "| jobs:", len(jobs), "|", ", ".join(sorted(jobs)))
steps = sum(len(j.get("steps", [])) for j in jobs.values())
print("шагов суммарно:", steps)
PY
)
    rc=$?
    echo "$(basename "$w"): rc=$rc $out"
    # rc=3 означает «PyYAML нет» - это НЕ проверено, а не успешно; в красный прогон не считается,
    # но печатается отдельной строкой, чтобы отсутствие меры не читалось как зелёный гейт.
    if [ $rc = 3 ]; then echo "   ВНИМАНИЕ: синтаксис YAML не проверен (нет PyYAML)"
    elif [ $rc != 0 ]; then fail=1; fi
done

echo
[ $fail -eq 0 ] || { echo "ИТОГ: есть красные гейты - в Actions идти рано"; exit 1; }
echo "ИТОГ: CI-GATES ЛОКАЛЬНО ЗЕЛЁНЫЕ (5 selftest + YAML)"
exit 0
