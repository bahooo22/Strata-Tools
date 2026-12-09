import json
import os
import subprocess
import urllib.request

REPO_DIR = r"E:/eXample/Documents/Source/Github/Fork/github_desktop_bahooo"
OWNER = "bahooo22"
REPO = "github_desktop"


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
    for line in proc.stdout.splitlines():
        name, sep, value = line.partition("=")
        if sep and name.strip() == "password":
            return value.strip()
    return ""


def get(url):
    token = read_token()
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "BaHooo-fork-pr"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.load(response)


def main():
    import sys

    ref = sys.argv[1] if len(sys.argv) > 1 else "d9083973471b71f75aa08aad69830b7d3b2e63ec"
    data = get("https://api.github.com/repos/%s/%s/commits/%s/check-runs?per_page=100" % (OWNER, REPO, ref))
    print("total=%d" % data["total_count"])
    for run in data["check_runs"]:
        print("%-12s %-9s %s" % (run["status"], run.get("conclusion") or "-", run["name"]))


if __name__ == "__main__":
    main()
