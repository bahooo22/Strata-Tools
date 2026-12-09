"""Обновление тел PR #16-#20 на месте (PATCH) - режима для этого в `publish_pr_series.ps1` нет.

`-Check`/-`-Go` скрипта публикации только сверяют и СОЗДАЮТ PR, а `patch_pr_body_1126.py` - инструмент
другого проекта (`bahooo22/github_desktop`). План же требует обновить пять существующих тел, иначе
опубликованный текст остаётся с числами и sha прежнего поколения.

Гейт по порядку: тело описывает новые tips, поэтому PATCH до пуша запрещён - пока `head.sha` PR'а не
равен tip'у слоя из `hashes.txt`, скрипт только показывает разницу. Номера PR берутся из тех же строк
канона, что и теги страховки (суффикс `-prN`), а не из порядка в файле. Тело обязано пройти те же
контракты, что сверяет приёмка: длина <=30 строк, compare-ссылка, третья строка объявляет базу.
"""

import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SES = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session"
HASHES = os.path.join(SES, "hashes.txt")
REPO_DIR = "E:/eXample/Documents/Source/Github/Fork/xswitcher"
API = "https://api.github.com"
UPSTREAM = "ds-voix/xswitcher"
LAYERS = ["pr/1", "pr/2", "pr/3", "pr/4", "pr/5"]
MAX_LINES = 30


def canon():
    """tip слоя, номер PR и заголовок слоя - из одного носителя."""
    text = open(HASHES, encoding="utf-8").read()
    tips = {}
    for line in text.split("\n"):
        m = re.match(r"^(pr/\d)-[a-z0-9-]+\s+tip\s+([0-9a-f]{7})\s+\(([0-9a-f]{40})\)", line)
        if m:
            tips[m.group(1)] = m.group(3)
    prs = {}
    for m in re.finditer(r"#(\d+) \w+ \(было [0-9a-f]{7} до перебазы; старый tip зафиксирован тегом \S*pr(\d)\)",
                         text):
        prs["pr/" + m.group(2)] = int(m.group(1))
    if len(tips) != 5 or len(prs) != 5:
        raise SystemExit("ПРЕКРАТИНО: из hashes.txt разобрано tips %d, PR %d - надо по 5"
                         % (len(tips), len(prs)))
    return [(L, tips[L], prs[L]) for L in LAYERS]


def token():
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    p = subprocess.run(["git", "credential", "fill"], cwd=REPO_DIR,
                       input="protocol=https\nhost=github.com\n\n",
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env)
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    raise SystemExit("ПРЕКРАТИНО: git credential fill не выдал password")


TOK = None


