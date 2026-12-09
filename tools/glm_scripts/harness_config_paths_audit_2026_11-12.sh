#!/usr/bin/env bash
# Инвентарь путей в harness/config/*.json: что живо, что мертво, и кто профиль читает.
# Только чтение. Сырое: E:/tmp/harness-config-paths-2026-11-12.txt
set -u
H=/c/Projects/Strata-3060Ti/harness
OUT=/e/tmp/harness-config-paths-2026-11-12.txt
: > "$OUT"

py=$'C:\\Projects\\Strata-3060Ti\\.venv\\Scripts\\python.exe'
[ -x "$py" ] || py=python

"$py" -X utf8 - "$H" <<'PY' | tee "$OUT"
import json, pathlib, re, sys, collections
H = pathlib.Path(sys.argv[1])
cfgs = sorted((H / "config").glob("*.json"))

KEYS = ("exe", "cwd", "tokenizer", "log", "lib_dirs", "args")

def paths(p):
    """все файловые строки профиля: exe/cwd/tokenizer/log + аргументы-модели + lib_dirs"""
    out = []
    for k in ("exe", "cwd", "tokenizer", "log"):
        v = p.get(k)
        if isinstance(v, str) and v:
            out.append((k, v))
    for k in ("lib_dirs",):
        for v in p.get(k) or []:
            if isinstance(v, str):
                out.append((k, v))
    for a in p.get("args") or []:
        if isinstance(a, str) and ("\\" in a or "/" in a):
            out.append(("arg", a))
    for k in ("before_load",):
        v = p.get(k)
        if isinstance(v, str):
            for m in re.findall(r"[A-Za-z]:\\\\?[^\" ]+", v):
                out.append(("before_load", m))
    return out

live, dead = collections.Counter(), collections.Counter()
dead_by_key = collections.defaultdict(collections.Counter)
profiles = {}
for f in cfgs:
    p = json.loads(f.read_text(encoding="utf-8"))
    rows = []
    for k, v in paths(p):
        w = pathlib.Path(v.replace("\\\\", "\\"))
        ok = w.exists()
        (live if ok else dead)[v] += 1
        if not ok:
            dead_by_key[k][v] += 1
        rows.append((k, ok, v))
    profiles[f.name] = (p.get("model_name"), rows)

print(f"профилей: {len(profiles)}   уникальных путей: живых {len(live)} / мёртвых {len(dead)}")
print()
print("== мёртвые пути по числу профилей ==")
for v, n in dead.most_common():
    print(f"  {n:>3} профиль(ей)  {v}")
print()
print("== какие ключи профиля несут мёртвые пути ==")
for k, c in sorted(dead_by_key.items()):
    print(f"  {k}: {sum(c.values())} ссылок, {len(c)} уникальных")
print()
print("== живые пути (эталон перенаправления) ==")
for v, n in live.most_common():
    print(f"  {n:>3} профиль(ей)  {v}")
print()
print("== по профилям: только те, где есть мёртвый exe ==")
n_deadexe = 0
for name, (mn, rows) in sorted(profiles.items()):
    bad = [v for k, ok, v in rows if not ok and k == "exe"]
    if bad:
        n_deadexe += 1
        print(f"  {name}  ({mn})  -> {bad[0]}")
print(f"  итого профилей с мёртвым exe: {n_deadexe}")
print()
print("== сводка по каждому профилю: мёртвых путей всего ==")
tally = collections.Counter()
for name, (mn, rows) in profiles.items():
    tally[name] = sum(1 for _, ok, _ in rows if not ok)
print(f"  профилей без мёртвых путей: {sum(1 for v in tally.values() if v == 0)}")
print(f"  профилей с мёртвыми путями: {sum(1 for v in tally.values() if v)}")
PY

echo ""
echo "== кто читает профили: ссылки по имени файла вне каталога config =="
cd "$H" || exit 1
for slug in $(ls config | sed 's/\.json$//'); do
  n=$(grep -rl --include='*.py' --include='*.ps1' --include='*.sh' --include='*.md' -F "$slug" . 2>/dev/null | grep -v '^./config/' | wc -l)
  printf '  %-45s ссылок: %s\n' "$slug" "$n"
done | sort -t: -k2 -n

echo ""
echo "== как профили вообще выбираются (механизм) =="
grep -rn --include='*.py' --include='*.ps1' -e "config.*json\|--profile\|config_dir\|CONFIG" scripts 2>/dev/null | head -25

echo ""
echo "digest: $OUT байт $(wc -c < "$OUT")"
