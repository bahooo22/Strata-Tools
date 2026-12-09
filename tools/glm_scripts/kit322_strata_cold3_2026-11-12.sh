#!/usr/bin/env bash
# Холодный прогон Страты ПОСЛЕ того, как точка истины kit-all переехала с fa5544e2 на 0f37b86e.
#
# Зачем пересъёмка. Меры cold2 (старт 00:14) сняты деревом fa5544e2: носитель сборки уехал вперёд
# ПОСЛЕ замера, поэтому время, размеры и cuobjdump в них описывают не то дерево, из которого
# упаковщик берёт strata.exe и strata-q36.exe. Причина ровно одна - коммит-носитель, а не
# «прогон был тёплым».
#
# Почему прогон cold2 был холодным, несмотря на 22 компиляции в мере. Сама мера врала:
# Get-BuildWork отсчитывал окно «последние log_bytes байт» от конца файла, а после шага сборки в
# тот же лог дописывается ещё что-то - окно уезжало в середину чужой строки. Лог cold2 читается
# иначе: один баннер configure (смещение 3 506), одна последовательность [1/174]..[174/174], 160
# строк компиляции и 14 линковок, 165 объектов на диске. Правка в build_kit.ps1 (окно по
# абсолютному смещению шага) закрыта саботажем в selftest; здесь же полный разбор лога стоит
# отдельным контролем - мера обязана совпасть с логом, а не ссылаться на него.
#
# Каталог сборки НОВЫЙ (build-kit-cold3): Assert-FreshCache принимает только кэш этого же дерева,
# поэтому переиспользовать чужой нельзя даже ради скорости; каталог мер (-Out) тоже новый, потому
# что упаковка сносит свой stage рекурсивно и прежние сырые меры надо оставлять нетронутыми.
#
# Коды: 0 прогон зелёный, меры совпали с логом и дисками, носитель назван;
#       1 сборка пала, меры разошлись с логом/дисками или имя сборки не названо;
#       2 префлайт не прошёл - проверка не состоялась.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1 LC_ALL=C

R='C:/Projects/Strata-3060Ti'
SRC="$R/engine-kit-kitall"
BD="$SRC/build-kit-cold3"
OUT="$R/dist/gpu-infer-kit-strata-cold3"
GGML="$R/llama-3cf"
G='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session'
LOG="$G/kit322-strata-cold3.log"
PS='powershell.exe'
NINJA="$R/engine/.venv/Scripts/ninja.exe"
WANT_HEAD='0f37b86e'
WANT_BRANCH='kit-all'
# Полная холодная компиляция Страты под три архитектуры: 160 компиляций и 14 линковок в cold,
# столько же по полному разбору лога в cold2. Порог 150 - с запасом на один-два пропущенных
# объекта, но достаточно далёкий от дельты, чтобы дельта не прошла как «холод».
WANT_COMPILES=150

FAIL=0
[ -f "$SRC/CMakeLists.txt" ] || { echo "ОТКАЗ: нет исходников Страты в $SRC"; FAIL=1; }
[ -f "$R/harness/scripts/build_kit.ps1" ] || { echo "ОТКАЗ: нет build_kit.ps1"; FAIL=1; }
[ -d "$R/engine/.venv/Scripts" ] || { echo "ОТКАЗ: нет .venv (cmake/ninja берутся оттуда)"; FAIL=1; }
[ -x "$NINJA" ] || { echo "ОТКАЗ: нет $NINJA - генератор cmake есть Ninja, без него сборка не начнётся"; FAIL=1; }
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
HEAD=$(git -C "$SRC" rev-parse --short HEAD 2>/dev/null)
BRANCH=$(git -C "$SRC" rev-parse --abbrev-ref HEAD 2>/dev/null)
DIRTY=$(git -C "$SRC" status --porcelain 2>/dev/null | wc -l | tr -d ' ')
echo "  kit-all HEAD=$HEAD branch=$BRANCH грязных путей=$DIRTY (ожидаем $WANT_HEAD, $WANT_BRANCH и 0)"
[ "$HEAD" != "$WANT_HEAD" ] && { echo "ОТКАЗ: собираю не ту вершину носителя"; FAIL=1; }
[ "$BRANCH" != "$WANT_BRANCH" ] && { echo "ОТКАЗ: ветка носителя $BRANCH, ждали $WANT_BRANCH"; FAIL=1; }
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
tail -25 "$LOG" | sed 's/^/    /'

