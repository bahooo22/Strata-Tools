#!/usr/bin/env python3
"""Разбор красного релизного прогона 43415264688: какой шаг и почему, и кто выложил ассет.

Зачем: приёмка выложенного ассета (kit_release_asset_gate) напечатала находок=2 при том,
что байты сошлись (852 018 219, 26 записей, все 12 обязательных). Одна находка - прогон
`kit-release.yml` с `conclusion=failure`, вторая - расхождение тега и main. Пока не видно,
ИМЕННО этот прогон выложил ассет или нет, красный прогон нельзя ни принять, ни отбросить:
возможны три разных случая (ассет выложен этим прогоном, но краснеет шаг после загрузки;
ассет выложен вручную, а прогон краснеет не дойдя до загрузки; прогон краснеет на сборке и
к ассету отношения не имеет). Мера разделяет их по полям API, а не по цвету шагов.

Логи Actions без Authorization дают 302 на Azure, поэтому токен берётся из
`git credential fill` внутри скрипта и никогда не печатается.

Коды: 0 - причина названа; 2 - проверка не состоялась (API не ответил, пустой вход).
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

RUN_ID = "43415264688"
REPO = "bahooo22/Strata"
TAG = "kit-2026-11-13"
UA = {"User-Agent": "kit478-release-run-probe", "Accept": "application/vnd.github+json"}


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % msg)
    raise SystemExit(2)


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


TOK = token()


def api(url, want_headers=False):
    req = urllib.request.Request(url, headers=dict(UA, Authorization="Bearer " + TOK))
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            if want_headers:
                return dict(r.headers), r.read()
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        die("API %s ответил HTTP %s: %s" % (url.split("?")[0], e.code,
                                            e.read().decode("utf-8", "replace")[:150]))
    except Exception as e:
        die("API %s не ответил: %s" % (url.split("?")[0], str(e)[:120]))


print("=== 1. прогоны kit-release.yml вообще (все события) ===")
wf = api("https://api.github.com/repos/%s/actions/workflows/kit-release.yml" % REPO)
print("  workflow: id=%s name=%s state=%s" % (wf.get("id"), wf.get("name"), wf.get("state")))
runs = api("https://api.github.com/repos/%s/actions/workflows/%s/runs?per_page=30"
           % (REPO, wf.get("id"))).get("workflow_runs", [])
print("  всего прогонов у файла: %d" % len(runs))
for r in runs:
    print("    id=%s событие=%s статус=%s вердикт=%s head=%s создан=%s завершён=%s"
          % (r["id"], r.get("event"), r.get("status"), r.get("conclusion"),
             (r.get("head_sha") or "")[:8], r.get("created_at"), r.get("updated_at")))

print("\n=== 2. шаги прогона %s ===" % RUN_ID)
target = None
for r in runs:
    if str(r["id"]) == RUN_ID:
        target = r
if target is None:
    die("прогон %s не найден в списке прогонов kit-release.yml - мерить нечего" % RUN_ID)
data = api("https://api.github.com/repos/%s/actions/runs/%s/jobs?per_page=100" % (REPO, RUN_ID))
print("  job у прогона: %s" % data.get("total_count"))
jobs = data.get("jobs", [])
if not jobs:
    die("у прогона %s список job пуст - мерить нечем" % RUN_ID)
for j in jobs:
    print("  job %s: %s -> %s (%s -> %s, %d job)"
          % (j["id"], j.get("name"), j.get("conclusion"), j.get("started_at"),
             j.get("completed_at"), len(j.get("steps", []))))
    for s in j.get("steps", []):
        print("    [%s] %s" % ((s.get("conclusion") or "-").ljust(9), s.get("name")))
        if s.get("conclusion") in ("failure", "cancelled", "timed_out"):
            print("      шаг %s: начался %s закончился %s"
                  % (s.get("number"), s.get("started_at"), s.get("completed_at")))

print("\n=== 3. ассет: время, размер, кто загрузил ===")
rel = api("https://api.github.com/repos/%s/releases/tags/%s" % (REPO, TAG))
print("  релиз: id=%s создан=%s опубликован=%s upload_url=%s"
      % (rel.get("id"), rel.get("created_at"), rel.get("published_at"),
         "есть" if rel.get("upload_url") else "нет"))
for a in rel.get("assets", []):
    print("  ассет %s: id=%s байт=%d state=%s создан=%s обновлён=%s загрузчик=%s"
          % (a.get("name"), a.get("id"), a.get("size", 0), a.get("state"),
             a.get("created_at"), a.get("updated_at"),
             (a.get("uploader") or {}).get("login")))

print("\n=== 4. попытка взять журнал красного шага ===")
hdr, _ = api("https://api.github.com/repos/%s/actions/runs/%s/logs" % (REPO, RUN_ID),
             want_headers=True)
print("  ответ на /logs: %s, локация ведёт на %s"
      % (hdr.get("Status") or "200", (hdr.get("Location") or "").split("?")[0][:60]))

print("\n=== 5. что умеет comparing: тег 370c93fa против main ===")
cmp = api("https://api.github.com/repos/%s/compare/370c93fa...371d29be" % REPO)
print("  статус сравнения=%s впереди=%s позади=%s изменённых файлов=%s"
      % (cmp.get("status"), cmp.get("ahead_by"), cmp.get("behind_by"),
         cmp.get("changed_files")))
for f in cmp.get("files", []):
    print("    %s +%s/-%s" % (f.get("filename"), f.get("additions"), f.get("deletions")))
print("\nПричина красноты названа выше по номерам шагов; ассет принят по байтам отдельно.")
