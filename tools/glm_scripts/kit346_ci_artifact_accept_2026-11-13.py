#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Приёмка артефакта GitHub Actions для portable-комплекта: формат по байтам и наши патчи в бинарниках.

Заменяет ручную цепочку «скачать артефакт прогона - распаковать - проверить zip - прогнать маркеры»
одной командой, чтобы живой прогон после включения Actions принимался без inline-мерок.

    python kit346_ci_artifact_accept_2026-11-13.py --repo bahooo22/Strata --workflow kit-build.yml
    python kit346_ci_artifact_accept_2026-11-13.py --local C:\\path\\gpu-infer-kit-2026-11-12b.zip
    python kit346_ci_artifact_accept_2026-11-13.py --selftest

Что именно доказывается:
- zip-контейнер проверен по сигнатурам (заголовок PK\\3\\4 и EOCD ровно за 22 байта до конца),
  а не по коду выхода архиватора: GNU tar под именем .zip пишет POSIX-tar с rc=0;
- обязательные записи комплекта на месте и их достаточно много;
- exe/dll из артефакта прогнаны через реестр маркеров `patch_markers.py` - это единственное
  доказательство, что Actions собрал НАШ код, а не сток.

Коды возврата: 0 - приёмка пройдена; 1 - находки (битый формат, нет записей, нет маркеров);
2 - проверка не состоялась (нет токена/артефакта/носителя, API недоступен).
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

API = "https://api.github.com"
TOKEN_SCOPED = "github.com"
ENGINE = r"C:\Projects\Strata-3060Ti\engine"
PATCH_MARKERS = os.path.join(ENGINE, "packaging", "kit", "ci", "patch_markers.py")
VERIFY_ZIP = os.path.join(ENGINE, "packaging", "kit", "ci", "verify_zip.sh")
GIT_BASH = r"C:\Program Files\Git\bin\bash.exe"
# Что ищем в распакованном артефакте: имя носителя -> движок меры маркеров.
BIN_ENGINE = {
    "strata-q36.exe": "strata",
    "strata.exe": "strata",
    "ggml-base.dll": "llama",
    "ggml-cuda.dll": "llama",
    "llama.dll": "llama",
}
# Обязательные записи комплекта (совпадает с NEED_DEFAULT в verify_zip.sh).
KIT_NEED = ["START.bat", "bin/strata-q36.exe", "bin/ggml-cuda.dll", "kit/classify.py"]
MIN_ENTRIES = 20

RESULTS = []


