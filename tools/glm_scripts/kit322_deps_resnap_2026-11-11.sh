#!/usr/bin/env bash
# Пересъёмка реестра зависимостей комплекта по фактическим файлам поставки.
#
# Почему переснимается, а не сшивается числами. В прежнем runtime-deps.json записаны байты
# другой сборки (ggml-cuda 138 439 680 против 138 437 120 в elf-proof, strata.exe 304 690 176
# против 304 734 720). Сайдкар с числами чужого дерева ломает гейт 4 упаковщика и врёт
# пользователю про вес CUDA-рантайма, поэтому меру снимает штатный kit_dll_deps по тем файлам,
# что реально едут в комплект, а не по оглашению из прошлого прогона.
#
# Покрытие берётся из elf-proof.json, а не из путей в тексте этого скрипта. Прежняя редакция звала
# engine-kit-kitall/build-kit и llama-kit/build-kit/bin напрямую - к моменту cold-прогона Страта
# лежит в build-kit-cold, и хардкод либо молча мерил бы чужой файл, либо падал бы «входа нет».
# Мера, у которой вход живёт в доказательстве, не может разойтись с поставкой.
#
# Коды: 0 реестр записан и сверен, 2 нет входа или мера упала.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

R='C:/Projects/Strata-3060Ti'
OUT="$R/dist/gpu-infer-kit-measures"
DEPS="$OUT/runtime-deps.json"
ELF="$OUT/elf-proof.json"
DUMPBIN='F:/Program Files/Microsoft Visual Studio/18/Professional/VC/Tools/MSVC/14.51.36231/bin/Hostx64/x64/dumpbin.exe'
CUDA='F:/CUDA/cuda-13.3/bin'
DEPS_PY="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/kit_dll_deps_2026-11-11.py"
MERGE_PY="E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/merge_kit_measures_2026-11-11.py"

FAIL=0
for p in "$DUMPBIN" "$CUDA" "$DEPS_PY" "$MERGE_PY" "$ELF"; do
  if [ ! -e "$p" ]; then echo "ОТКАЗ: нет входа: $p"; FAIL=1; fi
done
if [ "$FAIL" -ne 0 ]; then echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: отсутствует вход"; exit 2; fi

# Список --bin строит python по той же мере: все четыре носителя из elf-proof плюс ggml-cpu.dll
# рядом с ggml-cuda.dll (его cubin не содержит, но импорты его замывают комплект).
BINS="$(python -X utf8 - "$ELF" <<'PY'
import json, pathlib, sys
doc = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
paths = []
cuda_dir = None
for b in doc.get("binaries", []):
    p = str(b.get("path", "")).replace("\\", "/")
    if len(p) > 4:
        paths.append(p)
        if p.lower().endswith("ggml-cuda.dll"):
            cuda_dir = pathlib.Path(p).parent
if cuda_dir is not None:
    extra = cuda_dir / "ggml-cpu.dll"
    if extra.is_file() and str(extra).replace("\\", "/") not in paths:
        paths.append(str(extra).replace("\\", "/"))
for p in paths:
    print(p)
PY
)"
rc_bins=$?
# Python на Windows печатает CRLF, а `read -r` оставляет \r внутри значения: проверка `[ -f ]`
# проваливалась на существующих файлах и мере казалось «нет бинарника из меры». Нормализуем
# перевод строки в самом входе, rc при этом остаётся кодом возврата python.
BINS="$(printf '%s' "$BINS" | tr -d '\r')"
if [ $rc_bins -ne 0 ] || [ -z "$BINS" ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: список бинарников не построен (rc=$rc_bins)"
  exit 2
fi
ARGS=()
MISSING=0
while IFS= read -r p; do
  [ -z "$p" ] && continue
  if [ ! -f "$p" ]; then echo "ОТКАЗ: нет бинарника из меры: $p"; MISSING=1; continue; fi
  ARGS+=(--bin "$p")
done <<< "$BINS"
if [ $MISSING -ne 0 ]; then echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: часть входа отсутствует"; exit 2; fi
echo "бинарников в съёмке: $((${#ARGS[@]} / 2))"
LLAMA_BIN="$(dirname "$(printf '%s\n' "$BINS" | grep -i 'ggml-cuda.dll' | head -1)")"

echo "=== самоконтроль меры ==="
python -X utf8 "$DEPS_PY" --selftest
rc=$?
echo "  selftest rc=$rc"
[ $rc -ne 0 ] && { echo "ОТКАЗ: самоконтроль меры не прошёл - гонять её по стенду нельзя"; exit 2; }

echo
echo "=== съёмка реестра по каталогам из elf-proof ==="
# --system-root: корень Windows, а не System32 - мера дописывает "System32" сама
# (resolve: system_root / "System32"), и с переданным System32 искала бы vcomp140.dll
# в C:\Windows\System32\System32: провал по форме вызова, а не по факту отсутствия.
python -X utf8 "$DEPS_PY" \
  "${ARGS[@]}" \
  --dumpbin "$DUMPBIN" --cuda-bin "$CUDA" \
  --system-root "C:/Windows" --extra-dir "$LLAMA_BIN" \
  --out "$DEPS"
rc=$?
echo "  deps rc=$rc"
if [ $rc -ne 0 ]; then
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: реестр зависимостей не снят (rc=$rc), --check не имеет смысла"
  exit 2
fi

echo
echo "=== сверка носителей мер ==="
python -X utf8 "$MERGE_PY" --check
rc2=$?
echo "  check rc=$rc2"

echo
echo "=== что легло в реестр ==="
python -X utf8 - "$DEPS" <<'PY'
import json, pathlib, sys
d = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
for b in d["binaries"]:
    print("   %-16s %12d  cuda=%d msvc=%d adjacent=%d other=%d"
          % (b["binary"], b["bytes"], len(b["cuda"]), len(b["msvc"]),
             len(b["adjacent"]), len(b["other"])))
print("   cuda_runtime_to_copy: %d файла, %d байт"
      % (len(d["cuda_runtime_to_copy"]), d["cuda_runtime_to_copy_bytes"]))
for v in d["cuda_runtime_to_copy"]:
    print("      %-28s %12d  (%s)" % (v["name"], v["bytes"], v["source"]))
print("   missing: %s" % (d["missing"] or "нет"))
PY
rc3=$?
echo "  печать rc=$rc3"

if [ "$FAIL" -eq 0 ] && [ $rc -eq 0 ] && [ $rc2 -eq 0 ] && [ $rc3 -eq 0 ]; then
  echo "=== РЕЕСТР ПЕРЕСНЯТ И СВЕРЕН: отказов 0 ==="
  exit 0
fi
echo "=== ПРОВЕРКА НЕ СОСТОЯЛАСЬ: deps rc=$rc, check rc=$rc2, печать rc=$rc3 ==="
exit 2
