#!/bin/bash
# Приёмка пяти самоконтролей CI-скриптов комплекта после точечных правок (задача #343).
# Гоняет каждый selftest отдельно, печатает rc сразу после меры и сводку.
# Ничего не собирает и не трогает железо - только самоконтроли без тулчейна.
# Коды: 0 - все самоконтроли зелёные, 1 - хотя бы один упал, 2 - сам прогон не состоялся.

set -u
CI=/c/Projects/Strata-3060Ti/engine/packaging/kit/ci
SCAN=/e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/kit322_ci_scan_2026-11-12.sh
cd "$CI" || exit 2

for need in build_kit.ps1 pack_kit.ps1 install_cuda_redist.ps1 patch_markers.py verify_zip.sh; do
    [ -f "$need" ] || { echo "ОТКАЗ: нет $need - прогон не состоялся"; exit 2; }
done
command -v pwsh >/dev/null 2>&1 || { echo "ОТКАЗ: нет pwsh на стенде - самоконтроли не запустить"; exit 2; }
PY="${PYTHON:-python}"
command -v "$PY" >/dev/null 2>&1 || { echo "ОТКАЗ: нет python ($PY) - прогон не состоялся"; exit 2; }

ok=0; bad=0
run() {
    local label="$1"; shift
    "$@" >/tmp/kit322_selftest_out.txt 2>&1
    local rc=$?
    if [ $rc -eq 0 ]; then
        ok=$((ok + 1)); printf '  ok   %-34s rc=0\n' "$label"
    else
        bad=$((bad + 1)); printf '  FAIL %-34s rc=%s\n' "$label" $rc
    fi
    tail -2 /tmp/kit322_selftest_out.txt | sed 's/^/       /'
}

run "build_kit -SelfTest"         pwsh -NoProfile -File ./build_kit.ps1 -SelfTest
run "pack_kit -SelfTest"          pwsh -NoProfile -File ./pack_kit.ps1 -SelfTest
run "install_cuda_redist -SelfTest" pwsh -NoProfile -File ./install_cuda_redist.ps1 -SelfTest
run "patch_markers --selftest"    "$PY" -X utf8 ./patch_markers.py --selftest
run "verify_zip --selftest"       bash ./verify_zip.sh --selftest

echo "самоконтроли CI-скриптов: ok=$ok bad=$bad"
[ $((ok + bad)) -eq 5 ] || { echo "ИТОГ: прогонов $((ok + bad)) вместо 5 - мера не состоялась"; exit 2; }

echo
echo "=== leakcheck по семи файлам ci/ ==="
bash "$SCAN" "$CI"/build_kit.ps1 "$CI"/pack_kit.ps1 "$CI"/patch_markers.py \
              "$CI"/kit_dll_deps.py "$CI"/install_cuda_redist.ps1 "$CI"/verify_zip.sh \
              "$CI"/patch-markers.json
scan=$?
echo "rc(scan)=$scan"
[ $bad -eq 0 ] && [ $scan -eq 0 ] || { echo "ИТОГ: есть падения"; exit 1; }
echo "SELFTEST GATE OK"
exit 0
