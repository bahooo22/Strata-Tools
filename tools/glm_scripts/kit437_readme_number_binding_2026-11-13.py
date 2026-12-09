#!/usr/bin/env python3
"""Привязка чисел-весов из README к первичнику прогонов.

Зачем: задача 358 требует вписать в README-пару числа конкретного прогона. Прежде чем
писать, надо знать, какому прогону принадлежит каждое число, иначе документация снова
будет прикрывать один прогон номером другого (так уже было с красным прогоном 11).

Мера делает два шага и сводит их:
  1) собирает из файлов документации все строки с весом в байтах (9-12 цифр) и все id
     прогонов Actions;
  2) по первичнику API берёт у каждого упомянутого прогона артефакты (имя и размер) и
     строку журнала `вес:`/`zip`, где встречается это число.
Число считается подтверждённым прогоном, только если его размер есть среди артефактов
этого прогона, среди ассетов релизов, оно печатается в журнале прогона ИЛИ его отдаёт
разбор центрального каталога (внутренние файлы архива и отдельные dll). Разбор внутреннего
архива делается для нескольких последних упомянутых прогонов, а не только для прогона 6:
вес прогона 11 настоящий, но лежит внутри артефакта именно его прогона.

Отдельная причина «не привязано, но и не вес» - id работы Actions: он подходит под тот же
шаблон из 9-12 цифр. Такое число снимается с проверки только при двух доказательствх - API
прогона отдаёт этот id среди своих работ, и в самой строке документации рядом стоит слово
«job» или «работ». Без второго доказательства число идёт общий перебор первичников.

Токен - `git credential fill` внутри скрипта, никогда не печатается.
Использование:
    python -X utf8 kit437_readme_number_binding_2026-11-13.py [файл ...]
Коды: 0 - все числа привязаны, 1 - есть непривязанные, 2 - вход или API недоступны.
"""
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

FILES = [
    r"C:/Projects/Strata-3060Ti/engine/README.md",
    r"C:/Projects/Strata-3060Ti/engine/packaging/kit/README.ru.md",
    r"C:/Projects/Strata-3060Ti/engine/packaging/kit/README.en.md",
    r"C:/Projects/Strata-3060Ti/engine-kit-kitall/README.md",
    r"C:/Projects/Strata-3060Ti/llama-kit/README.md",
]
REPO = {"engine": "bahooo22/Strata", "engine-kit-kitall": "bahooo22/Strata",
        "llama-kit": "bahooo22/llama.cpp"}
RX_BYTES = re.compile(r"\b\d{9,12}\b")
RX_RUN = re.compile(r"\b43\d{9}\b")


def norm(line):
    """Пробел между цифрами - разделитель разряда в тексте («852 112 426»), а не граница числа."""
    return re.sub(r"(?<=\d) (?=\d)", "", line)


def token():
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in (p.stdout or "").splitlines():
        k, _, v = line.partition("=")
        if k.strip() == "password" and v.strip():
            return v.strip()
    return None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


TOK = token()
if not TOK:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: git credential fill не вернул пароль")
    raise SystemExit(2)


def api(url, raw=False, tolerate=False):
    h = {"User-Agent": "kit437", "Accept": "application/vnd.github+json",
         "Authorization": "token " + TOK}
    try:
        if raw:
            opener = urllib.request.build_opener(NoRedirect)
            try:
                d = opener.open(urllib.request.Request(url, headers=h), timeout=180).read()
            except urllib.error.HTTPError as e:
                if e.code not in (301, 302, 303, 307, 308):
                    raise
                d = urllib.request.urlopen(urllib.request.Request(e.headers.get("Location")),
                                           timeout=300).read()
            return d.decode("utf-8", "replace")
        req = urllib.request.Request(url, headers=h)
        return json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if tolerate and e.code == 404:
            return None
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: HTTP %s на %s" % (e.code, url.split("?")[0]))
        raise SystemExit(2)
    except Exception as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s (%s)" % (url.split("?")[0], e))
        raise SystemExit(2)


def find_run(rid):
    """Прогон ищется в обоих форках: id из README Страты может относиться к сборке llama.cpp,
    прежняя редакция определяла репозиторий по имени файла и на таком id падала HTTP 404."""
    for repo in ("bahooo22/Strata", "bahooo22/llama.cpp"):
        meta = api("https://api.github.com/repos/%s/actions/runs/%s" % (repo, rid), tolerate=True)
        if meta:
            return repo, meta
    return None, None


