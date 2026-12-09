#!/bin/bash
# Мера отказов сборки комплекта: каждый битый вход обязан дать rc=2 и читаемую по-русски причину.
#
#   bash glm/scripts/kit_refusal_gate_2026-11-11.sh
#
# Код возврата снимается СРАЗУ после powershell, без пайпа: в `cmd | tail` rc принадлежит tail, и
# именно так один прогон уже выглядел зелёным при отказе. Вывод логируется в файл и читается оттуда,
# поэтому заодно меряется, что русское сообщение дошло UTF-8, а не OEM-страницей.
#
# rc: 0 - все отказы на месте, 1 - хоть один не совпал или причина нечитаема.
set -u

ROOT="${ROOT:-C:/Projects/Strata-3060Ti}"
PS="harness/scripts/build_kit.ps1"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

fails=0

# один прогон: ожидаемый rc и ожидаемое подстрока в причине
check() {
    local name="$1" want_rc="$2" want_text="$3"
    shift 3
    local rc text
    (cd "$ROOT" && powershell -NoProfile -ExecutionPolicy Bypass -File "$PS" "$@") > "$TMP/out" 2>&1
    rc=$?
    text=$(iconv -f UTF-8 -t UTF-8 "$TMP/out" 2>/dev/null || true)
    if [ "$rc" != "$want_rc" ]; then
        echo "FAIL $name: ждали rc=$want_rc, получили rc=$rc"
        echo "     вывод: $(head -c 200 "$TMP/out")"
        fails=$((fails + 1))
        return
    fi
    if [ -z "$text" ]; then
        echo "FAIL $name: вывод не декодируется как UTF-8 (кракозябры вместо причины)"
        fails=$((fails + 1))
        return
    fi
    case "$text" in
        *"$want_text"*) ;;
        *) echo "FAIL $name: в причине нет подстроки «$want_text»"; echo "     вывод: $(head -c 200 "$TMP/out")"
           fails=$((fails + 1)); return ;;
    esac
    echo "PASS $name (rc=$rc): $(printf '%s' "$text" | grep -m1 "$want_text" | head -c 160)"
}

check "пустой список архов"      2 "пустой список архитектур" -Arch ";"
check "архов, не похож на номер" 2 "не похожа на номер"        -Arch "99x"
check "нет CUDA"                  2 "nvcc.exe"                  -Cuda "X:\\нет-такого-пути"
check "нет Visual Studio"         2 "vcvars64.bat"              -Vs "X:\\нет-такого-пути"
check "нет дерева llama"          2 "llama.cpp"                 -Engines llama -LlamaSrc "X:\\нет-дерева"
check "арха с мусорным хвостом" 2 "не похожа на номер"        -Arch "86x"
check "каталог вывода на несуществующем диске" 2 "каталог вывода" -Out "X:\\нет-такого-пути"

total=7
echo "комплект отказов: $((total - fails))/$total"
[ "$fails" -eq 0 ] || exit 1
exit 0
