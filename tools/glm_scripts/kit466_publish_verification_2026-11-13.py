#!/usr/bin/env python3
"""Приёмка публикации после пуша: числа на живых копиях и отсутствие реакций на пуш.

Зачем: коммиты 509a2e66 (Strata main) и dc171e129 (llama.cpp bench-3060ti) правят только
документацию, и «закоммичено» не равно «видно по ссылке». Мера читает ПУБЛИЧНЫЕ копии
тем же анонимным способом, каким их читает посторонний человек (raw.githubusercontent
без Authorization), и отдельно перечисляет прогоны Actions, созданные после пуша:
компиляция обязана запускаться только по требованию, поэтому любой прогон с событием
`push` после времени пуша был бы дефектом триггеров, а не удачей. Пушей два, поэтому и окна
два: окно A - документация (в нём уже найден и закрыт один push-прогон чужого унаследованного
workflow), окно B - удаление этих workflow после 17:03Z, и в нём прогонов быть не должно вовсе.

Контроль обязательен: тем же текстом ищется заведомо несуществующее число. Если бы тело
оказалось пустым, «ноль вхождений» выглядело бы как «старого числа нет» - поэтому размер
входа печатается для каждой копии, а пустой вход даёт rc=2.

Коды: 0 - всё видно, push-прогонов нет; 1 - расходимость; 2 - проверка не состоялась.
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

UA = {"User-Agent": "kit466-publish-verify", "Accept": "application/vnd.github+json"}
NEW = "852 018 219"
OLD = "852 112 426"
BOGUS = "999 888 777"
PUSHED_AT = "2026-11-13T16:53:00Z"
# Первый пуш (документация) поднял в форке llama прогон build-cann.yml - это найденный дефект,
# он остаётся в выводе справочно. Второй пуш - удаление унаследованных workflow (0b745627e),
# после него прогонов быть не должно: это и есть проверка «только по требованию».
CLEAN_PUSHED_AT = "2026-11-13T17:03:00Z"
# В первом окне дефект уже найден, назван и закрыт - он легально остаётся в истории прогонов.
# Разрешено РОВНО это имя и id: новый push-прогон в том же окне по-прежнему краснит меру.
KNOWN_DEFECT = {("43467376805", "push", "bahooo22/llama.cpp")}
# Прежний вес (852 112 426) живёт в тексте законно - в абзацах про прогон 11. Мера обязана
# отличать историю от устаревшего утверждения, иначе «красный» вердикт ничего не доказывает:
# вхождение разрешено, если в том же абзаце назван id прогона 11 или его дерево.
RUN11 = ("43422717479", "5db1fd60", "5db1fd6", "номер 11", "run 11", "kit-release-11")

# (метка, репозиторий, ветка, путь в дереве, что ищем)
COPIES = [
    ("Strata main: packaging/kit/README.ru.md", "bahooo22/Strata", "main",
     "packaging/kit/README.ru.md", NEW),
    ("Strata main: packaging/kit/README.en.md", "bahooo22/Strata", "main",
     "packaging/kit/README.en.md", NEW),
    ("Strata main: README.md", "bahooo22/Strata", "main", "README.md", NEW),
    ("Strata main: packaging/README.md", "bahooo22/Strata", "main", "packaging/README.md", None),
    ("llama bench-3060ti: README.ru.md", "bahooo22/llama.cpp", "bench-3060ti",
     "bench-3060ti/kit/README.ru.md", NEW),
    ("llama bench-3060ti: README.en.md", "bahooo22/llama.cpp", "bench-3060ti",
     "bench-3060ti/kit/README.en.md", NEW),
]
# Локальные проверки расхождения с remote-ом: (репозиторий, remote, ветка)
REPOS = [
    ("C:/Projects/Strata-3060Ti/engine", "origin", "main"),
    ("C:/Projects/Strata-3060Ti/llama.cpp", "fork", "bench-3060ti"),
]


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % msg)
    raise SystemExit(2)


def raw(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        die("raw %s не ответила: %s" % (url.split("?")[0], str(e)[:100]))


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        die("git credential fill отказал: %s" % p.stderr.strip()[:100])
    for line in p.stdout.splitlines():
        k, _, v = line.partition("=")
        if k.strip() == "password" and v.strip():
            return v.strip()
    die("в credential fill нет password для github.com")


def api(url, tok):
    req = urllib.request.Request(url, headers=dict(UA, Authorization="Bearer " + tok))
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        die("API %s не ответил: %s" % (url.split("?")[0], str(e)[:100]))


bad = 0


def old_context_hits(body):
    """Делит вхождения прежнего веса на историю и на «вне контекста»: история обязана называть
    прогон 11 в том же абзаце (окно +-3 строки). Без этого различения мера краснела бы на
    двух настоящих абзацах про прогон 11 и теряла бы способность ловить настоящий расход."""
    lines = body.splitlines()
    hist = stray = 0
    for i, ln in enumerate(lines):
        if OLD not in ln:
            continue
        window = " ".join(lines[max(0, i - 3):i + 4])
        if any(k in window for k in RUN11):
            hist += 1
        else:
            stray += 1
            print("      строка %d: прежний вес без ссылки на прогон 11: %s"
                  % (i + 1, ln.strip()[:90]))
    return hist, stray


print("=== 1. локальное дерево против published ===")
for repo, remote, branch in REPOS:
    if subprocess.run(["git", "-C", repo, "fetch", remote], capture_output=True).returncode != 0:
        die("fetch %s в %s не отработал" % (remote, repo))
    a = subprocess.run(["git", "-C", repo, "rev-list", "--count",
                        "%s/%s..%s" % (remote, branch, branch)],
                       capture_output=True, text=True).stdout.strip()
    b = subprocess.run(["git", "-C", repo, "rev-list", "--count",
                        "%s..%s/%s" % (branch, remote, branch)],
                       capture_output=True, text=True).stdout.strip()
    tip = subprocess.run(["git", "-C", repo, "rev-parse", "--short", branch],
                         capture_output=True, text=True).stdout.strip()
    ok = (a == "0" and b == "0")
    print("  %s %s: вперёд=%s назад=%s tip=%s -> %s"
          % (repo.split("/")[-2], branch, a, b, tip, "синхронно" if ok else "РАСХОЖДЕНИЕ"))
    if not ok:
        bad += 1

print("\n=== 2. живые публичные копии (анонимно, без токена) ===")
for label, repo, branch, path, want in COPIES:
    url = "https://raw.githubusercontent.com/%s/%s/%s" % (repo, branch, path)
    status, body = raw(url)
    if status != 200:
        print("  %s: HTTP %s - копия не отдана" % (label, status))
        bad += 1
        continue
    if not body:
        die("копия %s вернула 200 с пустым телом - мерить нечем" % label)
    n_new = body.count(NEW)
    n_hist, n_stray = old_context_hits(body)
    n_bogus = body.count(BOGUS)
    tail = ""
    if want:
        good = n_new > 0 and n_stray == 0 and n_bogus == 0
        tail = "новое=%d прежнего веса: история=%d вне контекста=%d%s -> %s" % (
            n_new, n_hist, n_stray,
            " (бита=%d)" % n_bogus if n_bogus else "",
            "ок" if good else "РАСХОЖДЕНИЕ")
        if not good:
            bad += 1
    else:
        tail = "строк=%d (совпадение веса не ожидается)" % body.count("\n")
    print("  %s: байт=%d %s" % (label, len(body.encode("utf-8")), tail))

print("\n=== 3. прогоны Actions после двух пушей (компилляция - только по требованию) ===")
print("  окно A: пуш документации %s; окно B: пуш удаления workflow %s" % (PUSHED_AT, CLEAN_PUSHED_AT))
tok = token()
for repo in ("bahooo22/Strata", "bahooo22/llama.cpp"):
    data = api("https://api.github.com/repos/%s/actions/runs?per_page=50" % repo, tok)
    runs = data.get("workflow_runs", [])
    win_a = [r for r in runs if (r.get("created_at") or "") > PUSHED_AT]
    win_b = [r for r in runs if (r.get("created_at") or "") > CLEAN_PUSHED_AT]
    print("  %s: всего=%d | окно A=%d | окно B=%d"
          % (repo, data.get("total_count", 0), len(win_a), len(win_b)))
    for r in win_a:
        line = ("    id=%s событие=%s статус=%s ветка=%s workflow=%s создан=%s"
                % (r["id"], r.get("event"), r.get("status"), r.get("head_branch"),
                   (r.get("name") or "")[:40], r.get("created_at")))
        known = (str(r["id"]), r.get("event"), repo) in KNOWN_DEFECT
        if known:
            print(line + "\n      известный дефект, закрыт коммитом 0b745627e - в окне A разрешён")
            continue
        print(line)
        if r.get("event") in ("push", "schedule"):
            print("      ДЕФЕКТ: компиляция ушла по %s, а не по требованию" % r.get("event"))
            bad += 1
    # Окно B - главный меркер: после удаления унаследованных workflow пуш не обязан поднимать ничего.
    for r in win_b:
        print("    ДЕФЕКТ: прогон после %s (удаление workflow не обязан его поднимать): "
              "id=%s событие=%s workflow=%s"
              % (CLEAN_PUSHED_AT, r["id"], r.get("event"), (r.get("name") or "")[:40]))
        bad += 1

print("\nИТОГ: расхождений=%d" % bad)
raise SystemExit(1 if bad else 0)
