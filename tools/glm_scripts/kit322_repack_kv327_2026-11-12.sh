#!/usr/bin/env bash
# Переупаковка комплекта после правки recommend.py (#327, квант KV).
#
# Шаги 1/1б/2 хвоста (слияние мер, сверка elf-меры, реестр зависимостей) не перезапускаются:
# бинарники cold-прогонов не менялись, менялся только текстовый исходник комплекта. Имя архива,
# как в kit322_tail_kit_2026-11-12.sh, собирается из started слитой меры, чтобы упаковщик и гейт
# не разошлись по имени.
#
# Коды: 0 - комплект переупакован и гейты зелёные, иначе rc шага.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
S='E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts'
R='C:/Projects/Strata-3060Ti'
OUT="$R/dist/gpu-infer-kit-measures"

bash "$S/kit322_pack_2026-11-11.sh" || exit 1

ZIP="$(python -X utf8 - "$OUT/build-measure.json" <<'PY'
import json, pathlib, sys
doc = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
print("C:/Projects/Strata-3060Ti/dist/gpu-infer-kit-%s.zip" % str(doc.get("started", ""))[:10])
PY
)"
rc_zip=$?
if [ $rc_zip -ne 0 ] || [ -z "$ZIP" ]; then
    echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: имя архива не собрано из меры (rc=$rc_zip)"; exit 2
fi
echo "архив по мере: $ZIP"
[ -f "$ZIP" ] || { echo "ОТКАЗ: упаковщик не оставил архив: $ZIP"; exit 1; }

head_sig="$(head -c 2 "$ZIP" | tr -d '\0')"
[ "$head_sig" = "PK" ] || { echo "ОТКАЗ: нет заголовка PK, получено «$head_sig»"; exit 1; }
eocd="$(tail -c 22 "$ZIP" | head -c 4 | od -An -tx1 | tr -d ' \n')"
[ "$eocd" = "504b0506" ] || { echo "ОТКАЗ: нет EOCD 504b0506, получено $eocd"; exit 1; }
echo "сигнатуры архива: заголовок PK, EOCD 504b0506 - верно"

python -X utf8 "$S/check_kit_zip_2026-11-11.py" || exit 1
echo "ПЕРЕУПАКОВКА ПОСЛЕ #327: гейты зелёные"