targets = sys.argv[1:] or FILES
claim = {}   # число -> список "файл:строка"
ctx = {}     # число -> список текстов строк, где оно стоит (нужно для различения id работы)
runs = {}    # id прогона -> файл
read = 0
for path in targets:
    if not os.path.isfile(path):
        print("ПРОПУСК (нет файла): %s" % path)
        continue
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    read += 1
    for i, line in enumerate(text.splitlines(), 1):
        for m in RX_BYTES.finditer(norm(line)):
            claim.setdefault(m.group(0), []).append("%s:%d" % (os.path.basename(path), i))
            ctx.setdefault(m.group(0), []).append(norm(line))
        for m in RX_RUN.finditer(line):
            repo = "bahooo22/llama.cpp" if "llama-kit" in path.replace("\\", "/") else "bahooo22/Strata"
            runs.setdefault(m.group(0), (repo, "%s:%d" % (os.path.basename(path), i)))

print("файлов прочитано: %d из %d" % (read, len(targets)))
print("чисел-весов собрано: %d, id прогонов: %d" % (len(claim), len(runs)))
for num in sorted(claim, key=int):
    print("  %s -> %s" % (num, ", ".join(claim[num])))

# Первичник: артефакты и журнал каждого упомянутого прогона.
sizes = {}   # размер -> список источников (прогон/тег, имя)
run_repo = {}
for rid, (guess, where) in sorted(runs.items()):
    repo, meta = find_run(rid)
    if not meta:
        print("прогон %s: НЕ НАЙДЕН ни в одном форке - [%s]" % (rid, where))
        continue
    run_repo[rid] = repo
    arts = api("https://api.github.com/repos/%s/actions/runs/%s/artifacts?per_page=100"
               % (repo, rid)).get("artifacts", [])
    print("прогон %s (%s): event=%s conclusion=%s head_sha=%s артефактов=%d  [%s]"
          % (rid, repo, meta.get("event"), meta.get("conclusion"),
             str(meta.get("head_sha"))[:8], len(arts), where))
    for a in arts:
        print("   артефакт %s = %d байт" % (a.get("name"), a.get("size_in_bytes")))
        sizes.setdefault(str(a.get("size_in_bytes")), []).append((rid, a.get("name")))

# Ассеты релизов - тоже первичник: вес комплекта живёт именно там, а не в артефактах прогона.
for rel in api("https://api.github.com/repos/bahooo22/Strata/releases?per_page=20"):
    for a in rel.get("assets", []):
        print("ассет %s релиза %s = %d байт (state=%s)" % (a.get("name"), rel.get("tag_name"),
                                                           a.get("size"), a.get("state")))
        sizes.setdefault(str(a.get("size")), []).append((rel.get("tag_name"), a.get("name")))

# Третий первичник - байты из центрального каталога, вынутые диапазонными запросами.
# Артефакты и ассеты отдают только вес контейнера, а README утверждает байты отдельных dll
# и вес архива, лежащего ВНУТРИ артефакта прогона: без разбора каталога такие числа
# оставались «непривязанными», хотя они настоящие (замер 13.11, 16:04Z).
HERE = os.path.dirname(os.path.abspath(__file__))
CD_MEASURES = ["kit_release_asset_gate_2026-11-13.py",
               "kit440_artifact_inner_weight_2026-11-13.py"]


def cd_script(name):
    """Мера ищется сначала рядом с собой (копия в glm/scripts), потом в рабочей E:/tmp:
    перенесённая в хранилище копия не должна ссылаться на одноразовый каталог."""
    for d in (HERE, r"E:\tmp"):
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return p
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: мера %s не найдена ни рядом, ни в E:\\tmp" % name)
    raise SystemExit(2)


