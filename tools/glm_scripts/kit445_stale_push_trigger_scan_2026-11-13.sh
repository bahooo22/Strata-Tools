#!/bin/bash
# Поиск устаревших утверждений о триггерах компиляции комплекта. Фактические значения on: сняты с
# сервера мерой kit430 (kit-build.yml и kit-build-cuda.yml - только workflow_dispatch, kit-release.yml
# - release + workflow_dispatch). Здесь меряется обратная сторона: текст нашей документации, который
# обещает сборку "по push". Первая версия ловила 8 строк апстрима (docker.yml, docs/release.md,
# skills/code-review, tools/server/README-dev) - они к нашим триггерам отношения не имеют, поэтому
# совпадением считается только строка, где рядом назван комплект или его сборка. Мера прогоняется
# дважды: по настоящему дереву (ждём 0) и по контрольному файлу с посаженной строкой (ждём 1) -
# иначе зелёный вывод мог означать просто слабый шаблон.
# Коды: 0 - на дереве чисто и контроль найден; 1 - на дереве есть находки ИЛИ контроль не найден;
# 2 - проверка не состоялась (пустой вход, нечитаемый файл, нет каталога).
set -u
ENGINE="C:/Projects/Strata-3060Ti/engine"
LLAMA="C:/Projects/Strata-3060Ti/llama.cpp"
CTRL="E:/tmp/kit445_control"

rm -rf "$CTRL" 2>/dev/null
mkdir -p "$CTRL" || { echo "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: не создал $CTRL"; exit 2; }
cat > "$CTRL/stale.md" <<'MD'
The kit workflow compiles the CUDA servers on every push.
Комплект собирается при каждом пуше, это проверка автоматики.
Обычная строка без утверждения про триггер: пуши делай сама, я тоже могу.
MD

run_scan() {
  python -X utf8 - "$@" <<'PY'
import os, re, sys
# Проверяющий шаблон: "push" как триггер сборки - и только рядом с предметом автоматики комплекта.
TRIGGER = re.compile(r"(on every push|on each push|push(es)? (it |will |compil|build|trigger|start)"
                     r"|при каждом пуш|по каждому пуш|на каждый пуш|после пуш|при пуш|по пуш)", re.I)
SUBJECT = re.compile(r"(kit-build|kit_build|gpu-infer-kit|portable kit|комплект|сервер[аы]? движк"
                     r"|CUDA servers|сборк)", re.I)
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
                if TRIGGER.search(line) and SUBJECT.search(line):
                    hits += 1
                    print("%s:%d: %s" % (p.replace("\\", "/"), i, line.strip()[:200]))
if scanned == 0:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ни одного файла не прочитано")
    raise SystemExit(2)
print("вход: файлов прочитано=%d, каталогов пропущено=%d, находок=%d" % (scanned, len(skipped), hits))
raise SystemExit(1 if hits else 0)
PY
}

echo "== контроль: посаженные строки (ждём 2 находки) =="
run_scan "$CTRL"
echo "rc_control=$?"

echo
echo "== настоящее дерево обоих форков (ждём 0) =="
run_scan "$ENGINE" "$LLAMA" > "E:/tmp/out_kit445_stale_push.txt" 2>&1
rc_tree=$?
echo "rc_tree=$rc_tree"
cat "E:/tmp/out_kit445_stale_push.txt"
