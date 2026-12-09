#!/usr/bin/env bash
# Контроль правки меры приёмки ассета: словоизмерение + синтаксис + утечки.
#
# Что меряется:
#   1) запрещённое выдуманное слово не встречается ни в одной поверхности вечера
#      (обе копии меры, README-пара комплекта, workflow, память проекта, срез диалога);
#   2) py_compile по исправленной копии меры (правка в комментариях и doc-строке
#      не должна была сломать файл);
#   3) leakcheck --prose по обеим копиям меры.
#
# Коды: 0 - чисто, 1 - находки, 2 - проверка не состоялась (нет файла, пустой вход).
set -u

MEASURE_TMP="E:/tmp/kit_release_asset_gate_2026-11-13.py"
MEASURE_STORE="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/kit_release_asset_gate_2026-11-13.py"
LEAK="E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
ENGINE="C:/Projects/Strata-3060Ti/engine"
MEM_DIR="C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Fork-gpu-unlock/memory"
DIALOG="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-13_session/dialog-kit-triggers-on-demand-211f8688.md"

BAD_TOKEN='Провен'
findings=0
dead=0

# Список файлов памяти - каталогом, а не литералом: правка четвёртого файла не должна
# оставлять контроль на прежнем наборе.
MEMS=("$MEM_DIR"/*.md)

# --- 1. запрещённое слово по всем поверхностям -------------------------------
echo "== поиск запрещённого выдуманного слова =="
FILES=("$MEASURE_TMP" "$MEASURE_STORE"
       "$ENGINE/packaging/kit/README.ru.md"
       "$ENGINE/packaging/kit/README.en.md"
       "$ENGINE/.github/workflows/kit-release.yml"
       "${MEMS[@]}"
       "$DIALOG")
checked=0
for f in "${FILES[@]}"; do
  if [ ! -r "$f" ]; then
    echo "НЕСОСТОЯЛОСЬ: нет файла $f"
    dead=$((dead + 1))
    continue
  fi
  bytes=$(wc -c < "$f" | tr -d ' ')
  hits=$(grep -c -i "$BAD_TOKEN" "$f" || true)
  checked=$((checked + 1))
  echo "$(basename "$f"): байт=$bytes находок_словом=$hits"
  if [ "$hits" != "0" ]; then
    grep -n -i "$BAD_TOKEN" "$f"
    findings=$((findings + 1))
  fi
done
echo "поверхностей проверено=$checked из ${#FILES[@]}"

# --- 2. синтаксис исправленной меры -----------------------------------------
echo "== синтаксис =="
for f in "$MEASURE_TMP" "$MEASURE_STORE"; do
  [ -r "$f" ] || { echo "НЕСОСТОЯЛОСЬ: нет $f"; dead=$((dead + 1)); continue; }
  PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 -m py_compile "$f" 2>&1
  rc=$?
  echo "py_compile $(basename "$f"): rc=$rc"
  [ "$rc" = "0" ] || findings=$((findings + 1))
done

# --- 3. leakcheck по обеим копиям -------------------------------------------
echo "== leakcheck =="
for f in "$MEASURE_TMP" "$MEASURE_STORE"; do
  [ -r "$f" ] || { echo "НЕСОСТОЯЛОСЬ: нет $f"; dead=$((dead + 1)); continue; }
  bytes=$(wc -c < "$f" | tr -d ' ')
  PYTHONIOENCODING=utf-8 PYTHONUTF8=1 python -X utf8 "$LEAK" --prose "$f"
  rc=$?
  echo "leakcheck $(basename "$f"): байт=$bytes rc=$rc"
  [ "$rc" = "0" ] || findings=$((findings + 1))
  [ "$rc" = "2" ] && dead=$((dead + 1))
done

# --- 4. побайтовое равенство двух копий --------------------------------------
echo "== сверка копий =="
if [ -r "$MEASURE_TMP" ] && [ -r "$MEASURE_STORE" ]; then
  h1=$(sha256sum "$MEASURE_TMP" | cut -c1-12)
  h2=$(sha256sum "$MEASURE_STORE" | cut -c1-12)
  echo "tmp=$h1 store=$h2"
  if [ "$h1" != "$h2" ]; then
    echo "РАЗЛИЧИЕ: копия в хранилище отстала от входа"
  fi
fi

echo "ИТОГ: находок=$findings несостоявшихся=$dead"
if [ "$dead" != "0" ]; then
  echo "ВЕРДИКТ: проверка не состоялась"
  exit 2
fi
if [ "$findings" != "0" ]; then
  echo "ВЕРДИКТ: есть находки"
  exit 1
fi
echo "ВЕРДИКТ: чисто"
exit 0
