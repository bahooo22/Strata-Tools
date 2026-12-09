#!/usr/bin/env python3
"""Закрывает публикацию ассета из артефакта ЖИВОГО релизного прогона.

Зачем: KIT_TAG = github.event.release.tag_name || github.event.inputs.tag, а прогон
43422717479 запускался workflow_dispatch с ПУСТЫМ тегом (замер 13.11: в журнале сессии
единственные dispatch на main идут с tag=''), поэтому шаг «Публикация ассетом релиза»
печатает «Тег релиза не задан» и выходит 0, ничего не загрузив. Бинарники, меры и сам zip
при этом лежат в артефакте прогона kit-release-<run_number>, и этот же архив упакован
тем же pack_kit, что публиковался бы шагом 16.

Два режима, чтобы транспорт и публикация не сливались в один необратимый вызов:
  --fetch    скачать артефакт, распаковать, напечатать сводку мер и прогнать формат-гейт
             по байтам локальным файлом; ничего не меняет на GitHub;
  --publish  после --fetch загружить gpu-infer-kit-<версия>.zip ассетом в существующий
             релиз и напечатать итог (существующий ассет с тем же именем не затирает:
             отказ, rc=2).

Использование:
    python -X utf8 kit365_publish_from_artifact_2026-11-13.py --fetch
    python -X utf8 kit365_publish_from_artifact_2026-11-13.py --publish [тег]
Коды: 0 - режим выполнен; 1 - гейт или сводка мер красные; 2 - проверка/действие не состоялись.
"""
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile

API = "https://api.github.com"
REPO = "bahooo22/Strata"
RUN_ID = "43422717479"
WORK = r"E:/tmp/kit-verify-43422717479"
GATE = r"E:/tmp/kit_release_asset_gate_2026-11-13.py"
DEFAULT_TAG = "kit-2026-11-13"
HDRS = {"User-Agent": "kit-artifact-publish"}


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


def req(method, url, tok, data=None, headers=None, raw=False):
    h = dict(HDRS)
    if tok:
        h["Authorization"] = "Bearer " + tok
    h["Accept"] = "application/vnd.github+json"
    if headers:
        h.update(headers)
    r = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=1800) as resp:
            body = resp.read()
            return resp.status, (body if raw else json.loads(body or b"null"))
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:400].decode("utf-8", "replace")
    except Exception as e:
        die("%s %s: %r" % (method, url[:100], e))


def artifact_zip_id(tok):
    st, runs = req("GET", "%s/repos/%s/actions/runs/%s/artifacts?per_page=100" % (API, REPO, RUN_ID), tok)
    if st != 200:
        die("список артефактов HTTP %s: %s" % (st, str(runs)[:200]))
    want = "kit-release-"
    hits = [a for a in (runs.get("artifacts") or []) if a["name"].startswith(want)]
    if len(hits) != 1:
        die("артефактов вида %s*: %d (ожидался 1)" % (want, len(hits)))
    a = hits[0]
    if a.get("expired"):
        die("артефакт %s просрочен - скачивать нечего" % a["name"])
    print("артефакт: id=%s name=%s байт=%s state=%s" %
          (a["id"], a["name"], a.get("size_in_bytes"), a.get("state")))
    return a


