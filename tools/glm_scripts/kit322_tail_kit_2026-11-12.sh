#!/bin/bash
# Штатный порядок пост-обработки холодных прогонов комплекта - одним прогоном и с rc каждого шага.
#
# Почему одним скриптом. Порядок «merge -> deps -> pack -> формат-гейт» уже был нарушен: съёмка
# deps до слияния мер дала красное по трём бинарникам, потому что реестр мерил тёплое дерево и
# прежнюю сборку Страты, то есть байты, которые в комплект не едут (пункт 4 в
# docs/reports/2026-11-11-portable-kit.ru.md). Ошибка порядка стоит дороже, чем один файл-скрипт.
#
# Почему rc печатается по шагам, а не только итоговый. `&&` обрывает цепочку молча и прячет, на
# каком именно шаге всё умерло; здесь отказ шага виден по имени и коду, а последующие шаги не
# выполняются - меры не переснимаются поверх неполного входа.
#
# Сигнатуры архива проверяются отдельно от check_kit_zip: тот открывается через zipfile и на
# POSIX-tar, записанном под именем .zip, просто упал бы с «архив не читается» (rc=2), что верно
# по результату, но неотличимо от битого входа. Две байтовые меры (заголовок PK\3\4 и EOCD
# 504b0506 за 22 байта до конца) называют причину сами.
#
# Сводку §4.5 намеренно не запускаю: она требует живых GPU-прогонов по собранному комплекту,
# а они идут после этого скрипта отдельным прогоном.
#
# Коды: 0 - все шаги зелёные, 1 - шаг дал красное (номер шага в выводе), 2 - проверка не
# состоялась (нет входа).
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

S='E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts'
R='C:/Projects/Strata-3060Ti'
OUT="$R/dist/gpu-infer-kit-measures"
# Носители первичников те же, что читает merge_kit_measures: Страта - собственный cold-прогон,
# llama - зафиксированный снимок, сверяемый по SHA256.txt. Имена частичных мер задаёт build_kit.ps1
# без префикса движка; в снимке префикс llama- частью имени, потому что снимок хранит оба файла.
ST_OUT="$R/dist/gpu-infer-kit-strata-cold3"
PIN4='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-12_session/kit-measures-input-4'
FAIL=0

step() {
    name="$1"; shift
    echo
    echo "===== $name ====="
    "$@"
    rc=$?
    echo "----- $name: rc=$rc -----"
    if [ $rc -ne 0 ]; then
        echo "ОСТАНОВКА: шаг «$name» дал rc=$rc, последующие меры снимаются поверх неполного входа"
        exit $([ $rc -eq 2 ] && echo 2 || echo 1)
    fi
}

for p in "$S/merge_kit_measures_2026-11-11.py" "$S/kit322_deps_resnap_2026-11-11.sh" \
         "$S/kit322_pack_2026-11-11.sh" "$S/check_kit_zip_2026-11-11.py" \
         "$ST_OUT/build-measure.partial.json" "$ST_OUT/elf-proof.partial.json" \
         "$PIN4/llama-elf-proof.partial.json"; do
    if [ ! -e "$p" ]; then echo "ОТКАЗ: нет входа: $p"; FAIL=1; fi
done
[ "$FAIL" -ne 0 ] && { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: отсутствует вход"; exit 2; }

step "1. слияние мер двух движков" python -X utf8 "$S/merge_kit_measures_2026-11-11.py"

# Шаг 1б. Слитая elf-мера обязана равняться своим первичникам, а не только быть непротиворечивой
# внутри себя. Слияние пишет четыре метки из двух разных прогонов; `merge --check` сверяет её с
# build-measure и с реестром зависимостей, но не с partial-доказательствами, из которых она
# собрана. Расхождение ловится только гейтом 4 упаковщика - поздно, после пересъёма deps и
# паковки, когда красное читается как «сломан упаковщик». Здесь оно называется до съёмок.
step "1б. слитая elf-мера равна своим первичникам" python -X utf8 - "$OUT/elf-proof.json" \
  "$ST_OUT/elf-proof.partial.json" "$PIN4/llama-elf-proof.partial.json" <<'PY'
import json, pathlib, sys

# Доказательные поля записи. path сверяется: слитая мера обязана называть тот же файл, что
# мерился, иначе «bytes» относятся к другой сборке.
FIELDS = ("path", "bytes", "carries_cuda", "elf_entries", "ptx_entries",
          "cubin_archs", "cubin_per_arch", "proven_by", "rc_list_elf", "rc_list_ptx")

def load(p):
    path = pathlib.Path(p)
    if not path.is_file():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет первичника: %s" % p)
        sys.exit(2)
    return json.loads(path.read_text(encoding="utf-8-sig"))

def by_label(doc):
    out = {}
    for b in doc.get("binaries", []):
        label = b.get("label") or b.get("name") or "?"
        out[label] = b
    return out

merged = by_label(load(sys.argv[1]))
want = {}
for src in sys.argv[2:]:
    for label, b in by_label(load(src)).items():
        if label in want:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: метка %s встретилась в двух первичниках - "
                  "слияние не определено" % label)
            sys.exit(2)
        want[label] = b

