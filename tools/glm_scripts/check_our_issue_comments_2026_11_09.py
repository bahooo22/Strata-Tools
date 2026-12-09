"""Проверка: какие наши комментарии реально лежат в целевых issue/PR.

Токен — из `git credential fill`, не печатается. Печатает по каждому номеру:
id, created_at, login, первую строку тела (120 симв.).
"""
import json
import subprocess
import sys
import urllib.request

TARGETS = [
    ("ggml-org/llama.cpp", 30250),
    ("ggml-org/llama.cpp", 31472),
    ("ggml-org/llama.cpp", 31911),
    ("ggml-org/llama.cpp", 29949),
    ("ggml-org/llama.cpp", 31850),
    ("Niko1221/Strata", 5609),
    ("Niko1221/Strata", 5595),
    ("Niko1221/Strata", 5467),
]


def token() -> str:
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):]
    raise SystemExit("токен не найден")


def get(path: str, tok: str):
    req = urllib.request.Request("https://api.github.com" + path,
                                 headers={"User-Agent": "bahooo22", "Accept": "application/vnd.github+json",
                                          "Authorization": "token " + tok})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main() -> int:
    tok = token()
    for repo, num in TARGETS:
        try:
            items = get(f"/repos/{repo}/issues/{num}/comments?per_page=100", tok)
        except Exception as e:
            print(f"{repo}#{num}: ERROR {e}")
            continue
        ours = [c for c in items if c.get("user", {}).get("login") == "bahooo22"]
        print(f"{repo}#{num}: total={len(items)} ours={len(ours)}")
        for c in ours:
            first = c["body"].strip().splitlines()[0][:120]
            print(f"  {c['id']} {c['created_at']} len={len(c['body'])} :: {first}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
