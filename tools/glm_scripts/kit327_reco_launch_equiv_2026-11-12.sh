#!/usr/bin/env bash
# Мера #327: правка кванта KV не меняет поведение на дефолтном кванте.
# Сравнивает launch/window/base JSON старой (git HEAD) и новой версии recommend.py
# на одной модели и одном железе. Если вывод побайтово равен - живые GPU-числа,
# снятые по прежнему дереву комплекта, остаются действительными для переупакованного.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
R='C:/Projects/Strata-3060Ti'
H="$R/harness"
PY="$R/engine/.venv/Scripts/python.exe"
[ -x "$PY" ] || PY=python
MODEL='D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf'
CFG="$H/kit/run/config.json"

cd "$H" || exit 2
[ -f "$CFG" ] || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет подставного железа $CFG"; exit 2; }
[ -f "$MODEL" ] || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет модели $MODEL"; exit 2; }

git show HEAD:kit/recommend.py > /e/tmp/recommend_old_327.py || exit 2
echo "старая версия: $(wc -c < /e/tmp/recommend_old_327.py) байт, HEAD=$(git rev-parse --short HEAD)"

run_reco() {                      # $1 = old|new
  local src=/e/tmp/recommend_old_327.py
  [ "$1" = new ] && src="$H/kit/recommend.py"
  PYTHONPATH="$H/kit" "$PY" -X utf8 "$src" --gguf "$MODEL" --fake-config "$CFG" \
      --models "$H/kit/models.json" --kit-dir "$R/dist/gpu-infer-kit" --json \
      > "/e/tmp/reco_$1.json" 2> "/e/tmp/reco_$1.err"
}
run_reco old;  rc_old=$?;  echo "  old: rc=$rc_old, вывод $(wc -c < /e/tmp/reco_old.json) байт"
run_reco new;  rc_new=$?;  echo "  new: rc=$rc_new, вывод $(wc -c < /e/tmp/reco_new.json) байт"
[ -s /e/tmp/reco_old.json ] && [ -s /e/tmp/reco_new.json ] || {
  echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: пустой вывод"; tail -3 /e/tmp/reco_old.err /e/tmp/reco_new.err; exit 2; }
[ "$rc_old" = "$rc_new" ] || echo "  внимание: коды выхода различаются ($rc_old против $rc_new)"

python -X utf8 - <<'PY'
import json, pathlib, sys

def drop_kv(node):
    if isinstance(node, dict):
        return {k: drop_kv(v) for k, v in node.items() if k != "kv_type"}
    if isinstance(node, list):
        return [drop_kv(x) for x in node]
    if isinstance(node, str):                      # слагаемые живут в тексте предупреждений
        return node.replace("'kv_type': 'q4_0', ", "").replace('"kv_type": "q4_0", ', "")
    return node

old = json.loads(pathlib.Path(r"E:/tmp/reco_old.json").read_text(encoding="utf-8-sig"))
new = json.loads(pathlib.Path(r"E:/tmp/reco_new.json").read_text(encoding="utf-8-sig"))
new_stripped = drop_kv(new)
same = json.dumps(old, sort_keys=True) == json.dumps(new_stripped, sort_keys=True)
if same:
    print("СОВПАЛО: после снятия новых полей kv_type вывод побайтово равен - "
          "launch, окно, basis и слагаемые не изменились")
else:
    import difflib
    a = json.dumps(old, indent=1, sort_keys=True).splitlines()
    b = json.dumps(new_stripped, indent=1, sort_keys=True).splitlines()
    print("РАСХОЖДЕНИЕ НЕ ТОЛЬКО В KV:")
    for line in list(difflib.unified_diff(a, b, lineterm=""))[:40]:
        print("   " + line)
d = new
print("   окно %d, движок %s, basis %s, KV %s" % (d["window"], d["engine"], d["basis"], d.get("kv_type")))
print("   args: %s" % " ".join(d["launch"]["args"]))
print("   env: %s" % json.dumps(d["launch"]["env"], ensure_ascii=False))
sys.exit(0 if same else 1)
PY
