#!/usr/bin/env bash
# Холодный прогон Страты под комплект ПОСЛЕ мержа main -> kit-all (вершина fa5544e2).
#
# Почему переснимаем. Мера 17:48/18:28 снята с дерева kit-all=56d4e078, а мерж дал fa5544e2 в
# 19:2x: носитель сборки изменился ПОСЛЕ замера, поэтому elf-доказательство, размеры и время
# сборки описывают не то дерево, из которого упаковщик берёт strata.exe и strata-q36.exe.
# Сшивать числа нельзя - нужен прогон текущим деревом, и все три меры обязаны описывать ОДНУ и
# ту же конфигурацию.
#
# Каталог сборки НОВЫЙ (build-kit-cold2), а не прежний build-kit-cold: прежний остаётся как
# свидетельство замеров 17:48, а cold-время имеет смысл мерить только на пустом кэше -
# Assert-FreshCache принимает только кэш этого же дерева, поэтому переиспользовать чужой кэш
# нельзя даже ради скорости.
#
# ggml-дерево передаётся только абсолютным путём: относительный "-GgmlDir llama.cpp" мера записала
# ровно как в параметре, лог прогона упаковщик снёс вместе со stage, и восстановить фактический
# вход стало нечем (проверено на прогоне 06:23).
#
# Коды: 0 прогон зелёный и меры на месте, 1 сборка упала, 2 префлайт не прошёл (проверка не
# состоялась).
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1 LC_ALL=C

R='C:/Projects/Strata-3060Ti'
SRC="$R/engine-kit-kitall"
BD="$SRC/build-kit-cold2"
OUT="$R/dist/gpu-infer-kit-strata-cold2"
GGML="$R/llama-3cf"
G='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
LOG="$G/kit322-strata-cold2.log"
PS='powershell.exe'
WANT_HEAD='fa5544e2'

FAIL=0
[ -f "$SRC/CMakeLists.txt" ] || { echo "ОТКАЗ: нет исходников Страты в $SRC"; FAIL=1; }
[ -f "$R/harness/scripts/build_kit.ps1" ] || { echo "ОТКАЗ: нет build_kit.ps1"; FAIL=1; }
[ -d "$R/engine/.venv/Scripts" ] || { echo "ОТКАЗ: нет .venv (cmake/ninja берутся оттуда)"; FAIL=1; }
TI="$GGML/ggml/src/ggml-cuda/template-instances"
if [ -d "$TI" ]; then
  echo "  ggml-дерево: $GGML (HEAD $(git -C "$GGML" rev-parse --short HEAD), q2_k=$(ls "$TI" | grep -c q2_k))"
  [ "$(ls "$TI" | grep -c q2_k)" -ge 1 ] || { echo "ОТКАЗ: в $TI нет q2_k - сборка откажет на generate"; FAIL=1; }
else
  echo "ОТКАЗ: нет ggml-дерева $GGML"; FAIL=1
