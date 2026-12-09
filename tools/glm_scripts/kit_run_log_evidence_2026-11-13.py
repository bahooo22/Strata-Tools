#!/usr/bin/env python3
"""Первичник зелёного прогона: вытаскивает из журнала Actions строки самих мерк.

Зачем: «собранный в Actions exe/dll содержит наши патчи» и «формат архива проверен по
байтам» - это утверждения про живой прогон. Доказательство - не вывод диалога и не
память, а строки журнала: `rc(patch_markers)=`, вердикт по маркерам, `verify_zip:` и
число записей архива. Здесь они печатаются дословно с общим размером журнала.

Токен берётся `git credential fill` внутри скрипта и НИКОГДА не печатается; если
учётных данных нет - код 2 («проверка не состоялась»), а не «доказательств нет».

Использование:
    python -X utf8 kit_run_log_evidence_2026-11-13.py [run_id]
Коды: 0 - строки мерк найдены, 1 - прогон не зелёный или доказательств в журнале нет,
2 - журнал недоступен (нет токена, HTTP-ошибка, пустой ответ).
"""
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request

REPO = "bahooo22/Strata"
RUN = sys.argv[1] if len(sys.argv) > 1 else "43388763285"
PATTERNS = [
    # Значение печатается с именем движка: `rc(patch_markers strata)=0`, поэтому без закрывающей скобки.
    ("маркеры: rc шага", re.compile(r"rc\(patch_markers")),
    ("маркеры: вердикт", re.compile(r"(markers|МАРКЕРЫ|маркер)", re.I)),
    ("формат-гейт zip", re.compile(r"verify_zip")),
    ("записи архива", re.compile(r"(записе|entries|record)", re.I)),
    ("rc дорогих шагов", re.compile(r"rc\((pack_kit|build_kit|verify_zip|gh release upload)\)=")),
    ("публикация ассета", re.compile(r"(gh release upload|release upload|asset)", re.I)),
    ("мера веса", re.compile(r"kit-weight")),
    # Ниже - поля, которые обязаны попасть в блок «Меры прогона» тела релиза: цены настройки и
    # компиляции, число вызовов компилятора и компоновщика, доля CUDA-рантайма и числа cubin.
    ("цены сборки и вызовы", re.compile(
        r"(configure|настройк|компиляц|скомпилиров|линкова|compiler invocation|linker invocation)",
        re.I)),
    ("доля рантайма", re.compile(r"(рантайм|cuda.?runtime|redist)", re.I)),
    ("cubin и elf-proof", re.compile(r"(cubin|elf-proof|elf_proof)", re.I)),
    ("отказ/не состоялось", re.compile(r"(ОТКАЗ|ПРОВЕРКА НЕ СОСТОЯЛАСЬ|::error::|exit code|Error:)", re.I)),
]


def token():
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        return None
    for line in p.stdout.splitlines():
        k, _, v = line.partition("=")
        if k.strip() == "password" and v.strip():
            return v.strip()
    return None


def get(url, tok, raw=False):
    h = {"User-Agent": "kit-log-evidence", "Accept": "application/vnd.github+json"}
    if tok:
        h["Authorization"] = "token " + tok      # Bearer этот токен не принимает (401 от Azure)
    try:
        req = urllib.request.Request(url, headers=h)
        # Журнал отдаётся редиректом на Azure: Authorization GitHub-а туда уходить не должно,
        # иначе Azure отвечает InvalidAuthenticationInfo и доказательство не снимается вовсе.
        opener = urllib.request.build_opener(NoRedirect)
        try:
            resp = opener.open(req, timeout=180)
            data = resp.read()
        except urllib.error.HTTPError as e:
            if e.code not in (301, 302, 303, 307, 308):
                raise
            loc = e.headers.get("Location")
            if not loc:
                raise
            data = urllib.request.urlopen(urllib.request.Request(loc), timeout=300).read()
        return data.decode("utf-8", "replace") if raw else json.loads(data.decode("utf-8"))
    except urllib.error.HTTPError as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: HTTP %s на %s" % (e.code, url.split("?")[0]))
        raise SystemExit(2)
    except Exception as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s (%s)" % (url.split("?")[0], e))
        raise SystemExit(2)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


tok = token()
if not tok:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: git credential fill не вернул пароль для github.com")
    raise SystemExit(2)

run = get("https://api.github.com/repos/%s/actions/runs/%s" % (REPO, RUN), tok)
print("прогон %s: workflow=%s event=%s status=%s conclusion=%s head_sha=%s удалённая_ветка=%s"
      % (run.get("id"), run.get("name"), run.get("event"), run.get("status"),
         run.get("conclusion"), str(run.get("head_sha"))[:8], run.get("head_branch")))
jobs = get("https://api.github.com/repos/%s/actions/runs/%s/jobs?per_page=20" % (REPO, RUN), tok).get("jobs", [])
if not jobs:
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: у прогона нет jobs")
    raise SystemExit(2)
for j in jobs:
    print("  job %s: %s %s (шагов %d/%d успешных)" % (j.get("id"), j.get("name"), j.get("conclusion"),
                                                      sum(1 for s in j.get("steps", []) if s.get("conclusion") == "success"),
                                                      len(j.get("steps", []) or []), ))

log = get("https://api.github.com/repos/%s/actions/jobs/%s/logs" % (REPO, jobs[0]["id"]), tok, raw=True)
if not log.strip():
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: журнал пуст")
    raise SystemExit(2)
print("журнал: %d строк, %d байт" % (log.count("\n") + 1, len(log.encode("utf-8"))))
RAW = "E:/tmp/ev_raw_job%s.log" % jobs[0]["id"]
with open(RAW, "w", encoding="utf-8", errors="replace", newline="\n") as fh:
    fh.write(log)
print("сырой журнал сохранён: %s" % RAW)

lines = log.splitlines()
found_any = False
for label, rx in PATTERNS:
    hits = [l for l in lines if rx.search(l)]
    print("-- %s: строк=%d" % (label, len(hits)))
    for l in hits[:6]:
        print("   %s" % l.strip()[:170])
    if hits and label != "отказ/не состоялось":
        found_any = True

verdict = 0 if found_any and run.get("conclusion") == "success" else 1
if run.get("conclusion") != "success":
    print("НАХОДКА: прогон завершён как %s - доказательство недействительно" % run.get("conclusion"))
if not found_any:
    print("НАХОДКА: в журнале нет ни одной строки мерк - доказательств по первичнику нет")
print("ИТОГ: находок=0" if verdict == 0 else "ИТОГ: доказательство не подтверждено")
raise SystemExit(verdict)
