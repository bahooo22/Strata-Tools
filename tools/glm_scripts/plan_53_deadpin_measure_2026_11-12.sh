#!/usr/bin/env bash
# Мерка для §5.3 плана: сколько профилей осталось на мёртвых деревьях,
# сколько на отсутствующих моделях, состояние harness-репы и .git/MSG_*.
set -u
H="/c/Projects/Strata-3060Ti/harness"
E="$H/config"
[ -d "$E" ] || { echo "НЕТ $E"; exit 2; }

echo "== harness: tip / working tree / .git MSG_* =="
git -C "$H" log -1 --format='%h %ad %s' --date=short
echo "грязных путей: $(git -C "$H" status --porcelain | wc -l)"
echo "файлов .git/MSG_*: $(ls "$H"/.git/MSG_* 2>/dev/null | wc -l)"

echo
echo "== профили: мёртвый exe после правки =="
python - "$E" <<'PY'
import json, os, sys, collections
cfg = sys.argv[1]
files = sorted(f for f in os.listdir(cfg) if f.endswith('.json'))
dead_exe, dead_model = collections.Counter(), []
for f in files:
    p = os.path.join(cfg, f)
    try:
        d = json.load(open(p, encoding='utf-8'))
    except Exception as e:
        print('НЕ читается:', f, e); continue
    exe = d.get('exe') or ''
    if exe and not os.path.exists(exe):
        dead_exe[os.path.dirname(exe)] += 1
    for k in ('model', 'token_model', 'model_path'):
        v = d.get(k)
        if isinstance(v, str) and v and not os.path.exists(v):
            dead_model.append((f, k, v))
    for a in (d.get('args') or []):
        if isinstance(a, str) and a.lower().endswith('.gguf') and not os.path.exists(a):
            dead_model.append((f, 'args', a))
print('профилей всего:', len(files))
print('с мёртвым exe:', sum(dead_exe.values()))
for k, v in dead_exe.most_common():
    print(f'  {v:3d}  {k}')
uniq = sorted({m[0] for m in dead_model})
print('с мёртвой моделью:', len(uniq))
for f in uniq:
    print('  ', f)
PY
rc=$?
echo "rc=$rc"
