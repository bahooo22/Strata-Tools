#!/usr/bin/env bash
# Два замера для задачи #348.
# 1) Самоконтроль build_kit.ps1 -SelfTest (метка холодности, отбор прежних мер, CI-пригодность).
# 2) Что реально делает windows-консоль с русской строкой python-гейта без PYTHONIOENCODING:
#    без замера комментарий в workflow был бы обещанием, а не фактом.
set -u
cd /c/Projects/Strata-3060Ti/engine || exit 9

echo "=== 1. build_kit.ps1 -SelfTest ==="
pwsh -NoProfile -NonInteractive -File packaging/kit/ci/build_kit.ps1 -SelfTest 2>&1 | tail -45
echo "rc(selftest pipeline)=${PIPESTATUS[0]}"

echo
echo "=== 2. кириллица в stdout python на этой машине ==="
PY=python
"$PY" -c "import sys; print('stdout=', sys.stdout.encoding, 'utf8_mode=', sys.flags.utf8_mode)"
echo "--- без PYTHONIOENCODING/PYTHONUTF8, вывод в файл (как в Actions: шаг читает pipe) ---"
env -u PYTHONIOENCODING -u PYTHONUTF8 "$PY" -c "print('приёмка комплекта')" > /tmp/enc_off.txt 2> /tmp/enc_off.err
rc_off=$?
echo "rc=$rc_off"
echo "байты вывода: $(wc -c < /tmp/enc_off.txt)"
echo "stderr: $(wc -c < /tmp/enc_off.err) Б"
[ -s /tmp/enc_off.err ] && head -3 /tmp/enc_off.err
od -An -tx1 /tmp/enc_off.txt | head -2
echo "--- с PYTHONIOENCODING=utf-8 и PYTHONUTF8=1 ---"
PYTHONIOENCODING=utf-8 PYTHONUTF8=1 "$PY" -c "print('приёмка комплекта')" > /tmp/enc_on.txt 2> /tmp/enc_on.err
rc_on=$?
echo "rc=$rc_on байты вывода: $(wc -c < /tmp/enc_on.txt) stderr: $(wc -c < /tmp/enc_on.err) Б"
od -An -tx1 /tmp/enc_on.txt | head -2
echo "вердикт: off rc=$rc_off on rc=$rc_on"
