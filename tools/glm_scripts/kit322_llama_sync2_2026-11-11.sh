#!/usr/bin/env bash
# Пересборка llama под комплект из НОВОГО дерева kit-all (после мержа апстрима).
#
# Почему пересобираем. Прежняя llama-мера снята started 2026-11-11 15:52:28 (запись 16:36), а
# мерж `origin/master -> kit-all` дал вершину aed9175a7 уже в 19:2x: носитель сборки изменился
# ПОСЛЕ замера, поэтому elf-proof и build-measure описывают не то дерево, из которого упаковщик
# берёт ggml-cuda.dll. Сшивать числа нельзя - нужен прогон текущим деревом, и только потом
# пересъёмка снимка, слияние мер, перепарковка и check_kit_zip.
#
# Каталог сборки остаётся прежний (llama-kit/build-kit): Assert-FreshCache принимает только кэш
# этого же дерева, а кэш того же - новый мерж меняет содержимое, поэтому прогон компилирует
# дельту, а не ноль файлов. Именно так снималась и прежняя llama-мера (160 компиляций, 10
# линковок), поэтому числа прогонов сопоставимы. Отдельный каталог мер (-Out) новый: упаковщик
# сносит свой stage рекурсивно, и сырые меры должны жить вне дерева комплекта.
#
# Коды: 0 прогон зелёный, конфигурация комплектовая, меры и снимок на месте;
#       1 сборка пала или меры разошлись с файлами на диске;
#       2 префлайт не прошёл - проверка не состоялась.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1 LC_ALL=C

R='C:/Projects/Strata-3060Ti'
SRC="$R/llama-kit"
BD="$SRC/build-kit"
OUT="$R/dist/gpu-infer-kit-llama-sync2"
SNAP='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/kit-measures-input-2'
G='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session'
LOG="$G/kit322-llama-sync2.log"
PS='powershell.exe'
WANT_HEAD='aed9175a7'

FAIL=0
[ -f "$SRC/CMakeLists.txt" ] || { echo "ОТКАЗ: нет дерева llama.cpp в $SRC"; FAIL=1; }
[ -f "$R/harness/scripts/build_kit.ps1" ] || { echo "ОТКАЗ: нет build_kit.ps1"; FAIL=1; }
[ -d "$R/engine/.venv/Scripts" ] || { echo "ОТКАЗ: нет .venv (cmake/ninja берутся оттуда)"; FAIL=1; }
[ -e "$OUT" ] && { echo "ОТКАЗ: $OUT уже существует - сырые меры прошлого прогона не перезаписываем"; FAIL=1; }
HEAD=$(git -C "$SRC" rev-parse --short HEAD)
DIRTY=$(git -C "$SRC" status --porcelain | wc -l | tr -d ' ')
echo "  llama-kit HEAD=$HEAD грязных путей=$DIRTY (ожидаем $WANT_HEAD и 0)"
[ "$HEAD" != "$WANT_HEAD" ] && { echo "ОТКАЗ: собираю не ту вершину"; FAIL=1; }
[ "$DIRTY" != "0" ] && { echo "ОТКАЗ: в дереве носителя есть незакоммиченные правки"; FAIL=1; }
if [ -f "$BD/CMakeCache.txt" ]; then
  grep -m1 "^CMAKE_HOME_DIRECTORY:INTERNAL=" "$BD/CMakeCache.txt" | sed 's/^/  кэш дерева: /'
  grep -q "^CMAKE_HOME_DIRECTORY:INTERNAL=$SRC" "$BD/CMakeCache.txt" \
    || echo "  ВНИМАНИЕ: кэш указывает не на $SRC - Assert-FreshCache обязан отсеять такой прогон"
fi
[ "$FAIL" -ne 0 ] && { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: префлайт не прошёл"; exit 2; }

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
if [ -f "$CACHE" ]; then
  for k in GGML_CUDA LLAMA_BUILD_SERVER LLAMA_BUILD_TESTS LLAMA_CURL CMAKE_CUDA_ARCHITECTURES CMAKE_BUILD_TYPE; do
    printf '  %s\n' "$(grep -m1 "^$k" "$CACHE" || echo "$k: нет строки")"
  done
  grep -m1 "^LLAMA_BUILD_TESTS:BOOL=OFF" "$CACHE" > /dev/null \
    && echo "  тесты выключены - конфигурация комплекта" \
    || { echo "  ПРОВАЛ: LLAMA_BUILD_TESTS не OFF: собрали не комплектовую конфигурацию"; rc=1; }
  grep -m1 "^CMAKE_CUDA_ARCHITECTURES:.*=86;89;120" "$CACHE" > /dev/null \
    && echo "  архитектуры совпали с заказом (86;89;120)" \
    || { echo "  ПРОВАЛ: CMAKE_CUDA_ARCHITECTURES не 86;89;120 - мера elf-proof будет про другой прогон"; rc=1; }
else
  echo "  ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет $CACHE"; rc=1
fi

echo
echo "=== что легло в меры ==="
python -X utf8 - "$OUT" "$BD" "$SNAP" <<'PY'
import hashlib, json, pathlib, sys
out, bd, snap = (pathlib.Path(p) for p in sys.argv[1:4])
bad = 0


def load(name):
    p = out / name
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
if e.get("build_compiles") == 0:
    print("   ПРОВАЛ: ноль компиляций - прогон up-to-date, время сборки ничего не меряет")
    bad += 1
for doc, tag in ((bm, "build-measure"), (elf, "elf-proof")):
    for b in doc.get("binaries", []):
        k = b.get("label") or b.get("name")
        p = str(b.get("path", "")).replace("\\", "/")
        q = pathlib.Path(p)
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
    sys.exit(1)
# Снимок llama-входа: merge_kit_measures читает его по sha256, поэтому пересъёмка обязана
# оставить и index. Формат строки индекса - хеш, имя, размер (три поля, как ждёт check_pin).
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
  echo "=== ПЕРЕСБОРКА LLAMA ЗЕЛЁНАЯ: меры сняты с дерева $HEAD, вход слияния обновлён ==="
  exit 0
fi
echo "=== ПРОВЕРКА НЕ СОСТОЯЛАСЬ ИЛИ СБОРКА ПАЛА: build rc=$rc, сверка rc=$rc2 ==="
exit 2
