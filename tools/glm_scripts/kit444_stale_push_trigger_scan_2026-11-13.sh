#!/bin/bash
# Поиск устаревших утверждений о триггерах компиляции. Фактические значения on: уже сняты с сервера
# мерой kit430 (E:/tmp/out_kit430c.txt: kit-build.yml и kit-build-cuda.yml - workflow_dispatch,
# kit-release.yml - release + workflow_dispatch), здесь же меряется обратная сторона: любой текст в
# документации и в самих workflow, который обещает сборку "по push", после этого перехода стал ложью.
# Коды: 0 - совпадений нет, 1 - есть находки, 2 - проверка не состоялась (пустой вход).
set -u
ENGINE="C:/Projects/Strata-3060Ti/engine"
LLAMA="C:/Projects/Strata-3060Ti/llama.cpp"

python -X utf8 - "$ENGINE" "$LLAMA" > "E:/tmp/out_kit444_stale_push.txt" 2>&1 <<'PY'
import os, re, sys
PATTERNS = re.compile(r"(on every push|on each push|push(es)? (it |will |compil|build|trigger|start)"
                      r"|при каждом пуш|по каждому пуш|на каждый пуш|после пуш|при пуш|по пуш)", re.I)
SKIP_EXACT = {"__pycache__", ".git", "node_modules", "run", ".venv", ".vs"}
skipped, hits, scanned = [], 0, 0
for root in sys.argv[1:]:
    if not os.path.isdir(root):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет каталога %s" % root)
        raise SystemExit(2)
    for dirpath, dirnames, filenames in os.walk(root):
        keep = []
        for d in sorted(dirnames):
            if d in SKIP_EXACT or d.startswith("build") or d == "dist":
                skipped.append(os.path.join(dirpath, d).replace("\\", "/"))
            else:
                keep.append(d)
        dirnames[:] = keep
        for name in filenames:
            if not name.lower().endswith((".md", ".yml", ".yaml", ".ps1", ".py", ".bat", ".sh")):
                continue
            p = os.path.join(dirpath, name)
            try:
                txt = open(p, encoding="utf-8", errors="replace").read()
            except OSError as e:
                print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: не читается %s (%s)" % (p, e))
                raise SystemExit(2)
            scanned += 1
            for i, line in enumerate(txt.splitlines(), 1):
                if PATTERNS.search(line):
                    hits += 1
                    print("%s:%d: %s" % (p.replace("\\", "/"), i, line.strip()[:200]))
if scanned == 0:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ни одного файла не прочитано")
    raise SystemExit(2)
print("вход: файлов прочитано=%d, каталогов пропущено=%d (%s)" % (
    scanned, len(skipped), ", ".join(skipped[:8]) + (" ..." if len(skipped) > 8 else "")))
print("ИТОГ: устаревших утверждений про push=%d" % hits)
raise SystemExit(1 if hits else 0)
PY
rc=$?
tail -n 25 "E:/tmp/out_kit444_stale_push.txt"
echo "rc_stale=$rc"
exit $rc