echo
echo "=== фактические входы конфигурации (из кэша, не из параметров) ==="
CACHE="$BD/CMakeCache.txt"
if [ -f "$CACHE" ]; then
  for k in STRATA_BUILD_TESTS STRATA_PORTABLE STRATA_GGML_DIR CMAKE_CUDA_ARCHITECTURES CMAKE_BUILD_TYPE CMAKE_HOME_DIRECTORY; do
    printf '  %s\n' "$(grep -m1 "^$k" "$CACHE" || echo "$k: нет строки")"
  done
  grep -m1 "^STRATA_BUILD_TESTS:BOOL=OFF" "$CACHE" > /dev/null \
    || { echo "  ПРОВАЛ: STRATA_BUILD_TESTS не OFF: собрали не комплектовую конфигурацию"; rc=1; }
  grep -m1 "^STRATA_PORTABLE:BOOL=ON" "$CACHE" > /dev/null \
    || { echo "  ПРОВАЛ: STRATA_PORTABLE не ON: комплект собирается без portable-ветки"; rc=1; }
  grep -m1 "^STRATA_GGML_DIR:PATH=$GGML$" "$CACHE" > /dev/null \
    || { echo "  ПРОВАЛ: ggml-дерево в кэше не $GGML - вход сборки не тот"; rc=1; }
  grep -m1 "^CMAKE_HOME_DIRECTORY:INTERNAL=$SRC$" "$CACHE" > /dev/null \
    || { echo "  ПРОВАЛ: кэш указывает на другое дерево (перенесённый кэш компилирует чужое)"; rc=1; }
else
  echo "  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет $CACHE"; rc=1
fi

echo
echo "=== что легло в меры, и совпадает ли мера с логом ==="
python -X utf8 - "$OUT" "$BD" "$WANT_HEAD" "$WANT_BRANCH" "$WANT_COMPILES" <<'PY'
import json, pathlib, re, sys

out, bd = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
want_head, want_branch, want_compiles = sys.argv[3], sys.argv[4], int(sys.argv[5])
bad = 0

BUILD = re.compile(r'(?im)^\s*\[\d+/\d+\] Building (?:CUDA|CXX|C) object')
LINK = re.compile(r'(?im)^\s*\[\d+/\d+\] Linking ')
CONF = re.compile(r'Build files have been written to')


def norm(p):
    return str(p).replace("\\", "/").rstrip("/").lower()


def load(name):
    for cand in (out / (name + ".partial.json"), out / (name + ".json")):
        if cand.is_file():
            print("носитель %s: %s" % (name, cand.name))
            return json.loads(cand.read_text(encoding="utf-8-sig")), cand
    print("ПРОВАЛ: нет ни %s.partial.json, ни %s.json в %s" % (name, name, out))
    return None, None


bm, bm_path = load("build-measure")
elf, _ = load("elf-proof")
if bm is None or elf is None:
    sys.exit(1)

e = bm.get("engines", {}).get("strata", {})
print("== build-measure (started %s, result %r)" % (bm.get("started"), bm.get("result")))
print("   strata: build_s=%s компиляций=%s линковок=%s kind=%r"
      % (e.get("build_s"), e.get("build_compiles"), e.get("build_links"), e.get("build_kind")))
print("   build_dir = %r" % e.get("build_dir"))
for field, want in (("commit", want_head), ("branch", want_branch)):
    got = e.get(field)
    print("   %-13s = %r (ждём %r)" % (field, got, want))
    if got != want:
        print("      ПРОВАЛ: мера сборки не называет носитель - приёмка комплекта не доказуема")
        bad += 1
if e.get("dirty_paths") != 0:
    print("   ПРОВАЛ: грязных путей в мере %r - собрано не из закоммиченного дерева"
          % e.get("dirty_paths"))
    bad += 1
if norm(e.get("build_dir", "")) != norm(bd):
    print("   ПРОВАЛ: мера снята в %r, а прогон заказан в %r" % (e.get("build_dir"), bd))
    bad += 1
if (e.get("build_compiles") or 0) < want_compiles:
    print("   ПРОВАЛ: компиляций %s при пороге %s - прогон не был холодным"
          % (e.get("build_compiles"), want_compiles))
    bad += 1

