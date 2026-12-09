#!/usr/bin/env python3
"""Возвращает сборку llama.cpp в форке к требованию «только по требованию».

Дефект: в bahooo22/llama.cpp workflow kit-build-cuda.yml триггерится и на push в
kit-all-sync (по списку paths), и на workflow_dispatch. Пользователь 13.11 потребовал
обратно: «не при каждом пуше запускались компиляции, а только по требованию». В Strata
это уже сделано (kit-build.yml живёт на одном workflow_dispatch), в форке llama - нет.

Ветка master форка лежит в рабочем дереве C:/Projects/Strata-3060Ti/llama-kit, которое
занято параллельным диалогом и переключать его нельзя, поэтому правка идёт GitHub
Contents API: GET даёт base64 и sha, PUT обязан принести тот же sha (иначе параллельная
правка чужого диалога породила бы 409 вместо затирания).

Режимы:
  без флага / --dry-run  прочитать, напечатать ВСЕ строки про push/пуш и число замен;
  --apply                PUT с тем же sha и двуязычным сообщением.

Коды: 0 - замены единичны (dry-run) или коммит создан; 1 - количество замен не совпало;
2 - проверка/правка не состоялись (нет токена, сети, файл не читается).
"""
import base64
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/llama.cpp"
PATH = ".github/workflows/kit-build-cuda.yml"
BRANCH = "master"
HDRS = {"User-Agent": "kit-llama-trigger-fix", "Accept": "application/vnd.github+json"}

# (что ищем, на что меняем, сколько раз обязано встретиться)
REPS = [
    ("""on:
  push:
    branches: [kit-all-sync]
    paths:
      - 'ggml/**'
      - 'src/**'
      - 'include/**'
      - 'common/**'
      - 'tools/server/**'
      - 'CMakeLists.txt'
      - '.github/workflows/kit-build-cuda.yml'
  workflow_dispatch:""",
     """on:
  # Компиляция только по требованию: пуш в kit-all-sync бывает чаще, чем нужен контроль,
  # а каждый такой прогон тянет тулчейн CUDA и полную сборку ggml-cuda.
  workflow_dispatch:""", 1),
    ("""#     на пуше собирается одна архитектура 86 - быстрый контроль; полный набор 86;89;120""",
     """#     по требованию собирается одна архитектура 86 - быстрый контроль; полный набор 86;89;120""", 1),
    ("""# Portable-комплект, автоматика: сборка ggml-cuda/llama-server при пушах.""",
     """# Portable-комплект, автоматика: сборка ggml-cuda/llama-server по требованию.""", 1),
]

MSG = """RU: Комплект: сборка llama.cpp в Actions только по требованию

Убран триггер push на kit-all-sync: прогон тянет тулчейн CUDA и полную компиляцию
ggml-cuda, а пуши в рабочую ветку бывают чаще, чем нужен контроль. Остался
workflow_dispatch с тем же входом arch. Вместе с триггером исправлены две строки
шапки-комментария, которые обещали «сборку при пушах».

---

EN: Kit: build llama.cpp in Actions only on demand

Removed the push trigger on kit-all-sync: each such run pulls the CUDA toolchain and a
full ggml-cuda compile, while pushes to the working branch are more frequent than the
control needs. workflow_dispatch with the same arch input stays. The two header comment
lines that promised "build on push" were corrected with it.
"""


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % msg)
    raise SystemExit(2)


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=30)
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    die("токен не получен")


def req(method, url, tok, payload=None):
    h = dict(HDRS)
    h["Authorization"] = "Bearer " + tok
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        h["Content-Type"] = "application/json"
    r = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=180) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw or b"null")
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:400].decode("utf-8", "replace")
    except Exception as e:
        die("%s %s: %r" % (method, url[:90], e))


tok = token()
st, body = req("GET", "%s/repos/%s/contents/%s?ref=%s" % (API, REPO, PATH, BRANCH), tok)
if st != 200:
    die("GET contents HTTP %s: %s" % (st, str(body)[:200]))
if not isinstance(body, dict) or not body.get("content"):
    die("GET contents вернул не файл (похоже на список каталога)")
text = base64.b64decode(body["content"]).decode("utf-8")
sha = body["sha"]
print("GET ok: байт=%s строк=%d sha=%s ветка=%s" % (body.get("size"), text.count("\n") + 1, sha, BRANCH))

print("--- все строки про push/пуш ---")
for n, line in enumerate(text.splitlines(), 1):
    if re.search(r"push|пуш", line, re.I):
        print("  :%d %s" % (n, line.strip()[:150]))

new = text
bad = 0
for old, repl, want in REPS:
    n = new.count(old)
    print("замена %r -> %r: найдено %d (ждём %d)" % (old.splitlines()[0][:44], repl.splitlines()[0][:44], n, want))
    if n != want:
        bad += 1
        continue
    new = new.replace(old, repl)
if bad:
    print("ИТОГ: правку НЕ БЫЛО - количество замен не совпало (%d)" % bad)
    raise SystemExit(2 if "--apply" in sys.argv else 1)

if "--apply" not in sys.argv:
    print("ИТОГ: dry-run, замены единичны, PUT не отправлялся")
    raise SystemExit(0)

st, res = req("PUT", "%s/repos/%s/contents/%s" % (API, REPO, PATH), tok,
              {"message": MSG, "content": base64.b64encode(new.encode()).decode(),
               "sha": sha, "branch": BRANCH})
if st not in (200, 201):
    die("PUT HTTP %s: %s" % (st, str(res)[:300]))
c = res.get("commit") or {}
print("PUT ok: коммит=%s ветка=%s файл=%s" % (str(c.get("sha"))[:10], (res.get("content") or {}).get("branch"), PATH))
print("ИТОГ: push-триггер снят, остался workflow_dispatch")
raise SystemExit(0)
