#!/usr/bin/env python -X utf8
# Мера §4.7 после утренней чистки: что осталось кандидатом и какие ссылки
# указывают на уже удалённые деревья. Только чтение.
import glob, hashlib, json, os, re, subprocess, sys, time, zipfile

R = r"C:/Projects/Strata-3060Ti"
PREF = re.compile(r"^[A-Za-z]:[\\/]")

def human(n):
    return (f"{n/1073741824:.2f} ГБ" if n >= 1073741824 else f"{n/1048576:.1f} МБ")

print("=== A. Файлы-носители в dist (zip) ===")
for f in sorted(glob.glob(f"{R}/dist/*.zip")):
    b = os.path.getsize(f)
    m = time.strftime("%d.%m %H:%M", time.localtime(os.path.getmtime(f)))
    d = hashlib.sha256()
    with open(f, "rb") as fh:
        for blk in iter(lambda: fh.read(1 << 24), b""):
            d.update(blk)
    h = d.hexdigest()[:12]
    print(f"{human(b):>10}  {os.path.basename(f):34} {m}  sha256:{h}")
    try:
        zf = zipfile.ZipFile(f)
        mem = [n for n in zf.namelist() if n.replace("\\", "/").endswith("kit/build-measure.json")]
        if mem:
            mm = json.loads(zf.read(mem[0]).decode("utf-8-sig"))
            eng = ", ".join(f"{k}={v.get('commit','?')}" for k, v in mm.get("engines", {}).items())
            print(f"{'':>10}  measure внутри: started={mm.get('started')} archs={mm.get('archs')} {eng}")
    except Exception as e:
        print(f"{'':>10}  measure внутри не прочитан: {type(e).__name__} {e}")

print("\n=== B. Содержимое dist/_superseded ===")
for dp, dn, fn in os.walk(f"{R}/dist/_superseded"):
    if dn.count(".") <= 2:
        t = sum(os.path.getsize(os.path.join(dp, x)) for x in fn) if fn else 0
        print(f"{human(t):>10}  {dp.replace(R + '/', '')}  ({len(fn)} файлов)")

print("\n=== C. Ссылки-пути в профилях/мерах, указывающие в никуда ===")
roots = [f"{R}/harness/config", f"{R}/dist/gpu-infer-kit/kit", f"{R}/engine/packaging/kit",
         f"{R}/dist/gpu-infer-kit-measures", f"{R}/dist/gpu-infer-kit-strata-cold3",
         f"{R}/dist/gpu-infer-kit-llama-cold", f"{R}/dist/gpu-infer-kit-llama-sync3"]
paths, bad = {}, []
def walk(v, key, src):
    if isinstance(v, dict):
        for k, x in v.items():
            walk(x, f"{key}.{k}", src)
    elif isinstance(v, list):
        for i, x in enumerate(v):
            walk(x, f"{key}[{i}]", src)
    elif isinstance(v, str) and PREF.match(v.strip()):
        p = v.strip()
        paths.setdefault(p, []).append(f"{src}:{key}")
        if not os.path.exists(p):
            bad.append(p)
for root in roots:
    for f in glob.glob(os.path.join(root, "**", "*.json"), recursive=True):
        try:
            walk(json.load(open(f, encoding="utf-8-sig")), "", f.replace(R + "/", ""))
        except Exception as e:
            print(f"  не разобрано: {f.replace(R+'/','')} :: {type(e).__name__}")
print(f"уникальных путей во всех json: {len(paths)}, висячих уникальных: {len(set(bad))}, случаев ссылок: {len(bad)}")
for p in sorted(set(bad)):
    print(f"  НЕТ  {p}")
    for w in paths[p][:4]:
        print(f"       <- {w}")

print("\n=== D. Упомянутые в этом вечере удалённые деревья ===")
gone = ["engine-kit-kitall/build-kit", "engine-kit-kitall/build-kit-cold2",
        "llama-kit/build-kit", "engine/build-3cf", "engine/build-q3", "engine/build-a",
        "engine/build-c-only", "engine/build-mtp-last", "engine/build-kit-portable",
        "engine-kit-kitall/build-kit-cold3"]
for g in gone:
    print(f"  {'ЕСТЬ   ' if os.path.exists(f'{R}/{g}') else 'УДАЛЕНО'}  {g}")

print("\n=== E. git worktree: записи на несуществующие каталоги (prunable) ===")
for repo in ["engine", "llama.cpp"]:
    out = subprocess.run(["git", "-C", f"{R}/{repo}", "worktree", "list", "--porcelain"],
                         capture_output=True, text=True).stdout
    n = miss = 0
    for line in out.splitlines():
        if line.startswith("worktree "):
            p = line.split(" ", 1)[1]
            n += 1
            if not os.path.exists(p):
                miss += 1
                print(f"  {repo}: НЕТ КАТАЛОГА  {p}")
    print(f"  {repo}: записей {n}, висячих {miss}")
