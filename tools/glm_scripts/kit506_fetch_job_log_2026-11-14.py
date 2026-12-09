"""Скачать полный лог job прогона Actions и вывести строки шага по имени.

    python -X utf8 kit506_fetch_job_log.py <owner/repo> <run-id> <шаблон-имени-шага> [хвост]

Логи отдаются 302 на Azure; Authorization на редиректе даёт 401, поэтому редирект
обрабатывается вручную - заголовок снимается при переходе на другой хост.
Архив лога - zip с файлом на каждый шаг; нужный шаг выбирается по имени, а не по номеру,
потому что номера в архиве не совпадают с номерами в API.
"""
from __future__ import annotations

import io
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в credential helper")


class NoAuthRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            new.remove_header("Authorization")
        return new


def main() -> int:
    repo, run_id, pat = sys.argv[1], sys.argv[2], sys.argv[3]
    tail = int(sys.argv[4]) if len(sys.argv) > 4 else 80
    tok = token()
    h = {"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json",
         "User-Agent": "strata-harness/1.0"}
    r = urllib.request.Request(f"https://api.github.com/repos/{repo}/actions/runs/{run_id}/jobs", headers=h)
    jobs = json.load(urllib.request.urlopen(r))["jobs"]
    job_id = None
    for job in jobs:
        if any(pat.lower() in (s.get("name") or "").lower() and s.get("conclusion") == "failure"
               for s in job["steps"]):
            job_id = job["id"]
            break
    if not job_id:
        # Зелёный прогон: упавших шагов нет, но лог нужен для чисел - берём единственный job.
        if len(jobs) == 1:
            job_id = jobs[0]["id"]
        else:
            print("нет упавшего шага с именем, содержащим", pat, "| jobs:", len(jobs))
            return 2
    opener = urllib.request.build_opener(NoAuthRedirect())
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/actions/jobs/{job_id}/logs", headers=h)
    resp = opener.open(req, timeout=180)
    body = resp.read()
    print(f"http={resp.status} url={resp.geturl()[:90]} байт={len(body)}")
    if not body.startswith(b"PK"):
        # GitHub отдаёт лог плоским текстом (не zip): заголовки шагов помечены ##[group].
        text = body.decode("utf-8", "replace").lstrip("\ufeff").splitlines()
        start = next((i for i, l in enumerate(text) if "##[group]" in l and pat in l), None)
        if start is None:
            print("в тексте нет блока шага", pat)
            groups = [l for l in text if "##[group]" in l]
            print("заголовки групп:", *groups[len(groups)//2:], sep="\n  ")
            hits = [l for l in text if "pack_kit" in l or "упаков" in l]
            print("строки с pack_kit/упаков:", len(hits))
            for l in hits[-30:]:
                print(" !", l)
            return 2
        block = []
        for l in text[start + 1:]:
            if l.endswith("##[endgroup]"):
                break
            block.append(l)
        print(f"строк шага {len(block)}")
        for l in block[-tail:]:
            print(" |", l)
        return 0
    zf = zipfile.ZipFile(io.BytesIO(body))
    name = next((n for n in zf.namelist() if re.sub(r"^\d+_", "", n).startswith(pat)), None)
    if not name:
        print("в архиве нет файла шага", pat, "| есть:", ", ".join(zf.namelist()[:8]))
        return 2
    lines = zf.read(name).decode("utf-8", "replace").splitlines()
    print(f"файл {name}: строк {len(lines)}")
    for l in lines[-tail:]:
        print(" |", l)
    return 0


if __name__ == "__main__":
    sys.exit(main())
