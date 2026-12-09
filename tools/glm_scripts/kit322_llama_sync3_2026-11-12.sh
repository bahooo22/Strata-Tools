#!/usr/bin/env bash
# Полный пересъём llama-меры комплекта после мержа kit-all-sync на origin/master (c8b1899f9).
#
# Почему полный, а не дельта-прогон. В отчёте комплекта build_s - это время сборки под три
# архитектуры, и Get-PrevBuild честно подставляет прежнюю полную компиляцию, когда прогон ничего
# не компилировал. Дельта после мержа (несколько файлов tools/server) дала бы метку «полная
# компиляция» на времени в пару минут: читатели приняли бы 300 с за цену сборки 86;89;120.
# Поэтому каталог очищается `ninja -t clean` и компилируется заново тем же деревом-носителем.
#
# Каталог остаётся прежним (llama-kit/build-kit-cold): Assert-FreshCache принимает только кэш этого
# же дерева, а новый каталог означал бы ещё ~700 МБ на диске, где свободно 24 ГБ. Меры прошлого
# прогона от этого не теряются: они зафиксированы снимком kit-measures-input-3 по sha256, и чистка
# кэша их не отменяет. Новый каталог мер (-Out) и новый снимок (-4) нужны ровно по той же причине,
# по которой не правятся прежние: упаковка сносит свой stage рекурсивно.
#
# Коды: 0 прогон зелёный, конфигурация комплектовая, коммит-носитель назван в мере;
#       1 сборка пала, меры разошлись с дисками, или имя сборки не названо;
#       2 префлайт не прошёл - проверка не состоялась.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1 LC_ALL=C

R='C:/Projects/Strata-3060Ti'
SRC="$R/llama-kit"
BD="$SRC/build-kit-cold"
OUT="$R/dist/gpu-infer-kit-llama-sync3"
SNAP='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session/kit-measures-input-4'
G='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session'
LOG="$G/kit322-llama-sync3.log"
NINJA="$R/engine/.venv/Scripts/ninja.exe"
PS='powershell.exe'
WANT_HEAD='c8b1899f9'
WANT_BRANCH='kit-all-sync'

FAIL=0
[ -f "$SRC/CMakeLists.txt" ] || { echo "ОТКАЗ: нет дерева llama.cpp в $SRC"; FAIL=1; }
[ -f "$R/harness/scripts/build_kit.ps1" ] || { echo "ОТКАЗ: нет build_kit.ps1"; FAIL=1; }
[ -x "$NINJA" ] || { echo "ОТКАЗ: нет $NINJA (чистка кэша невозможна)"; FAIL=1; }
[ -f "$BD/build.ninja" ] || { echo "ОТКАЗ: $BD не сконфигурирован - чистить нечего"; FAIL=1; }
[ -e "$OUT" ] && { echo "ОТКАЗ: $OUT уже существует - сырые меры прошлого прогона не перезаписываем"; FAIL=1; }
[ -e "$SNAP" ] && { echo "ОТКАЗ: $SNAP уже существует - снимок должен быть новым"; FAIL=1; }
HEAD=$(git -C "$SRC" rev-parse --short HEAD)
BRANCH=$(git -C "$SRC" rev-parse --abbrev-ref HEAD)
DIRTY=$(git -C "$SRC" status --porcelain | wc -l | tr -d ' ')
echo "  llama-kit HEAD=$HEAD ($BRANCH) грязных путей=$DIRTY (ждём $WANT_HEAD на $WANT_BRANCH и 0)"
[ "$HEAD" != "$WANT_HEAD" ] && { echo "ОТКАЗ: собираю не ту вершину"; FAIL=1; }
[ "$BRANCH" != "$WANT_BRANCH" ] && { echo "ОТКАЗ: сборка идёт не из ветки-носителя комплекта"; FAIL=1; }
[ "$DIRTY" != "0" ] && { echo "ОТКАЗ: в дереве носителя есть незакоммиченные правки"; FAIL=1; }
grep -q "^CMAKE_HOME_DIRECTORY:INTERNAL=$SRC" "$BD/CMakeCache.txt" \
  || { echo "ОТКАЗ: кэш сборки указывает не на $SRC"; FAIL=1; }
