# -*- coding: utf-8 -*-
# Сводная Verification-мерка серии после складки gofmt: пункты раздела Verification плана keen-flint-lynx,
# которые замеряются локально (без сети). Вывод - одна строка на проверку с явным ВЕРНО/НАРУШЕНО.
import re
import subprocess
import sys

if hasattr(sys.stdout, "reconfigure"):
    # Без этого перенаправление в файл пишет cp866, и UTF-8-поиск по носителю молчит: снимок выглядит
    # пустым при зелёном прогоне.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO = "E:/eXample/Documents/Source/Github/Fork/xswitcher"
HASHES = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/hashes.txt"
BASE = "34b0f04"
fails = []


def canon_tips():
    """Tips читаются из hashes.txt, а не зашиты литералом: файл перегенерируется живой мерой после
    каждой складки, а мерка с sha в тексте молча проверяла бы старые деревья."""
    tips = {}
    for line in open(HASHES, encoding="utf-8"):
        m = re.match(r"^(pr/\d-[a-z0-9-]+)\s+tip ([0-9a-f]{7})\s+\(([0-9a-f]{40})\)", line)
        if m:
            tips[m.group(1)] = m.group(2)
    if len(tips) != 5:
        raise SystemExit("ПРЕКРАТИНО: из hashes.txt разобрано %d tips, а не 5" % len(tips))
    return tips


TIPS = canon_tips()


def sh(*args):
    p = subprocess.run(["git", "-C", REPO] + list(args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def check(label, ok, detail):
    print(("ВЕРНО   " if ok else "НАРУШЕНО") + " | " + label + " | " + detail)
    if not ok:
        fails.append(label)


# 1. syslogger не осталось ни в одном из пяти деревьев
for name, tip in TIPS.items():
    rc, out = sh("grep", "-c", "-e", "SYSLOG", "-e", "log/syslog", tip, "--", "src/")
    hits = {}
    for line in out.splitlines():
        if ":" in line:
            hits[line.rsplit(":", 1)[0]] = int(line.rsplit(":", 1)[1])
    total = sum(hits.values())
    check("%s: SYSLOG в src/ = 0" % name, total == 0, "сумма %d по %d файлам" % (total, len(hits)))

# 2. logwriter_test.go отсутствует во всех пяти
for name, tip in TIPS.items():
    rc, out = sh("ls-tree", "--name-only", tip, "src/logwriter_test.go")
    check("%s: src/logwriter_test.go удалён" % name, out.strip() == "", "вывод %r" % out.strip())

# 3. цепочка слоёв и база
order = list(TIPS.items())
for (a, ta), (b, tb) in zip(order, order[1:]):
    rc, _ = sh("merge-base", "--is-ancestor", ta, tb)
    check("%s -> предок %s" % (a, b), rc == 0, "rc=%d" % rc)
rc, _ = sh("merge-base", "--is-ancestor", BASE, TIPS["pr/1-daemon-rig"])
check("база %s -> предок pr/1" % BASE, rc == 0, "rc=%d" % rc)
rc, _ = sh("merge-base", "--is-ancestor", "cd41554", TIPS["pr/5-donations"])
check("cd41554 вне серии (дропнут)", rc != 0, "rc=%d" % rc)

# 4. локальные ветки совпадают с записанными tips
for name, tip in TIPS.items():
    rc, out = sh("rev-parse", name)
    full = out.split()[-1] if out else ""
    check("ветка %s == %s" % (name, tip), full.startswith(tip), "rev-parse %s" % full[:7])

# 5. Signed-off-by во всех коммитах кумулятива
for name, tip in TIPS.items():
    rc, out = sh("log", "--format=%B%x00", "%s..%s" % (BASE, tip))
    bodies = [b for b in out.split("\x00") if b.strip()]
    missing = [b.splitlines()[0][:48] for b in bodies if "Signed-off-by:" not in b]
    check("%s: Signed-off-by %d/%d" % (name, len(bodies) - len(missing), len(bodies)),
          not missing, "без подписи: %s" % (missing[:2] or "нет"))

# 6. откат через backup-тег возвращает опубликованный ранее tip
pub = {"pr/1-daemon-rig": "0b09572", "pr/2-packages-gui": "bfd707b", "pr/3-i18n-themes": "a170b21",
       "pr/4-rig-ci-release": "42f9d71", "pr/5-donations": "28731ac"}
for name, old in pub.items():
    tag = "backup/pre-rebase-34b0f04-2026-11-26-pr" + name.split("/")[1].split("-")[0]
    rc, out = sh("rev-parse", tag + "^{}")  # теги аннотированные: без ^{} мерка читает sha tag-объекта
    got = out.split()[-1] if out else ""
    check("%s: тег отката на %s" % (name, old), got.startswith(old), "peeled %s" % got[:7])
    rc, out = sh("for-each-ref", "--format=%(objecttype)", "refs/tags/" + tag)
    print("         (тип тега %s)" % (out.split()[-1] if out.split() else "ПУСТО"))

# 7. тела PR: длина и наличие сравнительной ссылки
import glob
import os
for f in sorted(glob.glob(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/pr-bodies/pr*.md")):
    lines = open(f, encoding="utf-8").read().splitlines()
    n = len(lines)
    has_cmp = any("compare/" in l for l in lines)
    check("%s: <=30 строк и есть compare-ссылка" % os.path.basename(f), n <= 30 and has_cmp,
          "строк %d, compare=%s" % (n, has_cmp))

print("итог: нарушений %d" % len(fails))
if fails:
    for x in fails:
        print("  - " + x)
sys.exit(1 if fails else 0)