def api(path, method="GET", payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"Authorization": "Bearer " + TOK,
                                          "Accept": "application/vnd.github+json",
                                          "User-Agent": "BaHooo-fork-pr",
                                          "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def body_file(layer):
    return os.path.join(SES, "pr-bodies", layer.replace("/", "") + ".md")


def check_body(layer, path):
    """Те же контракты, что у приёмки: длина, compare-ссылка, объявление базы третьей строкой."""
    text = open(path, encoding="utf-8").read()
    # Счёт как `wc -l`: хвостовый перевод строки не строка. Иначе эта мерка даёт 28/26/30, а приёмка и
    # ответ мейнтейнеру ("23-29 lines each") - 27/25/29, и расхождение выглядит как дефект тела.
    lines = text.rstrip("\n").split("\n")
    problems = []
    if len(lines) > MAX_LINES:
        problems.append("строк %d, а договор <=%d" % (len(lines), MAX_LINES))
    if "compare/" not in text:
        problems.append("нет compare-ссылки на слой")
    third = lines[2] if len(lines) > 2 else ""
    if "main" not in third or UPSTREAM not in third:
        problems.append("третья строка не объявляет базу main в %s: %r" % (UPSTREAM, third[:60]))
    if not lines[0].startswith("# "):
        problems.append("первая строка не заголовок")
    return text, len(lines), problems


def main(send=False):
    global TOK
    problems = []
    rows = []
    print("=== локальные тела (носитель: hashes.txt, PR-номера из суффиксов тегов) ===")
    for layer, tip, number in canon():
        path = body_file(layer)
        if not os.path.isfile(path):
            problems.append("%s: файла тела %s нет" % (layer, path))
            continue
        text, nlines, bp = check_body(layer, path)
        problems += ["%s: %s" % (layer, p) for p in bp]
        rows.append((layer, tip, number, path, text, nlines))
        print("  #%-4d %-6s tip %s  строк %2d  файл %s" % (number, layer, tip[:7], nlines,
                                                            os.path.basename(path)))
    if problems:
        for p in problems:
            print("НАХОДКА: %s" % p)
        print("итог: находок %d - PATCH не выполнен" % len(problems))
        return 1
    TOK = token()
    print("=== живое состояние PR: гейт «тела описывают только запушенные tips» ===")
    todo = []
    for layer, tip, number, path, text, nlines in rows:
        pr = api("/repos/%s/pulls/%d" % (UPSTREAM, number))
        if "_error" in pr:
            problems.append("#%d: API вернул %s" % (number, pr["_error"]))
            continue
        head = pr["head"]["sha"]
        cur = pr["body"] or ""
        same = cur == text
        mark = "тело совпадает" if same else "тело отличается (%d -> %d символов)" % (len(cur), len(text))
        print("  #%-4d head %s  канон %s  %s  %s"
              % (number, head[:7], tip[:7], "OK" if head == tip else "ПУШ НЕ СДЕЛАН", mark))
        if head != tip:
            problems.append("#%d: head %s != tip слоя %s - PATCH отклонён, тело описывало бы sha, которых "
                            "ещё нет на remote" % (number, head[:7], tip[:7]))
            continue
        if not same:
            todo.append((number, text))
    if problems:
        for p in problems:
            print("НАХОДКА: %s" % p)
    print("=== итог ===")
    print("  тел к обновлению: %d, находков: %d, режим: %s"
          % (len(todo), len(problems), "send" if send else "dry (записи нет)"))
    if problems:
        print("  PATCH не выполнен")
        return 1
    if not send:
        print("  dry: всё готово к PATCH, для записи запусти с --send")
        return 0
    for number, text in todo:
        upd = api("/repos/%s/pulls/%d" % (UPSTREAM, number), method="PATCH", payload={"body": text})
        print("  #%d updated_at=%s body_len=%d state=%s mergeable_state=%s"
              % (number, upd.get("updated_at"), len(upd.get("body") or ""), upd.get("state"),
                 upd.get("mergeable_state")))
    print("итог: PATCH выполнен для %d тел" % len(todo))
    return 0


def selftest():
    """Гейт обязан краснеть по каждому классу: длинное тело (именно Число строк, а не длинная строка -
    первая редакция подливала 400 символов в одну и не проверяла ничего) и объявление базы."""
    layer, tip, number = canon()[0]
    path = body_file(layer)
    text = open(path, encoding="utf-8").read()
    long_body = text + "\n" + "\n".join("лишний абзац %d" % i for i in range(MAX_LINES))
    tmp = path + ".selftest"
    good_third = text.split("\n")[2]
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(long_body)
    _, n1, p1 = check_body(layer, tmp)
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace(good_third, "base: master elsewhere", 1))
    _, n2, p2 = check_body(layer, tmp)
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace("compare/", "сравнение/", 1))
    _, n3, p3 = check_body(layer, tmp)
    os.remove(tmp)
    print("=== контрпроверка гейтов тела ===")
    print("  тело %d строк -> находок %d" % (n1, len(p1)))
    print("  база не объявлена -> находок %d" % len(p2))
    print("  нет compare-ссылки -> находок %d" % len(p3))
    ok = bool(p1) and bool(p2) and bool(p3)
    print("итог: %s" % ("гейт живой" if ok else "ПРЕКРАТИНО: гейт тела не краснеет"))
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    sys.exit(main(send="--send" in sys.argv))
