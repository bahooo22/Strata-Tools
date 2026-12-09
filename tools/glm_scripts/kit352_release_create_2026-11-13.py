#!/usr/bin/env python3
"""Создать релиз-носитель под ассет комплекта и доказать, что публикация идёт по событию release.

Использование:
    python -X utf8 kit352_release_create_2026-11-13.py <тег> [--dry]

Что происходит:
  1) GET /repos/bahooo22/Strata/releases/tags/<тег> - если релиз уже есть, ничего не создаём;
  2) POST /repos/.../releases с published (draft=false) на target_commitish=main.
     Именно published важен: он порождает событие release, на которое подписан kit-release.yml,
     то есть ассет загружается без моего ручного dispatch - ровно так, как это сделает любой
     пользователь релиза.
  3) Проверка, что прогон события release появился (List workflow runs по kit-release.yml).

Тело релиза - короткий двуязычный текст без абсолютных путей. Перед POST скрипт читает
опубликованный `main` и требует в нём гейта полноты мер упаковки (`меры упаковки на месте`):
релиз берёт `target_commitish=main` в момент создания, и без этой проверки тег мог бы
взвести дерево, которое молча теряет `kit-weight.json` из артефакта прогона.

Коды: 0 создано и прогон виден, 1 прогон события release не появился, 2 проверка не
состоялась (нет токена, API-ошибка, в опубликованном main нет нужного гейта).
"""
import base64
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

REPO = "bahooo22/Strata"
WF_FILE = "kit-release.yml"
# Подстрока, по которой узнаётся гейт полноты мер в опубликованном workflow.
GATE_MARK = "меры упаковки на месте"

BODY = (
    "Портативный комплект gpu-infer-kit: два движка с нашими патчами (Strata q36 и llama.cpp "
    "ggml-cuda), детектор железа, подбор профиля и START.bat. Архив собирается в GitHub Actions "
    "и проходит формат-гейт по байтам до загрузки сюда.\r\n\r\n"
    "Portable gpu-infer-kit bundle: two patched engines (Strata q36 and llama.cpp ggml-cuda), "
    "hardware detect, profile recommendation and START.bat. The archive is built in GitHub Actions "
    "and passes a byte-level ZIP format gate before it is uploaded here.\r\n"
)


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    print("нет токена в git credential - проверка не состоялась")
    raise SystemExit(2)


TOK = token()


def call(path, body=None, method=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request("https://api.github.com" + path, data=data,
                                 method=method or ("POST" if body is not None else "GET"),
                                 headers={"Authorization": "token " + TOK,
                                          "Accept": "application/vnd.github+json",
                                          "User-Agent": "kit-release-create"})
    try:
        with urllib.request.urlopen(req) as r:
            raw = r.read().decode("utf-8", "replace")
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:300]


def published_main_state():
    """sha опубликованного main и есть ли в его workflow гейт полноты мер."""
    st, c = call("/repos/%s/commits/main" % REPO)
    if st != 200:
        print("GET /commits/main -> %s %s - проверка не состоялась" % (st, c))
        raise SystemExit(2)
    sha = c["sha"]
    st, wf = call("/repos/%s/contents/.github/workflows/%s?ref=%s" % (REPO, WF_FILE, sha))
    if st != 200 or not wf.get("content"):
        print("GET %s на %s -> %s - проверка не состоялась" % (WF_FILE, sha[:9], st))
        raise SystemExit(2)
    text = base64.b64decode(wf["content"]).decode("utf-8", "replace")
    return sha, GATE_MARK in text, len(text.splitlines())


def main():
    if len(sys.argv) < 2:
        print("нужен тег, например kit-2026-11-13")
        raise SystemExit(2)
    tag = sys.argv[1]
    dry = "--dry" in sys.argv[1:]
    global GATE_MARK
    for i, a in enumerate(sys.argv[1:], start=1):
        if a == "--mark":
            GATE_MARK = sys.argv[i + 1]   # только для контроля ветки «гейт есть»

    st, cur = call("/repos/%s/releases/tags/%s" % (REPO, tag))
    if st == 200:
        print("релиз %s уже существует: id=%s draft=%s ассетов=%d - ничего не создаём" %
              (tag, cur["id"], cur["draft"], len(cur["assets"])))
        return 0
    if st != 404:
        print("GET релиза по тегу -> %s %s - проверка не состоялась" % (st, cur))
        raise SystemExit(2)
    print("релиза %s нет (404) - можно создавать" % tag)

    sha, has_gate, wf_lines = published_main_state()
    print("опубликованный main: %s, %s строк в %s, гейт полноты мер: %s"
          % (sha[:9], wf_lines, WF_FILE, "есть" if has_gate else "НЕТ"))
    if not has_gate:
        print("ОТКАЗ: в main нет гейта полноты мер - релиз взял бы дерево, которое молча "
              "теряет kit-weight.json из артефакта. Нужен пуш: git push origin main")
        raise SystemExit(2)

    if dry:
        print("--dry: POST не отправлен")
        return 0

    before = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    st, res = call("/repos/%s/releases" % REPO,
                   {"tag_name": tag, "target_commitish": "main",
                    "name": "gpu-infer-kit %s" % tag, "body": BODY,
                    "draft": False, "prerelease": False,
                    "generate_release_notes": False})
    if st not in (200, 201):
        print("POST /releases -> %s %s - релиз не создан" % (st, res))
        raise SystemExit(2)
    print("релиз создан: id=%s tag=%s published=%s url=%s" %
          (res["id"], res["tag_name"], res["published_at"], res["html_url"]))

    wid = None
    for w in call("/repos/%s/actions/workflows?per_page=100" % REPO)[1]["workflows"]:
        if w["path"].endswith("/" + WF_FILE):
            wid = w["id"]
    if wid is None:
        print("workflow %s не найден - нельзя проверить событие release" % WF_FILE)
        raise SystemExit(2)

    time.sleep(15)
    st, runs = call("/repos/%s/actions/workflows/%d/runs?per_page=5" % (REPO, wid))
    seen = [r for r in runs["workflow_runs"] if r["event"] == "release" and r["created_at"] >= before]
    for r in runs["workflow_runs"][:5]:
        print("   run=%-12s event=%-10s status=%-11s conclusion=%-9s sha=%s created=%s" %
              (r["id"], r["event"], r["status"], str(r.get("conclusion")),
               r["head_sha"][:9], r["created_at"]))
    if not seen:
        print("прогона с событием release за этим созданием нет - ветка не доказана")
        return 1
    print("ИТОГ прогон события release: run=%s head_sha=%s status=%s" %
          (seen[0]["id"], seen[0]["head_sha"][:9], seen[0]["status"]))
    return 0


sys.exit(main())
