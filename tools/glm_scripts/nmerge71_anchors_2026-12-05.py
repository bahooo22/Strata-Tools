# -*- coding: utf-8 -*-
"""Независимая мерка N: якоря плана в ours/upstream/candidate, разрешение anchorLocations,
маркеры конфликта во всём кандидате, generated-файлы, ссылки на check.yml, артефакты сборки."""
import json
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

WT = r"C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd"
OURS = "5cf895ea93090869262658fada95486d72ddad2f"
UP = "f73230dbdb1834a02c9aca7eb00b7eb1f5c150a0"
CAND = "50c04c432124ea3428b06091e64307b03c031eae"
PLAN = os.path.join(WT, "docs/workflow/tasks/UPSTREAM-F73230DBD/merge-plan.json")


def g(args):
    return subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.fsmonitor=false",
                           "-c", "diff.external=", "-c", "core.hooksPath=/dev/null"] + args,
                          cwd=WT, capture_output=True)


def text_of(ref, path):
    r = g(["show", "%s:%s" % (ref, path)])
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def line_hit(ref, path, needle):
    """Номера строк, где подстрока реально встречается в блобе."""
    t = text_of(ref, path)
    if t is None:
        return None
    return [i for i, ln in enumerate(t.splitlines(), 1) if needle in ln]


def grep(ref, needle, path=None):
    args = ["grep", "-n", "-F", needle, ref]
    if path:
        args += ["--", path]
    r = g(args)
    return r.returncode, r.stdout.decode("utf-8", "replace").splitlines()


plan = json.load(open(PLAN, encoding="utf-8"))
print("=== 1. ЯКОРЯ СТРОК МАТРИЦЫ (три рефа, моя мерка) ===")
for it in plan["matrix"]:
    rid = it["id"]
    al = it.get("anchorLocations") or {}
    op = (al.get("ours") or {}).get("path")
    upp = (al.get("upstream") or {}).get("path")
    oa, ua, ca = it.get("oursAnchor"), it.get("upstreamAnchor"), it.get("candidateAnchor")
    print("\n%s | decision=%s | anchorStatus=%s | upstreamStatus=%s" % (rid, it["decision"], it["anchorStatus"], it["upstreamStatus"]))
    for label, ref, path, needle, claim in (("ours", OURS, op, oa, (al.get("ours") or {}).get("line")),
                                            ("upstream", UP, upp, ua, (al.get("upstream") or {}).get("line")),
                                            ("candidate", CAND, op, oa, None)):
        if not needle or not path:
            print("   %-9s | пропуск: path=%r needle=%r" % (label, path, needle))
            continue
        hits = line_hit(ref, path, needle)
        exists_blob = hits is not None
        rc, gl = grep(ref, needle, path)
        first = gl[0][:150] if gl else ""
        if hits is None:
            print("   %-9s | %s: ФАЙЛА НЕТ в рефе | grep rc=%d" % (label, path, rc))
        else:
            print("   %-9s | %s | строк с подстрокой: %s | заявлено в плане: %s | git grep rc=%d"
                  % (label, path, hits[:6] if hits else "0 (нет)", claim, rc))
        if first:
            print("       . %s" % first.strip())
    # candidate: по всем упомянутым путям
    for path in sorted({x for x in (op, upp) if x}):
        h = line_hit(CAND, path, oa or "")
        hu = line_hit(CAND, path, ua or "")
        print("   candidate | %s | ours-якорь: %s | upstream-якорь: %s" % (path, h if h else "нет", hu if hu else "нет"))
    ev = it.get("evidence") or []
    for e in ev:
        rel = os.path.join(WT, "docs/workflow/tasks/UPSTREAM-F73230DBD", e.replace("/", os.sep))
        root = os.path.join(WT, e.replace("/", os.sep))
        print("   evidence %-46s | от плана: %s | от корня: %s"
              % (e, os.path.isfile(rel), os.path.isfile(root)))