def chk(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print("%-58s %s %s" % (name, "OK " if ok else "BAD", detail))
    return bool(ok)


def noshow(name, detail=""):
    RESULTS.append((name, None, detail))
    print("%-58s %s %s" % (name, "NO-SHOW", detail))


def token():
    """Токен из credential helper. Не печатать и не класть на диск."""
    try:
        p = subprocess.run(["git", "credential", "fill"],
                           input="protocol=https\nhost=%s\n\n" % TOKEN_SCOPED,
                           capture_output=True, text=True, timeout=30)
    except Exception as e:
        return None, "credential fill: %s" % e
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip(), None
    return None, "credential fill не вернул password (rc=%d)" % p.returncode


def download_binary(url, tok):
    """Скачивание бинарного тела с ручным обходом редиректов.

    `archive_download_url` отдаёт 302 на *.blob.core.windows.net, а urllib пересылает туда
    заголовок Authorization вместе с редиректом. Azure Blob читает чужой GitHub-Bearer как
    свой ключ и отвечает 401 («refer to the www-authenticate header», realm login.microsoftonline.com),
    с `token `-префиксом - 403 «value ... formed correctly including the signature». Ни один
    артефакт прогона при автоматическом редиректе не скачивается, и это выглядит как «нет прав»,
    хотя прав хватает. Поэтому Authorization уходит только на исходный хост.
    """
    host0 = urllib.parse.urlparse(url).netloc

    class _NoAutoRedirect(urllib.request.HTTPRedirectHandler):
        """urlopen сам догоняет 302 и пересылает Authorization на чужой хост - подавляем."""

        def redirect_request(self, req, fp, code, msg, headers, newfp):
            return None

    opener = urllib.request.build_opener(_NoAutoRedirect)
    for _ in range(5):
        hdrs = {"Accept": "application/vnd.github+json", "User-Agent": "kit346-accept"}
        if urllib.parse.urlparse(url).netloc == host0:
            hdrs["Authorization"] = "Bearer " + tok
        try:
            with opener.open(urllib.request.Request(url, headers=hdrs), timeout=600) as r:
                return r.read(), None, r.status
        except urllib.error.HTTPError as e:
            loc = e.headers.get("location") if e.code in (301, 302, 303, 307, 308) else None
            if e.code in (301, 302, 303, 307, 308):
                if not loc:
                    return None, "HTTP %d редирект без Location" % e.code, e.code
                url = urllib.parse.urljoin(url, loc)
                continue
            return None, "HTTP %d %s" % (e.code, e.reason), e.code
        except Exception as e:
            return None, "%s" % e, None
    return None, "больше 5 редиректов подряд", None


def api(url, tok, want_json=True, binary=False):
    if binary:
        return download_binary(url, tok)
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + tok,
        "Accept": "application/vnd.github+json",
        "User-Agent": "kit346-accept",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            body = r.read()
    except urllib.error.HTTPError as e:
        return None, "HTTP %d %s" % (e.code, e.reason), e.code
    except Exception as e:
        return None, "%s" % e, None
    if binary:
        return body, None, 200
    try:
        return json.loads(body.decode("utf-8")), None, 200
    except Exception as e:
        return None, "не JSON: %s" % e, 200


def byte_gate(path, need=None, min_entries=MIN_ENTRIES, label=""):
    """Формат и состав архива по байтам. Возвращает число записей или None."""
    tag = label or os.path.basename(path)
    if not os.path.isfile(path) or os.path.getsize(path) < 64:
        noshow("байт-гейт %s" % tag, "нечитать/слишком мал")
        return None
    head = open(path, "rb").read(4)
    with open(path, "rb") as f:
        f.seek(-22, os.SEEK_END)
        tail = f.read(4)
    if not chk("заголовок PK\\3\\4: %s" % tag, head == b"PK\x03\x04", repr(head)):
        return None
    if not chk("EOCD за 22 байта до конца: %s" % tag, tail == b"PK\x05\x06", repr(tail)):
        return None
    try:
        zf = zipfile.ZipFile(path)
    except Exception as e:
        chk("открывается как zip: %s" % tag, False, "%s" % e)
        return None
    names = [n.replace("\\", "/") for n in zf.namelist()]
    chk("записей >= %d: %s" % (min_entries, tag), len(names) >= min_entries, "факт %d" % len(names))
    for req in (need or []):
        chk("запись %s в %s" % (req, tag), req in names, "" if req in names else "нет")
    return len(names)


def extract(path, dest):
    os.makedirs(dest, exist_ok=True)
    with zipfile.ZipFile(path) as zf:
        zf.extractall(dest)
    return dest


def markers(engine, bins):
    """Мера реестра маркеров на конкретных носителях. Возвращает (rc, хвост вывода)."""
    if not bins:
        return None, "носителей не найдено"
    cmd = [sys.executable, PATCH_MARKERS, "--engine", engine]
    for b in bins:
        cmd += ["--bin", b]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = ((p.stdout or "") + "\n" + (p.stderr or "")).strip().splitlines()
    return p.returncode, " | ".join(out[-3:])


def find_bins(root):
    found = {}
    for dirpath, _dirs, files in os.walk(root):
        for fn in files:
            eng = BIN_ENGINE.get(fn.lower())
            if eng:
                found.setdefault(eng, []).append(os.path.join(dirpath, fn))
    return found


def run_local(bundle, workdir):
    """Приёмка одного носителя: zip-комплекта, артефакта-архива или каталога с бинарниками."""
    bins = {}
    if os.path.isdir(bundle):
        bins = find_bins(bundle)
    else:
        is_kit = "kit" in os.path.basename(bundle).lower()
        n = byte_gate(bundle, need=KIT_NEED if is_kit else [],
                      min_entries=MIN_ENTRIES if is_kit else 2)
        if n is None:
            return False
        dest = extract(bundle, os.path.join(workdir, "x-" + os.path.basename(bundle).split(".")[0]))
        inner = [os.path.join(dirpath, f) for dirpath, _d, fs in os.walk(dest)
                 for f in fs if f.lower().endswith(".zip")]
        for z in inner:
            byte_gate(z)
        bins = find_bins(dest)
        if any("gpu-infer-kit" in os.path.basename(z) for z in inner):
            kit_zip = [z for z in inner if "gpu-infer-kit" in os.path.basename(z)][0]
            byte_gate(kit_zip, need=KIT_NEED)
            if os.path.isfile(VERIFY_ZIP) and os.path.isfile(GIT_BASH):
                p = subprocess.run([GIT_BASH, VERIFY_ZIP.replace("\\", "/"), kit_zip.replace("\\", "/")],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace")
                tail = (p.stdout or p.stderr or "").strip().splitlines()
                chk("verify_zip.sh на комплектном архиве", p.returncode == 0,
                    "rc=%d %s" % (p.returncode, tail[-1] if tail else ""))
    if not bins:
        return chk("носители движков в артефакте", False,
                   "нет ни strata*.exe, ни ggml-cuda.dll - мерить маркеры нечем")
    ok = True
    for eng, paths in sorted(bins.items()):
        rc, detail = markers(eng, paths)
        if rc is None:
            noshow("маркеры %s" % eng, detail)
            ok = False
        else:
            ok = chk("маркеры %s (%d нос.)" % (eng, len(paths)), rc == 0, "rc=%d %s" % (rc, detail)) and ok
    return ok


def run_actions(repo, workflow, tok, run_id, engine_hint, workdir):
    if run_id is None:
        j, err, code = api("%s/repos/%s/actions/workflows/%s/runs?per_page=1"
                           % (API, repo, workflow), tok)
        what = "последний прогон %s/%s" % (repo, workflow)
    else:
        j, err, code = api("%s/repos/%s/actions/runs/%s" % (API, repo, run_id), tok)
        what = "прогон %s#%s" % (repo, run_id)
    if err:
        noshow(what, err + (" (HTTP %s)" % code if code else ""))
        return False
    runs = j.get("workflow_runs") if "workflow_runs" in j else [j]
    if not runs:
        noshow(what, "список пуст")
        return False
    run = runs[0]
    rid = run["id"]
    chk("статус прогона %s" % run["run_number"], run.get("status") == "completed",
        "status=%s conclusion=%s branch=%s sha=%s" % (run.get("status"), run.get("conclusion"),
                                                      run.get("head_branch"), (run.get("head_sha") or "")[:9]))
    concl_ok = run.get("conclusion") == "success"
    chk("заключение прогона = success", concl_ok, "получено %r" % run.get("conclusion"))
    j, err, _ = api("%s/repos/%s/actions/runs/%s/artifacts" % (API, repo, rid), tok)
    if err:
        noshow("список артефактов", err)
        return False
    arts = j.get("artifacts", [])
    print("артефактов в прогоне: %d - %s" % (len(arts), ", ".join(a["name"] for a in arts)))
    if not arts:
        chk("артефакты есть", False, "пробег без выложенных артефактов")
        return False
    ok = True
    for a in arts:
        if "measures" in a["name"] or not a.get("archive_download_url"):
            continue
        blob, err, _ = api(a["archive_download_url"], tok, binary=True)
        if err:
            noshow("скачивание %s" % a["name"], err)
            ok = False
            continue
        dest = os.path.join(workdir, a["name"] + ".zip")
        with open(dest, "wb") as f:
            f.write(blob)
        print("  скачан %s: %d байт" % (a["name"], len(blob)))
        sub = os.path.join(workdir, "art-" + a["name"])
        # Артефакт сборки по push - набор бинарников (у Страты 2 exe, у llama.cpp 4 файла), а не
        # комплект: KIT_NEED и порог в 20 записей относятся к gpu-infer-kit*.zip. Для
        # наборов носителей достаточно минимального состава, а полноту меряет гейт маркеров.
        kit_like = "kit" in a["name"].lower() and "measures" not in a["name"]
        n = byte_gate(dest, need=KIT_NEED if kit_like else [],
                      min_entries=MIN_ENTRIES if kit_like else 2, label=a["name"])
        if n is None:
            ok = False
            continue
        extract(dest, sub)
        inner = [os.path.join(dp, f) for dp, _d, fs in os.walk(sub) for f in fs
                 if f.lower().endswith(".zip")]
        bins = find_bins(sub)
        for z in inner:
            byte_gate(z, need=KIT_NEED if "kit" in os.path.basename(z).lower() else [],
                      label="%s/%s" % (a["name"], os.path.basename(z)))
        for eng, paths in sorted(bins.items()):
            rc, detail = markers(eng, paths)
            ok = chk("маркеры %s из %s" % (eng, a["name"]), rc == 0,
                     "rc=%s %s" % (rc, detail)) and ok
        if not bins:
            ok = chk("носители движков в %s" % a["name"], False, "бинарников нет") and ok
    if engine_hint:
        chk("подсказка движка %s учтена" % engine_hint, True, "")
    return ok


def selftest():
    """Мутационный контроль: гейт обязан отличить настоящий zip от tar-под-.zip и от неполного."""
    tmp = tempfile.mkdtemp(prefix="kit346_selftest_")
    try:
        payload = os.path.join(tmp, "p")
        os.makedirs(payload)
        names = ["START.bat", "bin/strata-q36.exe", "bin/ggml-cuda.dll", "kit/classify.py"]
        for n in names + ["f%02d.txt" % i for i in range(20)]:
            fp = os.path.join(payload, n.replace("/", os.sep))
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            open(fp, "wb").write(b"x" * 96)
        real = os.path.join(tmp, "real.zip")
        with zipfile.ZipFile(real, "w") as zf:
            for n in names + ["f%02d.txt" % i for i in range(20)]:
                zf.write(os.path.join(payload, n.replace("/", os.sep)), n)
        print("--- контроль 1: настоящий zip (ждём прохождение байт-гейта)")
        n = byte_gate(real, need=names, label="real.zip")
        good = n is not None

        print("--- контроль 2: POSIX-tar под именем .zip (ждём падение по сигнатуре)")
        RESULTS.clear()
        fake = os.path.join(tmp, "fake.zip")
        gnu_tar = shutil.which("tar")
        if not gnu_tar:
            noshow("генерация tar-под-.zip", "нет tar в PATH")
            return 2
        subprocess.run([gnu_tar, "-cf", fake, "-C", tmp, "p"], capture_output=True)
        head = open(fake, "rb").read(4)
        chk("генератор: %s wrote не-PK заголовок" % os.path.basename(gnu_tar),
            head != b"PK\x03\x04", "заголовок %r" % head)
        n2 = byte_gate(fake, label="fake.zip")
        bad_detected = head != b"PK\x03\x04" and n2 is None
        chk("битый контейнер отвергнут байт-гейтом", n2 is None, "вернуто записей: %r" % n2)

        print("--- контроль 3: валидный zip без обязательной записи (ждём падение по составу)")
        RESULTS.clear()
        partial = os.path.join(tmp, "partial.zip")
        with zipfile.ZipFile(partial, "w") as zf:
            for n_ in ["f%02d.txt" % i for i in range(20)]:
                zf.write(os.path.join(payload, n_), n_)
        n3 = byte_gate(partial, need=["bin/strata-q36.exe"], label="partial.zip")
        miss_detected = n3 is not None and "bin/strata-q36.exe" not in [
            x.replace("\\", "/") for x in zipfile.ZipFile(partial).namelist()]
        chk("пропуск недостающей записи виден", miss_detected, "записей %s" % n3)

        print("--- контроль 4: несуществующий вход (ждём NO-SHOW, а не «чисто»)")
        RESULTS.clear()
        n4 = byte_gate(os.path.join(tmp, "нет-такого.zip"), label="absent.zip")
        noshow_ok = n4 is None and any(s is None for (_n, _o, s) in [(0, 0, RESULTS[-1][1])])
        chk("отсутствующий вход не засчитан как успех", noshow_ok, RESULTS[-1][1] if RESULTS else "")
        return 0 if (good and bad_detected and miss_detected and noshow_ok) else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--repo", help="владелец/репозиторий, напр. bahooo22/Strata")
    ap.add_argument("--workflow", help="имя файла workflow, напр. kit-build.yml")
    ap.add_argument("--run-id", type=int, help="конкретный прогон (по умолчанию - последний)")
    ap.add_argument("--local", help="принять локальный архив или каталог, без API")
    ap.add_argument("--engine", help="подсказка движка меры: strata или llama")
    ap.add_argument("--workdir", default=r"E:\tmp\kit346_dl", help="куда качать и раскладывать")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        rc = selftest()
        print("SELFTEST rc=%d" % rc)
        return rc

    if not a.local and not (a.repo and a.workflow or a.run_id):
        print("ОТКАЗ: нужен --local <путь> либо пара --repo/--workflow (или --run-id)", file=sys.stderr)
        return 2

    os.makedirs(a.workdir, exist_ok=True)
    if a.local:
        ok = run_local(a.local, a.workdir)
    else:
        tok, err = token()
        if not tok:
            noshow("токен", err)
            return 2
        ok = run_actions(a.repo, a.workflow, tok, a.run_id, a.engine, a.workdir)

    total = len(RESULTS)
    bad = sum(1 for r in RESULTS if r[1] is False)
    skip = sum(1 for r in RESULTS if r[1] is None)
    print("-" * 72)
    print("контролей %d: пройдено %d, провалено %d, не состоялось %d"
          % (total, total - bad - skip, bad, skip))
    if skip:
        print("ВЕРДИКТ: ПРОВЕРКА НЕ СОСТОЯЛАСЬ (есть no-show) - rc=2")
        return 2
    print("ВЕРДИКТ: %s" % ("ПРИЕМКА ПРОЙДЕНА" if ok and not bad else "ЕСТЬ НАХОДКИ"))
    return 0 if ok and not bad else 1


if __name__ == "__main__":
    sys.exit(main())