for k in GGML_CUDA:BOOL=ON LLAMA_BUILD_TESTS:BOOL=OFF "CMAKE_CUDA_ARCHITECTURES:UNINITIALIZED=86;89;120"; do
  grep -q "^$k\$" "$BD/CMakeCache.txt" || { echo "ОТКАЗ: в кэше нет $k - конфигурация не комплектовая"; FAIL=1; }
done
[ "$FAIL" -ne 0 ] && { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: префлайт не прошёл"; exit 2; }

echo
echo "=== очистка кэша: $BD ==="
"$NINJA" -C "$BD" -t clean
rc=$?
# Считать обязан только объекты компиляции носителя. `ninja -t clean` не трогает пробы
# компиляторов CMake (CMakeFiles/4.4.3, ShowIncludes) и объект теста, оставшийся от configure с
# LLAMA_BUILD_TESTS=ON: прежняя мерка «ноль .obj вообще» краснела на 6 таких файлах, хотя дерево
# сборки было чистым.
LEFT=$(find "$BD" -path '*/CMakeFiles/*.dir/*.obj' 2>/dev/null | grep -vc '/tests/CMakeFiles/' || true)
echo "  rc=$rc, объектов компиляции носителя после чистки: $LEFT (ждём 0)"
[ "$rc" -ne 0 ] && { echo "ОТКАЗ: чистка кэша не удалась, полный прогон не состоится"; exit 2; }
[ "$LEFT" != "0" ] && { echo "ОТКАЗ: после чистки остались объекты носителя ($LEFT) - прогон был бы дельтой"; exit 2; }

# Каталог мер создаётся только здесь: раньше `mkdir` стоял до чистки, и отказ чистки оставлял
# пустой $OUT, который при повторе запускался на собственном гейте «не перезаписываем прошлые меры».
mkdir -p "$OUT"
echo
echo "=== сборка llama: GGML_CUDA=ON, тесты ВЫКЛЮЧЕНЫ, arch 86;89;120 ==="
start=$(date +%s)
"$PS" -NoProfile -ExecutionPolicy Bypass -File "$R/harness/scripts/build_kit.ps1" \
  -Engines llama -LlamaSrc "$SRC" -LlamaBuildDir "$BD" -Out "$OUT" > "$LOG" 2>&1
rc=$?
end=$(date +%s)
echo "  rc=$rc  настенное время прогона: $((end - start)) с  (лог $LOG)"
tail -20 "$LOG" | sed 's/^/    /'

echo
echo "=== фактические входы конфигурации (из кэша, не из параметров) ==="
CACHE="$BD/CMakeCache.txt"
for k in GGML_CUDA LLAMA_BUILD_SERVER LLAMA_BUILD_TESTS LLAMA_CURL CMAKE_CUDA_ARCHITECTURES CMAKE_BUILD_TYPE; do
  printf '  %s\n' "$(grep -m1 "^$k" "$CACHE" || echo "$k: нет строки")"
done
grep -m1 "^LLAMA_BUILD_TESTS:BOOL=OFF" "$CACHE" > /dev/null \
  || { echo "  ПРОВАЛ: LLAMA_BUILD_TESTS не OFF: собрали не комплектовую конфигурацию"; rc=1; }
grep -m1 "^CMAKE_CUDA_ARCHITECTURES:.*=86;89;120" "$CACHE" > /dev/null \
  || { echo "  ПРОВАЛ: CMAKE_CUDA_ARCHITECTURES не 86;89;120 - elf-proof будет про другой прогон"; rc=1; }

echo
echo "=== что легло в меры ==="
python -X utf8 - "$OUT" "$BD" "$SNAP" "$WANT_HEAD" "$WANT_BRANCH" <<'PY'
import hashlib, json, pathlib, sys
out = pathlib.Path(sys.argv[1]); snap = pathlib.Path(sys.argv[3])
want_head, want_branch = sys.argv[4], sys.argv[5]
bad = 0


def load(name):
    p = pathlib.Path(out) / name
    if not p.is_file():
        print("ПРОВАЛ: нет %s" % p)
        return None
    return json.loads(p.read_text(encoding="utf-8-sig"))


bm = load("build-measure.partial.json")
elf = load("elf-proof.partial.json")
if bm is None or elf is None:
    sys.exit(1)
print("== build-measure (started %s, result %r)" % (bm.get("started"), bm.get("result")))
e = bm.get("engines", {}).get("llama", {})
print("   llama: build_s=%s компиляций=%s линковок=%s build_dir=%s"
      % (e.get("build_s"), e.get("build_compiles"), e.get("build_links"), e.get("build_dir")))
if e.get("build_compiles", 0) < 100:
    print("   ПРОВАЛ: меньше 100 компиляций - полный cold-прогон llama был 315, здесь дельта")
    bad += 1
norm = lambda p: str(p).replace("\\", "/").rstrip("/").lower()
if norm(e.get("build_dir", "")) != norm(sys.argv[2]):
    print("   ПРОВАЛ: мера снята в %r, а прогон заказан в %r" % (e.get("build_dir"), sys.argv[2]))
    bad += 1
# Коммит-носитель: без него время сборки и cuobjdump нельзя приписать вершине, и сводка §4.5
# не может доказать, что в архиве лежат байты того же дерева, что названо в аудите синка.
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
for doc, tag in ((bm, "build-measure"), (elf, "elf-proof")):
    for b in doc.get("binaries", []):
        k = b.get("label") or b.get("name")
        q = pathlib.Path(str(b.get("path", "")).replace("\\", "/"))
        on = q.stat().st_size if q.is_file() else None
        print("   %-13s %-12s мера=%-12s диск=%s archs=%s"
              % (k, tag, b.get("bytes"), on, b.get("arch_codes") or b.get("archs") or "-"))
        if on is None:
            print("      ПРОВАЛ: файла из меры нет на диске"); bad += 1
        elif int(b.get("bytes", -1)) != on:
            print("      ПРОВАЛ: байты меры и диска разошлись"); bad += 1
if not elf.get("binaries"):
    print("   ПРОВАЛ: elf-мера пуста - доказательство архитектур не снято"); bad += 1
if bad:
    print("сверка мер: ПРОВАЛ (%d)" % bad)
    sys.exit(1)
snap.mkdir(parents=True, exist_ok=True)
rows = []
for src_name, dst_name in (("build-measure.partial.json", "llama-build-measure.partial.json"),
                           ("elf-proof.partial.json", "llama-elf-proof.partial.json")):
    blob = (out / src_name).read_bytes()
    (snap / dst_name).write_bytes(blob)
    rows.append("%s  %s  %d" % (hashlib.sha256(blob).hexdigest(), dst_name, len(blob)))
(snap / "SHA256.txt").write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
print("снимок llama-входа: %s (файлов %d)" % (snap, len(rows)))
for ln in rows:
    print("   " + ln)
sys.exit(0)
PY
rc2=$?
echo "  сверка и снимок rc=$rc2"

if [ $rc -eq 0 ] && [ $rc2 -eq 0 ]; then
  echo "=== ПЕРЕСБОРКА LLAMA ЗЕЛЁНАЯ: полная компиляция дерева $WANT_HEAD, вход слияния -4 готов ==="
  exit 0
fi
echo "=== ПРОВЕРКА НЕ СОСТОЯЛАСЬ ИЛИ СБОРКА ПАЛА: build rc=$rc, сверка rc=$rc2 ==="
exit 1
