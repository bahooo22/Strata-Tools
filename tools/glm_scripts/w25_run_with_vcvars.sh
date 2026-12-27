#!/usr/bin/env bash
# Обёртка запуска готового exe из Git Bash с подъёмом MSVC-окружения: без vcvars64 strata.exe падает
# на 0xC0000135 / RC=127 ("api-ms-win-crt-locale-l1-1-0.dll: cannot open shared object file").
# usage: w25_run_with_vcvars.sh EXE [АРГУМЕНТЫ...]
# Логи не пишет - stdout/stderr остаются на вызывающей стороне; RC печатает последней строкой.
set -u
VS="${VS:-F:/Program Files/Microsoft Visual Studio/18/Professional}"
BAT="$(mktemp -t vcvars-XXXX.bat)"
printf '@echo off\r\ncall "%s\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul 2>&1\r\nset\r\n' "$VS" > "$BAT"
env_file="$(mktemp -t vcvars-env-XXXX.txt)"
cmd //c "$(cygpath -w "$BAT")" > "$env_file" 2>&1
rc=$?
if [ ! -s "$env_file" ]; then
    echo "VCVARS_EMPTY=1 rc=$rc"
    exit 3
fi
while IFS= read -r line; do
    case "$line" in
        INCLUDE=*|LIB=*|LIBPATH=*|WindowsSdkDir=*|UCRTVersion=*|VCToolsInstallDir=*|WindowsSDKVersion=*)
            export "${line%%=*}=${line#*=}" ;;
    esac
done < "$env_file"
export PATH="$(dirname "$1"):$PATH"
for d in "$VS/VC/Redist/MSVC"/*/x64; do [ -d "$d" ] && export PATH="$d:$PATH"; done
echo "VCVARS_RC=$rc EXE=$1"
"$@"
rc=$?
echo "RC=$rc"
rm -f "$BAT"
exit $rc