fi
mkdir -p "$G"
[ -e "$BD" ] && { echo "ОТКАЗ: $BD уже существует - cold-замер на перенесённом кэше не имеет смысла"; FAIL=1; }
[ -e "$OUT" ] && { echo "ОТКАЗ: $OUT уже существует - сырые меры не перезаписываем"; FAIL=1; }
HEAD=$(git -C "$SRC" rev-parse --short HEAD)
DIRTY=$(git -C "$SRC" status --porcelain | wc -l | tr -d ' ')
echo "  kit-all HEAD=$HEAD грязных путей=$DIRTY (ожидаем $WANT_HEAD и 0)"
[ "$HEAD" != "$WANT_HEAD" ] && { echo "ОТКАЗ: собираю не ту вершину носителя"; FAIL=1; }
[ "$DIRTY" != "0" ] && { echo "ОТКАЗ: в точке истины kit-all есть незакоммиченные правки - мера сняла бы не то дерево"; FAIL=1; }
[ "$FAIL" -ne 0 ] && { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: префлайт не прошёл"; exit 2; }

echo
echo "=== сборка: тесты ВЫКЛЮЧЕНЫ, portable ВКЛЮЧЕН, arch 86;89;120 ==="
start=$(date +%s)
"$PS" -NoProfile -ExecutionPolicy Bypass -File "$R/harness/scripts/build_kit.ps1" \
  -Engines strata -StrataSrc "$SRC" -StrataBuildDir "$BD" -GgmlDir "$GGML" -Out "$OUT" > "$LOG" 2>&1
rc=$?
end=$(date +%s)
echo "  rc=$rc  настенное время прогона: $((end - start)) с  (лог $LOG)"
tail -30 "$LOG" | sed 's/^/    /'

echo
echo "=== фактические входы конфигурации (из кэша, не из параметров) ==="
CACHE="$BD/CMakeCache.txt"
if [ -f "$CACHE" ]; then
  for k in STRATA_BUILD_TESTS STRATA_PORTABLE STRATA_GGML_DIR CMAKE_HOME_DIRECTORY; do
    printf '  %s\n' "$(grep -m1 "^$k" "$CACHE" || echo "$k: нет строки")"
  done
  grep -m1 "^STRATA_BUILD_TESTS:BOOL=OFF" "$CACHE" > /dev/null \
    && echo "  тесты выключены - конфигурация комплекта" \
    || { echo "  ПРОВАЛ: STRATA_BUILD_TESTS не OFF: собрали не комплектовую конфигурацию"; rc=1; }
  grep -m1 "^STRATA_GGML_DIR:PATH=$GGML$" "$CACHE" > /dev/null \
    && echo "  ggml-дерево совпало с запрошенным" \
    || { echo "  ПРОВАЛ: ggml-дерево в кэше не $GGML - вход сборки не тот"; rc=1; }
else
  echo "  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет $CACHE"; rc=1
fi

echo
echo "=== что легло в меры ==="
python -X utf8 - "$OUT" "$BD" <<'PY'
import json, pathlib, sys
out, bd = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
bad = 0


def resolve(base):
    for nm in (base + ".json", base + ".partial.json"):
        p = out / nm
        if p.is_file():
            return p
    return None


paths = {}
for base in ("build-measure", "elf-proof"):
    p = resolve(base)
    if p is None:
        print("ПРОВАЛ: нет ни %s.json, ни %s.partial.json в %s" % (base, base, out)); bad += 1
        continue
    paths[base] = p
    print("носитель %s: %s" % (base, p.name))
    d = json.loads(p.read_text(encoding="utf-8-sig"))
    print("== %s (started %s, result %r)" % (base, d.get("started"), d.get("result")))
    if base == "build-measure":
        e = d.get("engines", {}).get("strata", {})
        print("   strata: build_s=%s компиляций=%s линковок=%s build_dir=%s"
              % (e.get("build_s"), e.get("build_compiles"), e.get("build_links"), e.get("build_dir")))
        if e.get("build_compiles") == 0:
            print("   ПРОВАЛ: ноль компиляций - прогон up-to-date, cold-время ничего не меряет")
            bad += 1
    for b in d.get("binaries", []):
        k = b.get("label") or b.get("name")
        print("   %-12s bytes=%-12s archs=%s" % (k, b.get("bytes"), b.get("arch_codes") or b.get("archs")))
if not bad:
    deps = {}
    for f in ("strata.exe", "strata-q36.exe"):
        q = bd / f
        deps[f] = q.stat().st_size if q.is_file() else None
    print("   файлы поставки сейчас на диске: %s" % deps)
    d = json.loads(paths["elf-proof"].read_text(encoding="utf-8-sig"))
    off = [(b.get("label") or b.get("name"), b.get("bytes"),
            deps.get(str(b.get("path", "")).replace("\\", "/").rstrip("/").split("/")[-1]))
           for b in d.get("binaries", [])]
    for k, m, f in off:
        if f is None:
            print("   ПРОВАЛ: %s: файла поставки нет на диске" % k); bad += 1
        elif int(m) != int(f):
            print("   ПРОВАЛ: %s мера=%s диск=%s" % (k, m, f)); bad += 1
    if not off:
        print("   ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в elf-мере ни одной записи - сверять нечего"); bad += 1
sys.exit(1 if bad else 0)
PY
rc2=$?
echo "  сверка rc=$rc2"

if [ $rc -eq 0 ] && [ $rc2 -eq 0 ]; then
  echo "=== COLD-ПРОГОН СТРАТЫ (2) ЗЕЛЁНЫЙ: меры и байты поставки из одного прогона деревом $WANT_HEAD ==="
  exit 0
fi
echo "=== ПРОВЕРКА НЕ СОСТОЯЛАСЬ ИЛИ СБОРКА ПАЛА: build rc=$rc, сверка rc=$rc2 ==="
exit 2