# Независимый разбор лога: мера обязана совпасть с полным счётом строк ninja, иначе окно меры
# снова врёт (в cold2 мера показала 22 при 160 в том же файле).
logs = sorted(out.glob("build-strata.log"))
if not logs:
    print("   ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет build-strata.log в %s - сверять меру нечем" % out)
    bad += 1
else:
    text = logs[0].read_bytes().decode("utf-8", "replace")
    c, l, conf = len(BUILD.findall(text)), len(LINK.findall(text)), len(CONF.findall(text))
    last = [ln for ln in text.splitlines() if ln.strip()][-1:]
    print("   лог %s: компиляций=%s линковок=%s баннеров configure=%s"
          % (logs[0].name, c, l, conf))
    if c != e.get("build_compiles") or l != e.get("build_links"):
        print("      ПРОВАЛ: мера (%s/%s) не совпала с логом (%s/%s)"
              % (e.get("build_compiles"), e.get("build_links"), c, l))
        bad += 1
    # Один баннер = один прогон в файле; два означали бы склейку вечеров, и счёт перестал бы
    # относиться к этому прогону.
    if conf != 1:
        print("      ПРОВАЛ: баннеров configure %d, ждали 1 - в логе больше одного прогона" % conf)
        bad += 1
    if not last or "Linking" not in last[0]:
        print("      ПРОВАЛ: лог не заканчивается линковкой (%r) - сборка не дошла до бинарников"
              % (last[0] if last else ""))
        bad += 1

disk = {}
for f in ("strata.exe", "strata-q36.exe"):
    q = bd / f
    disk[f] = q.stat().st_size if q.is_file() else None
print("   файлы поставки сейчас на диске: %s" % disk)

print("== elf-proof")
for b in elf.get("binaries", []):
    k = str(b.get("label") or b.get("name"))
    q = pathlib.Path(str(b.get("path", "")).replace("\\", "/"))
    on = q.stat().st_size if q.is_file() else None
    per = b.get("cubin_per_arch") or {}
    prov = b.get("proven_by") or {}
    print("   %-12s bytes=%-12s disk=%-12s elf=%s ptx=%s proven_by=%s"
          % (k, b.get("bytes"), on, b.get("elf_entries"), b.get("ptx_entries"), prov))
    if on is None:
        print("      ПРОВАЛ: %s: файла поставки нет на диске" % k)
        bad += 1
    elif int(b.get("bytes") or -1) != on:
        print("      ПРОВАЛ: %s: мера=%s диск=%s" % (k, b.get("bytes"), on))
        bad += 1
    if not b.get("carries_cuda"):
        print("      ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s помечен как несущий ноль CUDA - свёрка не о нём" % k)
        bad += 1
    for f in ("rc_list_elf", "rc_list_ptx"):
        if b.get(f) != 0:
            print("      ПРОВАЛ: %s: %s=%s - cuobjdump не отработал" % (k, f, b.get(f)))
            bad += 1
    if not per:
        print("      ПРОВАЛ: %s: пустой cubin_per_arch - архитектурное доказательство отсутствует" % k)
        bad += 1
    # Крыши комплекта: 86 и 89 закрываются базовым тегом, для 120 cubin живёт только в
    # суффиксной форме sm_120a - это доказывает сам map proven_by, его и читаем.
    for roof in elf.get("want_archs") or ("86", "89", "120"):
        if roof not in prov:
            print("      ПРОВАЛ: %s: крыша %s не закрыта ни одним cubin'ом" % (k, roof))
            bad += 1

sys.exit(1 if bad else 0)
PY
rc2=$?
echo "  сверка rc=$rc2"

if [ $rc -eq 0 ] && [ $rc2 -eq 0 ]; then
  echo
  echo "ВЕРДИКТ: сборка Страты снята деревом $WANT_HEAD холодно, мера совпала с логом и дисками."
  echo "        дальше: merge_kit_measures обязан взять STRATA_OUT из $OUT."
  exit 0
fi
echo
echo "ВЕРДИКТ: сборка не принята (сборка rc=$rc, сверка rc=$rc2) - в merge идти нельзя."
if [ $rc -ne 0 ]; then
  exit 1
fi
exit 1