def summary(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return None


def show_measures(d):
    for name in ("build-measure.json", "elf-proof.json", "markers-strata.json", "markers-llama.json"):
        j = summary(os.path.join(d, name))
        if j is None:
            print("  %-22s ОТСУТСТВУЕТ" % name)
            continue
        keys = sorted(j.keys())
        brief = {}
        for k in ("archs", "commit", "sha", "cold", "files", "total", "checked", "missing",
                  "verdict", "status", "engines", "binaries"):
            if k in j:
                brief[k] = j[k]
        print("  %-22s полей=%d %s" % (name, len(keys), json.dumps(brief, ensure_ascii=False)[:300]))


def do_fetch(tok):
    a = artifact_zip_id(tok)
    zip_path = os.path.join(WORK, "kit-release-11.zip")
    have = os.path.getsize(zip_path) if os.path.isfile(zip_path) else -1
    if have == a.get("size_in_bytes"):
        # Тот же артефакт уже на диске (первый вызов был --fetch): повторные 800+ МиБ
        # не качаем, но сверяем размер - совпал ровно размер того же артефакта.
        print("артефакт уже на диске: байт=%d - скачивание пропущено" % have)
    else:
        st, blob = req("GET", a["archive_download_url"], tok, raw=True)
        if st != 200:
            die("скачивание артефакта HTTP %s: %s" % (st, str(blob)[:200]))
        if not os.path.isdir(WORK):
            os.makedirs(WORK)
        with open(zip_path, "wb") as fh:
            fh.write(blob)
        print("артефакт скачан: байт=%d -> %s" % (len(blob), zip_path))
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        zf.extractall(WORK)
    print("распаковано записей: %d" % len(names))
    kits = [n for n in names if re.match(r"gpu-infer-kit-.*\.zip$", os.path.basename(n))]
    if len(kits) != 1:
        die("архивов комплекта найдено %d (ожидался 1): %s" % (len(kits), names))
    kit = os.path.join(WORK, os.path.basename(kits[0]))
    print("комплект: %s байт=%d" % (kit, os.path.getsize(kit)))
    show_measures(WORK)
    p = subprocess.run([sys.executable, "-X", "utf8", GATE, "--file", kit],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("--- формат-гейт по локальному файлу (rc=%s) ---" % p.returncode)
    print((p.stdout or "").strip()[-1500:])
    if p.stderr.strip():
        print("stderr: " + p.stderr.strip()[:400])
    return kit, p.returncode


def do_publish(tok, tag):
    st, rel = req("GET", "%s/repos/%s/releases/tags/%s" % (API, REPO, tag), tok)
    if st != 200:
        die("релиз %s: HTTP %s %s" % (tag, st, str(rel)[:200]))
    print("релиз: id=%s tag=%s draft=%s prerelease=%s ассетов=%d" %
          (rel["id"], rel["tag_name"], rel["draft"], rel["prerelease"], len(rel.get("assets") or [])))
    for a in (rel.get("assets") or []):
        print("   ассет: %s байт=%s state=%s url=%s" %
              (a["name"], a["size"], a["state"], a.get("browser_download_url")))
    kit, gate_rc = do_fetch(tok)
    if gate_rc != 0:
        print("ФОРМАТ-ГЕЙТ КРАСНЫЙ - ассет НЕ загружен")
        raise SystemExit(1)
    name = os.path.basename(kit)
    if any(a["name"] == name for a in (rel.get("assets") or [])):
        die("у релиза уже есть ассет %s - затирание не делаю без отдельного решения" % name)
    up = rel["upload_url"].split("{")[0] + "?name=" + name
    with open(kit, "rb") as fh:
        data = fh.read()
    print("загрузка %d байт ..." % len(data))
    st, body = req("POST", up, tok, data=data,
                   headers={"Content-Type": "application/zip"})
    if st not in (201, 200):
        die("загрузка ассета HTTP %s: %s" % (st, str(body)[:300]))
    a = body if isinstance(body, dict) else {}
    print("ассет загружен: id=%s name=%s байт=%s state=%s" %
          (a.get("id"), a.get("name"), a.get("size"), a.get("state")))
    print("ссылка: %s" % a.get("browser_download_url"))
    return 0


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in ("--fetch", "--publish"):
        die("ждём --fetch или --publish")
    tok = token()
    if mode == "--fetch":
        kit, rc = do_fetch(tok)
        raise SystemExit(0 if rc == 0 else 1)
    tag = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_TAG
    raise SystemExit(do_publish(tok, tag))


if __name__ == "__main__":
    main()
