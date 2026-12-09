# -*- coding: utf-8 -*-
# Аудит прогонов ci.yml на GitHub Actions в форке: что зелёное по факту и переносимо ли это на новые tips.

"""`ci.yml` слоя pr/4 обязан работать не только в контейнере стенда, но и на hosted-раннере: именно он
попадётся мейнтейнеру как цвет PR. Локально я его собрать не могу (Go-тулчейна на хосте нет), поэтому
мерка отвечает на три вопроса по живому API и по git:

1. какие прогоны workflow `ci` вообще были в форке и чем закончились;
2. какое дерево (blob `ci.yml` и blob `stand/apt-deps.txt`) у каждого прогона - потому что переносить
   «было зелёно» на новый tip можно только при совпадении этих двух носителей: список apt-зависимостей
   и сами шаги гейта менялись в ходе серии;
3. какой из пяти новых tips ещё не имеет ни одного прогона (замер, а не предположение) и чем именно
   отличается его гейт-носитель от последнего зелёного прогона.

Мерка только читает. Токен берётся `git credential fill` внутри процесса и не печатается.
Запуск: python xsw_ci_runs_audit_2026-11-27.py
"""
import json
import re
import subprocess
import sys

REPO_DIR = r"E:/eXample/Documents/Source/Github/Fork/xswitcher"
OUT = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/measures/D120-ci-actions-audit.txt"
FORK = "bahooo22/xswitcher"
BASE = "34b0f04"
HASHES = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/hashes.txt"


def canon():
    """Tips и head_sha гейтов берутся из hashes.txt: после очередной складки файл перегенерируется живой
    мерой, а список sha в тексте скрипта молча проверял бы прежние деревья."""
    tips, gates, layer = {}, {}, None
    for line in open(HASHES, encoding="utf-8"):
        m = re.match(r"^(pr/(\d)-[a-z0-9-]+)\s+tip ([0-9a-f]{7})", line)
        if m:
            layer = "pr/" + m.group(2)
            tips[layer] = m.group(3)
            continue
        m = re.match(r"^\s*head_sha гейта = ([0-9a-f]{7,40})", line)
        if m and layer:
            gates[layer] = m.group(1)[:7]
    if len(tips) != 5 or len(gates) != 5:
        raise SystemExit("ПРЕКРАТИНО: из hashes.txt разобрано tips %d, гейтов %d" % (len(tips), len(gates)))
    return tips, gates


TIPS, VERIFY = canon()
log = []

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def emit(s):
    log.append(s)
    print(s)


def dump():
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(log) + "\n")


def git(*a):
    p = subprocess.run(["git", "-C", REPO_DIR] + list(a), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return p.returncode, p.stdout.decode("utf-8", "replace").strip()


def token():
    # Форму запроса брать как в работающем носителе xsw_post_push_accept: credential fill разбирает
    # построчно `protocol=`/`host=`, а не URL одной строкой.
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("ПРЕКРАТИНО: токен не взят из git credential fill")


def get(path, tok):
    import urllib.request
    req = urllib.request.Request("https://api.github.com" + path,
                                 headers={"Authorization": "token " + tok,
                                          "Accept": "application/vnd.github+json",
                                          "User-Agent": "xsw-ci-audit"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode("utf-8", "replace") or "{}")


def blobs(sha):
    """(blob ci.yml, blob apt-deps.txt, есть ли ci-verify.yml) для дерева конкретного прогона."""
    rc, ci = git("rev-parse", "--verify", "-q", "%s:.github/workflows/ci.yml" % sha)
    rc2, deps = git("rev-parse", "--verify", "-q", "%s:stand/apt-deps.txt" % sha)
    rc3, ver = git("rev-parse", "--verify", "-q", "%s:.github/workflows/ci-verify.yml" % sha)
    return (ci[:7] if rc == 0 else "нет", deps[:7] if rc2 == 0 else "нет",
            ver[:7] if rc3 == 0 else "нет")


def main():
    tok = token()
    emit("база серии %s; tips: %s" % (BASE, ", ".join("%s=%s" % kv for kv in TIPS.items())))
    want_ci, want_deps, _ = blobs(TIPS["pr/4"])
    emit("носители нового tip pr/4: ci.yml=%s, apt-deps.txt=%s" % (want_ci, want_deps))

    runs = get("/repos/%s/actions/runs?per_page=100" % FORK, tok).get("workflow_runs", [])
    emit("всего прогонов в форке (последняя страница API): %d" % len(runs))
    if not runs:
        emit("ПРЕКРАТИНО: список прогонов пуст - мерка не может быть зелёной")
        dump()
        return 2
    ci_runs = [r for r in runs if r.get("name") == "ci"]
    emit("из них workflow `ci`: %d" % len(ci_runs))
    green = []
    for r in ci_runs[:40]:
        head = r["head_sha"][:7]
        created = r["created_at"][:16]
        concl = r.get("conclusion")
        ci, deps, ver = blobs(head)
        same = "те же носители" if (ci, deps) == (want_ci, want_deps) else "ДРУГИЕ носители"
        emit("  %-9s %-8s [%s] %s @ %-28s ci.yml=%s deps=%s ci-verify=%s -> %s"
             % (r["event"], head, concl, created, r["head_branch"], ci, deps, ver, same))
        if concl == "success" and (ci, deps) == (want_ci, want_deps):
            green.append((head, r["head_branch"], r["html_url"]))
    emit("зелёных прогонов `ci` с носителями нового tip: %d%s"
         % (len(green), "" if green else " - ни одного, переносить доказательство не с чего"))
    for g in green[:5]:
        emit("  эталон: %s @ %s %s" % g)

    # падение: что именно упало в первых непарных прогонах серии
    for r in [x for x in ci_runs if x.get("conclusion") == "failure"][:4]:
        jobs = get("/repos/%s/actions/runs/%s/jobs?per_page=30" % (FORK, r["id"]), tok).get("jobs", [])
        for j in jobs:
            for s in j.get("steps", []):
                if s.get("conclusion") == "failure":
                    emit("  упавший шаг прогона %s (%s): %r" % (r["head_sha"][:7], j["name"], s["name"]))

    emit("")
    emit("=== покрытие пяти новых tips ===")
    seen = {r["head_sha"][:7] for r in runs}
    for k in sorted(TIPS):
        emit("  tip pr/%s: %s  прогон есть: %s | verify %s: прогон есть: %s"
             % (k[-1], TIPS[k], TIPS[k] in seen, VERIFY[k], VERIFY[k] in seen))
    unc = [k for k in TIPS if TIPS[k] not in seen and VERIFY[k] not in seen]
    emit("слоёв без единого прогона: %d (%s) - это ожидаемо до пула, пуш и есть шаг владельца"
         % (len(unc), ",".join(sorted(unc))))
    emit("контрпроверка: подставленный sha 0000000 даёт «прогон есть: %s»"
         % ("0000000" in seen))
    dump()
    return 0


sys.exit(main())
