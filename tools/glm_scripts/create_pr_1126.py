import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

REPO_DIR = r"E:/eXample/Documents/Source/Github/Fork/github_desktop_bahooo"
BODY_PATH = (
    "E:/eXample/Documents/Source/Github/_work_with_llm/glm/"
    "2026-11-26_session/pr-body-upstream-sync-1126.md"
)
TITLE = "RU: Мерж апстрима 3.7.0 и 3.7.1-beta2: локализация и документы форка"
HEAD = "upstream-sync-1126"
BASE = "development"
API = "https://api.github.com/repos/bahooo22/github_desktop/pulls"


def read_token():
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    proc = subprocess.run(
        ["git", "credential", "fill"],
        cwd=REPO_DIR,
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True,
        text=True,
        timeout=30,
        env=env,
    )
    if proc.returncode != 0:
        raise SystemExit("git credential fill вернул rc=%d" % proc.returncode)
    for line in proc.stdout.splitlines():
        name, sep, value = line.partition("=")
        if sep and name.strip() == "password":
            return value.strip()
    raise SystemExit("git credential fill не выдал поле password")


def main():
    send = "--send" in sys.argv
    with open(BODY_PATH, encoding="utf-8") as handle:
        body = handle.read()

    payload = {"title": TITLE, "head": HEAD, "base": BASE, "body": body, "draft": False}
    print("title_chars=%d body_bytes=%d lines=%d mode=%s" % (len(TITLE), len(body.encode()), len(body.splitlines()), "send" if send else "dry"))
    print("head=%s base=%s draft=%s" % (HEAD, BASE, payload["draft"]))
    if not send:
        return 0

    token = read_token()
    if not token:
        raise SystemExit("пустой токен")
    request = urllib.request.Request(
        API,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "User-Agent": "BaHooo-fork-pr",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            created = json.load(response)
    except urllib.error.HTTPError as error:
        print("HTTP %d" % error.code)
        print(error.read().decode("utf-8", "replace")[:2000])
        return 1
    print("PR #%s %s" % (created["number"], created["html_url"]))
    print("state=%s merged=%s commits=%s changed_files=%s" % (created["state"], created["merged"], created.get("commits"), created.get("changed_files")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