if len(want) < 4:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: меток в первичниках %d, ждём не меньше 4 - слитой мере"
          " не с чем сверяться" % len(want))
    sys.exit(2)

bad = []
for label in sorted(want):
    if label not in merged:
        bad.append((label, "метка потеряна при слиянии", None))
        continue
    for f in FIELDS:
        a, c = want[label].get(f), merged[label].get(f)
        if a != c:
            bad.append((label, f, "%r против первичника %r" % (c, a)))
if bad:
    print("ПРОВАЛ МЕРЫ: слитая elf-мера расходится с первичниками, расхождений %d:" % len(bad))
    for label, f, why in bad:
        print("   %-13s %-14s %s" % (label, f, why))
    sys.exit(1)
print("слитая мера совпадает с первичниками: меток %d, полей сверено %d, расхождений 0"
      % (len(want), len(want) * len(FIELDS)))
PY

# Имя архива берётся из слитой меры (паковка и гейт собирают его из started), поэтому прочитать
# его можно только после шага 1.
ZIP="$(python -X utf8 - "$OUT/build-measure.json" <<'PY'
import json, pathlib, sys
doc = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
started = str(doc.get("started", ""))[:10]
print("C:/Projects/Strata-3060Ti/dist/gpu-infer-kit-%s.zip" % started)
PY
)"
rc_zip=$?
if [ $rc_zip -ne 0 ] || [ -z "$ZIP" ]; then
    echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: имя архива не собрано из меры (rc=$rc_zip)"
    exit 2
fi
echo "архив по мере: $ZIP"

step "2. пересъём реестра зависимостей" bash "$S/kit322_deps_resnap_2026-11-11.sh"
step "3. упаковка комплекта (pwsh 7)" bash "$S/kit322_pack_2026-11-11.sh"

if [ ! -f "$ZIP" ]; then
    echo "ОТКАЗ: упаковщик не оставил архив по имени из меры: $ZIP"
    exit 1
fi
head_sig="$(head -c 2 "$ZIP" | tr -d '\0')"
if [ "$head_sig" != "PK" ]; then
    echo "ОТКАЗ: в начале архива нет заголовка PK: получено «$head_sig»"
    exit 1
fi
eocd="$(tail -c 22 "$ZIP" | head -c 4 | od -An -tx1 | tr -d ' \n')"
if [ "$eocd" != "504b0506" ]; then
    echo "ОТКАЗ: за 22 байта до конца нет EOCD 504b0506, получено $eocd"
    exit 1
fi
echo "сигнатуры архива: заголовок PK, EOCD 504b0506 - верно"

step "4. гейт содержимого архива" python -X utf8 "$S/check_kit_zip_2026-11-11.py"

echo
echo "===== ХВОСТ КОМПЛЕКТА: все шаги зелёные ====="
python -X utf8 - "$ZIP" "$OUT/elf-proof.json" <<'PY'
import json, pathlib, sys, zipfile
zp, ep = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
doc = json.loads(ep.read_text(encoding="utf-8-sig"))
names = zipfile.ZipFile(zp).namelist()
print("   архив %s: %.1f МиБ, записей %d" % (zp.name, zp.stat().st_size / 1048576.0, len(names)))
for b in doc.get("binaries", []):
    print("   %-22s %12d B  elf=%s per_arch=%s" % (pathlib.Path(str(b["path"])).name, b["bytes"],
                                                   b.get("elf_entries"), b.get("cubin_per_arch")))
PY
exit 0
