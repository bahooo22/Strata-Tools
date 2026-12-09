#!/bin/bash
# Сверка интерфейса: флаги, которые передают workflow автоматики, против параметров, реально
# объявленных в CI-скриптах. Зелёный прогон в Actions стоит ~47 минут машинного времени и аппрува
# мейнтейнера, поэтому опечатку в имени флага дешевле поймать здесь, чем в логе сборки.
# Вызов: kit322_ci_iface_audit_2026-11-12.sh
# Коды: 0 - все флаги объявлены, 1 - есть необъявленные, 2 - вход не прочитан (проверка не состоялась).
set -u

ENG=/c/Projects/Strata-3060Ti/engine
LK=/c/Projects/Strata-3060Ti/llama-kit
CI=$ENG/packaging/kit/ci
WF=("$ENG/.github/workflows/kit-build.yml" "$ENG/.github/workflows/kit-release.yml" \
    "$LK/.github/workflows/kit-build-cuda.yml")

PS1=(build_kit.ps1 pack_kit.ps1 install_cuda_redist.ps1)
PY=(patch_markers.py kit_dll_deps.py)
SH=verify_zip.sh

# --- параметры скриптов: только объявленные, а не все слова файла ------------------------------
ps_declared() { # ps1 -> список -Xxx из блока param(...) первых 80 строк (и switch, и string)
    local f="$CI/$1"
    [ -s "$f" ] || { echo "ОТКАЗ: нет или пуст $f"; exit 2; }
    head -80 "$f" | tr -d '' | grep -oE '\][[:space:]]*\$[A-Za-z_][A-Za-z0-9_]*' | sed 's/.*\$//; s/^/-/' \
        | sort -u | tr '\n' ' '
}
py_declared() { # .py -> список --xxx из add_argument
    local f="$CI/$1"
    [ -s "$f" ] || { echo "ОТКАЗ: нет или пуст $f"; exit 2; }
    tr -d '' < "$f" | grep -oE '"--[a-z][a-z0-9_-]*"' | tr -d '"' | sort -u | tr '\n' ' '
}
sh_declared() {
    local f="$CI/$SH"
    [ -s "$f" ] || { echo "ОТКАЗ: нет или пуст $f"; exit 2; }
    { tr -d '' < "$f" | grep -oE '\-\-[a-z][a-z0-9_-]*'; echo --selftest; } | sort -u | tr '\n' ' '
}

declare -A PARAMS
for p in "${PS1[@]}";  do PARAMS[$p]="$(ps_declared "$p")"; done
for p in "${PY[@]}";   do PARAMS[$p]="$(py_declared "$p")"; done
PARAMS[$SH]="$(sh_declared)"

echo "=== объявления (мера по каждому носителю) ==="
empty=0
for k in "${!PARAMS[@]}"; do
    n=$(tr ' ' '\n' <<<"${PARAMS[$k]}" | grep -c '[^[:space:]]')
    printf '  %-24s параметров %s\n' "$k" "$n"
    [ "$n" -gt 0 ] || empty=$((empty+1))
done
[ $empty -eq 0 ] || { echo "ОТКАЗ: у $empty носителей список пуст - интерфейс не прочитан"; exit 2; }

# Маска в списке служебных одна - -D[A-Z]* (ключи cmake: -DSTRATA_GGML_DIR, -DCMAKE_...). Она обязана
# быть регистроточной: plain -D* проглатывал бы объявленный параметр -Dir из pack_kit.ps1, и мера
# молча теряла бы его опечатки. Контроль: ни один объявленный параметр не должен под маску попадать.
for k in "${!PARAMS[@]}"; do
    for p in ${PARAMS[$k]}; do
        case "$p" in
            -D[A-Z]*) echo "ОТКАЗ: $k объявляет $p, а -D[A-Z]* числится служебным - мера нечестная"; exit 2 ;;
        esac
    done
done