cd_failed = []
for script_name in CD_MEASURES:
    label = "ассет релиза" if "asset_gate" in script_name else "артефакт прогона"
    p = subprocess.run([sys.executable, "-X", "utf8", cd_script(script_name)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    rows = re.findall(r"(\S.*?) = (\d{6,}) байт", p.stdout or "")
    for name, num in rows:
        sizes.setdefault(num, []).append(("центральный каталог: %s" % label, name))
    total = re.search(r"CUDA-рантайм в архиве: \d+ файлов, (\d+) байт", p.stdout or "")
    if total:
        sizes.setdefault(total.group(1), []).append(("центральный каталог: %s" % label,
                                                    "сумма dll CUDA-рантайма"))
    print("%s: разбор rc=%d, записей с байтами=%d" % (label, p.returncode, len(rows)))
    if not rows:
        cd_failed.append((label, p.returncode, (p.stdout or p.stderr or "")[-160:]))

# Окно прогонов, по которым делаются дорогие запросы - разбор внутреннего архива и журналы.
# Ограничение обязательно: без него мера скачала бы логи всех упомянутых в документации прогонов.
WINDOW = sorted(run_repo, reverse=True)[:4]

# id работ того же окна: они подходят под шаблон числа из 9-12 цифр, но весом не являются.
# Снимается с проверки такое число только при двух доказательствах - API прогона отдаёт этот id
# среди своих работ, и в строке документации рядом стоит «job» или «работ». По одной лишь форме
# числа снимать нельзя: настоящий вес мог бы случайно совпасть с id и уйти непроверенным.
jobids = {}
jobs_cache = {}
for rid in WINDOW:
    jobs = api("https://api.github.com/repos/%s/actions/runs/%s/jobs?per_page=60"
               % (run_repo[rid], rid)).get("jobs", [])
    jobs_cache[rid] = jobs
    for j in jobs:
        jobids[str(j["id"])] = (rid, j.get("name"))
print("окно прогонов: %s - id работ в нём: %d" % (", ".join(WINDOW), len(jobids)))

# Тот же kit440, но с id прогона аргументом: прежде вызывался только прогон 6, из-за чего вес
# прогона 11 (852 112 426) оставался настоящим, но непривязанным - он лежит в центральном
# каталоге артефакта именно своего прогона (замер 13.11, 16:45Z).
INNER = "kit440_artifact_inner_weight_2026-11-13.py"
for rid in WINDOW:
    p = subprocess.run([sys.executable, "-X", "utf8", cd_script(INNER), rid],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    rows = re.findall(r"(\S.*?) = (\d{6,}) байт", p.stdout or "")
    for name, num in rows:
        sizes.setdefault(num, []).append(("центральный каталог: архив внутри артефакта %s" % rid, name))
    print("прогон %s: внутренний разбор rc=%d, записей с байтами=%d" % (rid, p.returncode, len(rows)))

print("\n=== привязка чисел ===")
unbound = 0
for num in sorted(claim, key=int):
    if num in runs:
        # id прогона подходит под тот же шаблон, что и вес в байтах: привязка веса к нему бессмысленна
        continue
    if num in jobids and any("job" in c.lower() or "работ" in c for c in ctx[num]):
        print("  %s: id работы прогона %s (%s), а не вес - привязка к первичнику к нему не применяется"
              % (num, jobids[num][0], jobids[num][1]))
        continue
    hit = sizes.get(num)
    if hit:
        print("  %s: подтверждено первичником - %s (%s)" % (num, hit[0][1], hit[0][0]))
        continue
    # ни в артефактах, ни в ассетах: проверяем журналы упомянутых прогонов на строку веса;
    # перебор ограничен окном, иначе мера скачивает гигабайты логов
    found = []
    for rid in WINDOW:
        repo = run_repo[rid]
        for j in jobs_cache[rid]:
            log = api("https://api.github.com/repos/%s/actions/jobs/%s/logs" % (repo, j["id"]),
                      raw=True)
            for line in log.splitlines():
                if num in line and ("вес" in line or "zip" in line.lower() or "size" in line.lower()):
                    found.append((rid, line.strip()[:150]))
                    break
            if found:
                break
        if found:
            break
    if found:
        print("  %s: в журнале прогона %s: %s" % (num, found[0][0], found[0][1]))
    else:
        print("  %s: НЕ ПРИВЯЗАНО - ни артефакта такого размера, ни строки журнала "
              "среди %d упомянутых прогонов (место в тексте: %s)"
              % (num, len(runs), ", ".join(claim[num][:3])))
        unbound += 1

print("\nИТОГ: чисел=%d непривязанных=%d" % (len(claim), unbound))
if cd_failed:
    for label, rc, tail in cd_failed:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: разбор «%s» вернул rc=%d без записей: %s"
              % (label, rc, tail.replace("\n", " ")))
    raise SystemExit(2)
raise SystemExit(1 if unbound else (0 if claim else 2))
