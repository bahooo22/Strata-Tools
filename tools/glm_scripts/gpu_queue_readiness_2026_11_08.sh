#!/usr/bin/env bash
# Готовность GPU-очереди: валидность профилей harness/config/*.json и bat из harness/scripts,
# существование моделей/токенизаторов, коллизии портов, и какие семьи прогонов ещё не покрыты.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
python - <<'PY'
import glob, json, os, re, collections
root = r"C:/Projects/Strata-3060Ti/harness"
cfg = sorted(glob.glob(os.path.join(root, "config", "*.json")))
print("===== профили: %d файлов =====" % len(cfg))
ports = collections.defaultdict(list)
bad_json, missing = [], []
for p in cfg:
    try:
        d = json.load(open(p, encoding="utf-8-sig"))
    except Exception as e:
        bad_json.append((os.path.basename(p), repr(e)[:90])); continue
    name = os.path.basename(p)
    keys = list(d.keys())
    port = d.get("port") or d.get("server_port") or (d.get("server", {}) or {}).get("port") if isinstance(d.get("server"), dict) else d.get("port")
    if isinstance(port, int):
        ports[port].append(name)
    # пути к файлам внутри профиля
    for k, v in d.items():
        if isinstance(v, str) and (".gguf" in v or ".txt" in v or v.endswith(".json") and k.startswith("tok")):
            if not os.path.exists(v):
                missing.append((name, k, v))
    for k, v in d.items():
        if isinstance(v, dict):
            for kk, vv in v.items():
                if isinstance(vv, str) and ".gguf" in vv and not os.path.exists(vv):
                    missing.append((name, k + "." + kk, vv))
print("битых JSON: %d" % len(bad_json))
for n, e in bad_json: print("  ", n, e)
print("несуществующих путей в профилях: %d" % len(missing))
for n, k, v in missing[:20]: print("  ", n, k, v)
dup = {p: names for p, names in ports.items() if len(names) > 1}
print("коллизий портов: %d" % len(dup))
for p, names in sorted(dup.items()): print("  ", p, names)

print()
print("===== семьи профилей (префиксы имён) =====")
fam = collections.Counter()
for p in cfg:
    n = os.path.basename(p)[:-5]
    fam["-".join(n.split("-")[:3])] += 1
for k, v in sorted(fam.items()): print("  %-38s %d" % (k, v))

print()
print("===== bat-прогоны в harness/scripts =====")
bats = sorted(glob.glob(os.path.join(root, "scripts", "*.bat")))
print("всего bat: %d" % len(bats))
groups = collections.defaultdict(list)
for b in bats:
    n = os.path.basename(b)
    if "heretic" in n: groups["heretic"].append(n)
    elif "llmfan" in n: groups["llmfan"].append(n)
    elif "hauhaucs" in n: groups["hauhaucs"].append(n)
    elif "stock" in n: groups["stock"].append(n)
    else: groups["прочие"].append(n)
for g in ("heretic", "llmfan", "hauhaucs", "stock"):
    print("  %s: %d" % (g, len(groups[g])))
    for n in groups[g]: print("      ", n)

print()
print("===== ссылки на exe/модель внутри bat =====")
exe_missing, model_missing = [], []
for b in bats:
    n = os.path.basename(b)
    txt = open(b, encoding="utf-8", errors="replace").read()
    for m in re.finditer(r'[A-Za-z]:\\\\?[^"\s|<>]*?\.exe', txt):
        p = m.group(0).replace("\\\\", "\\")
        if not os.path.exists(p): exe_missing.append((n, p))
    for m in re.finditer(r'[A-Za-z]:\\[^"\s|<>]*?\.gguf', txt):
        p = m.group(0)
        if not os.path.exists(p): model_missing.append((n, p))
print("bat со ссылкой на несуществующий exe: %d" % len(exe_missing))
for n, p in exe_missing[:12]: print("  ", n, p)
print("bat со ссылкой на несуществующий gguf: %d" % len(model_missing))
for n, p in model_missing[:12]: print("  ", n, p)

print()
print("===== длина ответа в bat (нужно 256 для пересъёма стока) =====")
for b in bats:
    n = os.path.basename(b)
    if "stock" not in n and "heretic" not in n: continue
    txt = open(b, encoding="utf-8", errors="replace").read()
    ng = re.findall(r'-n\s+(\d+)|--n-gen\D*(\d+)|n_gen\D*(\d+)', txt)
    print("  %-52s %s" % (n, [x for g in ng for x in g if x][:3]))
PY