print("\n=== 2. check.yml: существование и ссылки ===")
for ref, name in ((OURS, "ours"), (UP, "upstream"), (CAND, "candidate")):
    t = text_of(ref, ".github/workflows/check.yml")
    print("   %-9s | .github/workflows/check.yml: %s" % (name, ("%d Б" % len(t.encode())) if t is not None else "нет файла"))
for needle in ("shard: 1/4", "shard: 1/8", "check.yml"):
    rc, gl = grep(UP, needle)
    print("   upstream grep %-12r | rc=%d | хитов %d" % (needle, rc, len(gl)))
    for l in gl[:4]:
        print("       . %s" % l[:160])
rc, gl = grep(CAND, "check.yml")
print("   candidate grep 'check.yml' | rc=%d | хитов %d" % (rc, len(gl)))
for l in gl[:12]:
    print("       . %s" % l[:190])
rc, gl = grep(CAND, ".github/workflows/")
print("   candidate grep '.github/workflows/' | rc=%d | хитов %d (показываю 10)" % (rc, len(gl)))
for l in gl[:10]:
    print("       . %s" % l[:190])
print("   workflow-файлы кандидата:", sorted(os.listdir(os.path.join(WT, ".github/workflows"))))

print("\n=== 3. МАРКЕРЫ КОНФЛИКТА ВО ВСЁМ КАНДИДАТЕ (моя мерка, blob-level) ===")
files = g(["ls-tree", "-r", "--name-only", CAND]).stdout.decode("utf-8", "replace").splitlines()
print("   отслеживаемых файлов: %d" % len(files))
NEEDLES = ("<<<<<<<", "=======", ">>>>>>>", "|||||||", "<<<<<<< HEAD", ">>>>>>> ")
bad = []
for f in files:
    r = g(["show", "%s:%s" % (CAND, f)])
    if r.returncode != 0:
        continue
    b = r.stdout
    if b"\0" in b:
        continue
    t = b.decode("utf-8", "replace")
    for i, ln in enumerate(t.splitlines(), 1):
        s = ln.rstrip("\r")
        if s.startswith("<<<<<<<") or s.startswith(">>>>>>>") or s.startswith("|||||||") or s == "=======":
            bad.append((f, i, s[:70]))
print("   строк-маркеров: %d" % len(bad))
for x in bad[:15]:
    print("       . %s:%d | %r" % x)

print("\n=== 4. GENERATED: settings-register.json и SETTINGS.md ===")
reg = g(["show", "%s:terminal/data/settings-register.json" % CAND]).stdout.decode("utf-8")
j = json.loads(reg)
if isinstance(j, dict):
    print("   верхний ключ: %s" % sorted(j.keys())[:8])
    for k, v in j.items():
        if isinstance(v, list):
            print("   список %s: записей %d" % (k, len(v)))
        elif isinstance(v, dict):
            print("   объект %s: ключей %d" % (k, len(v)))
for ref, name in ((OURS, "ours"), (UP, "upstream"), (CAND, "candidate")):
    t = text_of(ref, "terminal/data/settings-register.json")
    try:
        d = json.loads(t)
        n = len(d.get("settings", d)) if isinstance(d, dict) else len(d)
    except Exception as e:
        n = "ошибка %s" % e
    md = text_of(ref, "docs/SETTINGS.md")
    print("   %-9s | register: записи %s | Б %s | SETTINGS.md строк %s | Б %s"
          % (name, n, len(t.encode()), len(md.splitlines()) if md else None, len(md.encode()) if md else None))

print("\n=== 5. СБОРКА: артефакты ===")
for p in ("G:/tmp/build-f73230",):
    if os.path.isdir(p):
        exe = []
        for root, dirs, fs in os.walk(p):
            for f in fs:
                if f.endswith(".exe"):
                    fp = os.path.join(root, f)
                    exe.append((os.path.getsize(fp), fp.replace(p, ".")))
            if len(exe) > 40:
                break
        exe.sort(reverse=True)
        print("   %s | каталог есть | .exe файлов %d | крупнейшие:" % (p, len(exe)))
        for s, f in exe[:8]:
            print("       . %13d Б  %s" % (s, f))
    else:
        print("   %s | НЕТ (каталог сборки недоступен или очищен)" % p)
