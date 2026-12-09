#!/usr/bin/env bash
# Снимка llama-мер в носитель, который не трогает упаковщик, и индекс sha256 к ней.
#
# Зачем снимок. Меры сборки лежат в dist/gpu-infer-kit-llama-cold, но dist-дерево живёт на стенде
# и однажды будет перезалито следующим прогоном; отчёт же обязан ссылаться на те байты, что ушли
# в архив. Копия вне дерева стенда с SHA256.txt - единственный способ через неделю сказать, что
# llama-часть каталога мер не переписывали.
#
# Формат индекса совпадает с тем, что читает check_pin() в merge_kit_measures: "<sha256>  <имя>
# <размер>", три поля через два пробела. Другой формат = мера не состоится, а не «записей нет».
#
# Коды: 0 снимок записан и перечитан, 2 нет входа, 1 не сошлось после записи.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

SRC='C:/Projects/Strata-3060Ti/dist/gpu-infer-kit-llama-cold'
DST='E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/kit-measures-input-3'

FAIL=0
for p in "$SRC/elf-proof.partial.json" "$SRC/build-measure.partial.json"; do
  if [ ! -f "$p" ]; then echo "ОТКАЗ: нет входа: $p"; FAIL=1; fi
done
[ $FAIL -ne 0 ] && { echo "СНИМОК НЕ СОСТОЯЛСЯ: отсутствие меры сборки означает, что прогон не завершился"; exit 2; }

mkdir -p "$DST" || exit 2
cp "$SRC/elf-proof.partial.json" "$DST/llama-elf-proof.partial.json" || exit 2
cp "$SRC/build-measure.partial.json" "$DST/llama-build-measure.partial.json" || exit 2

python -X utf8 - "$DST" <<'PY'
import hashlib, pathlib, sys
dst = pathlib.Path(sys.argv[1])
names = ["llama-build-measure.partial.json", "llama-elf-proof.partial.json"]
rows = []
for n in names:
    b = (dst / n).read_bytes()
    rows.append("%s  %s  %d" % (hashlib.sha256(b).hexdigest(), n, len(b)))
(dst / "SHA256.txt").write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
print("индекс записан: %s" % (dst / "SHA256.txt"))
for r in rows:
    print("   " + r)
PY
rc=$?
echo "  индекс rc=$rc"
[ $rc -ne 0 ] && exit 1

echo
echo "=== перечитать и сверить (та же мера, что в merge_kit_measures) ==="
python -X utf8 - "$DST" <<'PY'
import hashlib, pathlib, sys
d = pathlib.Path(sys.argv[1])
bad = 0
for ln in (d / "SHA256.txt").read_text(encoding="utf-8").splitlines():
    if not ln.strip():
        continue
    parts = ln.split()
    if len(parts) != 3:
        print("   строка не из трёх полей: %s" % ln); bad += 1; continue
    want, name, size = parts
    p = d / name
    if not p.is_file():
        print("   нет файла %s" % name); bad += 1; continue
    blob = p.read_bytes()
    got = hashlib.sha256(blob).hexdigest()
    ok = got == want and len(blob) == int(size)
    print("   %-34s %10d  sha=%s" % (name, len(blob), "совпал" if ok else "РАСОГЛАСИЕ"))
    bad += 0 if ok else 1
sys.exit(1 if bad else 0)
PY
rc2=$?
echo "  сверка rc=$rc2"
if [ $rc2 -eq 0 ]; then
  echo "=== СНИМОК ГОТОВ: $DST ==="
  exit 0
fi
echo "=== СНИМОК НЕСОВЕРШЕН: rc=$rc2 ==="
exit 1
