"""Публикует скрипты измерений текстом (markdown) в комментарии к PR.

    python post_pr_script_comments.py [--dry-run]

Прикладывает исходники harness/scripts/*.py в fenced-блоках к #5467 и #5468:
API GitHub не умеет загружать файлы, но текст комментария принимает.
Токен — из git credential helper, не печатается.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
SCRIPTS = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti\harness\scripts")

INTRO = (
    "## Measurement scripts (as text)\n\n"
    "GitHub's API cannot upload files to a PR, so the two scripts that produced these numbers are\n"
    "inlined here. They ran on the reference machine: RTX 3060 Ti 8 GiB, Windows 11, CUDA 13.3,\n"
    "qwen35moe KAT IQ4_XS, KV q4_0. Paths are Windows-specific; the logic is not.\n\n"
)


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в credential helper")


def block(path: pathlib.Path, lang: str = "python") -> str:
    text = path.read_text(encoding="utf-8", errors="replace").rstrip()
    return "### %s\n\n```%s\n%s\n```\n\n" % (path.name, lang, text)


def main() -> int:
    dry = "--dry-run" in sys.argv
    tok = token()

    bodies = {
        5467: INTRO
        + block(SCRIPTS / "live_strata.py")
        + "### Reproduce the FA gate\n\n"
        "```bash\n"
        "STRATA_Q36_FA_LAYER=all python live_strata.py strata-kat-iq4xs-96k-super-main-fa 2048 260000 8086\n"
        "STRATA_Q36_FA_LAYER=3 STRATA_Q36_FA_CHECK=1 python live_strata.py strata-kat-iq4xs-4k 2048 12000 8087\n"
        "```\n",
        5468: INTRO
        + block(SCRIPTS / "grid_sweep.py")
        + block(SCRIPTS / "live_strata.py")
        + "### Reproduce the super-chunk points\n\n"
        "```bash\n"
        "STRATA_Q36_SUPER_CHUNK=1 python grid_sweep.py strata-kat-iq4xs-96k-super 260000 8086\n"
        "STRATA_Q36_SUPER_CHUNK=4 python grid_sweep.py strata-kat-iq4xs-96k-super 260000 8086\n"
        "```\n",
    }

    for num, body in bodies.items():
        if dry:
            print("[dry] #%d: %d символов, %d строк" % (num, len(body), body.count("\n") + 1))
            continue
        req = urllib.request.Request(
            "%s/repos/Niko1221/Strata/issues/%d/comments" % (API, num),
            data=json.dumps({"body": body}).encode(), method="POST",
            headers={"Authorization": "token " + tok, "Accept": "application/vnd.github+json",
                     "User-Agent": "strata-kit/1.0", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                res = json.load(r)
            print("комментарий #%d: %s (%d символов)" % (num, res["html_url"], len(body)))
        except urllib.error.HTTPError as e:
            print("ошибка #%d: HTTP %s %s" % (num, e.code, e.read().decode("utf-8", "replace")[:300]))
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