# --- что передают workflow ----------------------------------------------------------------------
# Вызов: kit322_ci_iface_audit_2026-11-12.sh [--selftest]
# --selftest прогоняет ту же логику на посаданных дефектах: опечатка флага (ждём rc=1 и ровно одну
# находку), отсутствие -File и пустой файл (ждём rc=2 = «проверка не состоялась»). Без этого зелёный
# прогон неотличим от меры, которая ничего не сверяет.
run_audit() {
echo "=== сверка флагов из workflow ==="
bad=0; checked=0; svc=0
for w in "$@"; do
    [ -s "$w" ] || { echo "ОТКАЗ: нет или пуст $w"; exit 2; }
    echo "-- $(basename "$w")"
    # Токены берём разрезанием на слова: прежняя попытка вырезать регуляркой с «предыдущим
    # разделителем» печатала сам разделитель, вторая grep не находила ни одного флага и мера
    # выдавала зелёный на пустом входе (поймано саботаж-контролем ниже).
    # tr обязана быть вызвана ДВУМЯ аргументами: `tr -s SET1` только сжимает повторы символов из
    # SET1 и ничего не заменяет на перевод строки, поэтому токены не разделяются вовсе.
    flags=$(tr -d '\r' < "$w" | grep -v '^[[:space:]]*#' \
        | tr -s " \t\"'(),=\`" '\n' | grep -E -e '^--?[A-Za-z][A-Za-z0-9_-]*$' | sort -u)
    nf=$(tr ' ' '\n' <<<"$flags" | grep -c '[^[:space:]]')
    echo "   флагов в теле файла: $nf"
    [ "$nf" -gt 0 ] || { echo "ОТКАЗ: в $w не найдено ни одного флага - сверка не состоялась"; exit 2; }
    # Контроль заведомого: -File (pwsh-вызов скрипта) обязан быть в выборке, иначе выборка пустая
    # или резается неверно.
    grep -qx -- "-File" <<<"$flags" || { echo "ОТКАЗ: резка токенов не нашла -File - мера сломана"; exit 2; }
    # Классы токенов: (1) флаги наших CI-скриптов - сверяются с объявлениями выше; (2) заведомо
    # чужие (хост pwsh, операторы, параметры cmdlet, gh, cmake -D) - каждый либо точный элемент
    # закрытого списка, либо требует доказательства, что владеющая команда есть в этом файле;
    # (3) остальное - находка. Пропущенные токены печатаются списком с причиной, поэтому настоящий
    # флаг не может спрятаться во втором классе.
    svc_list=""
    for f in $flags; do
        why=""
        case "$f" in
            -File|-NoProfile|-NonInteractive) why="хост pwsh" ;;
            -D[A-Z]*) why="cmake -D" ;;
            -latest|-find) grep -q -- 'vswhere' "$w" && why="vswhere" ;;
            -First) grep -q -- 'Select-Object' "$w" && why="параметр Select-Object" ;;
            --clobber) grep -q -- 'gh release upload' "$w" && why="флаг gh" ;;
            -eq|-ne|-not|-and|-or|-lt|-gt|-like|-match|-is|-join|-z|-f|-e|-o|-n|-q|-c|-j)
                why="оператор pwsh/bash" ;;
        esac
        if [ -n "$why" ]; then
            svc=$((svc+1)); svc_list="$svc_list$f ($why), "
            continue
        fi
        owner=""
        for k in "${!PARAMS[@]}"; do
            if tr ' ' '\n' <<<"${PARAMS[$k]}" | grep -qx -- "$f"; then owner="$k"; break; fi
        done
        if [ -n "$owner" ]; then
            echo "   ok: $f -> $owner"; checked=$((checked+1))
        else
            echo "   ?: $f - ни в одном носителе"; bad=$((bad+1))
        fi
    done
    echo "   служебные: ${svc_list%, }"
done
echo
echo "флагов сверено: $checked, без носителя: $bad, служебных пропущено: $svc"
[ $bad -eq 0 ] || { echo "ИТОГ: есть флаги, которых нет в интерфейсах скриптов"; return 1; }
echo "ИТОГ: INTERFACE AUDIT OK (flags=$checked, bad=0)"
return 0
}

if [ "${1:-}" = "--selftest" ]; then
    tmp=$(mktemp -d) || { echo "ОТКАЗ: mktemp не дал каталог"; exit 2; }
    fails=0
    # (а) опечатка в настоящем флаге: -StrataSrc -> -StrataSrcq, ждём rc=1 и ровно одну находку.
    sed 's/-StrataSrc/-StrataSrcq/g' "${WF[0]}" > "$tmp/typo.yml"
    out=$(run_audit "$tmp/typo.yml"); rc=$?
    n=$(grep -c '^   ?: ' <<<"$out")
    if [ "$rc" = 1 ] && [ "$n" = 1 ] && grep -q -- '-StrataSrcq' <<<"$out"; then
        echo "саботаж (а) опечатка флага: rc=1, находок=1 - мера красная"
    else
        echo "ПРОВАЛ (а): rc=$rc находок=$n"; fails=$((fails+1)); echo "$out"
    fi
    # (б) сломанная резка: -File исчезает из выборки - обязан сработать контроль заведомого токена.
    sed 's/-File/-Fila/g' "${WF[0]}" > "$tmp/nofile.yml"
    out=$(run_audit "$tmp/nofile.yml"); rc=$?
    if [ "$rc" = 2 ]; then echo "саботаж (б) нет -File: rc=2 - «проверка не состоялась»"
    else echo "ПРОВАЛ (б): rc=$rc (ожидался 2)"; fails=$((fails+1)); echo "$out"; fi
    # (в) пустой по флагам вход (один комментарий): обязан дать rc=2, а не зелёный.
    printf '# только комментарий, флагов нет\n' > "$tmp/empty.yml"
    out=$(run_audit "$tmp/empty.yml"); rc=$?
    if [ "$rc" = 2 ]; then echo "саботаж (в) пустой вход: rc=2 - «проверка не состоялась»"
    else echo "ПРОВАЛ (в): rc=$rc (ожидался 2)"; fails=$((fails+1)); echo "$out"; fi
    # (г) эталон: тот же файл без посадки дефекта обязан дать rc=0 - иначе красное от любого текста.
    cp "${WF[0]}" "$tmp/ref.yml"
    out=$(run_audit "$tmp/ref.yml"); rc=$?
    if [ "$rc" = 0 ]; then echo "саботаж (г) эталон без дефекта: rc=0"
    else echo "ПРОВАЛ (г): rc=$rc (ожидался 0)"; fails=$((fails+1)); echo "$out"; fi
    rm -rf "$tmp"
    [ $fails -eq 0 ] || { echo "ИТОГ: САБОТАЖ-КОНТРОЛЬ НЕ ПРОЙДЕН ($fails)"; exit 1; }
    echo "ИТОГ: SELFTEST OK (4/4)"
    exit 0
fi

echo
run_audit "${WF[@]}" || exit 1
exit 0
