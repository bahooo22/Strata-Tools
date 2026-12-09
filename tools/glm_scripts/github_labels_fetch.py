#!/usr/bin/env python3
"""Раунд 6: labels Niko1221/Strata и ggml-org/llama.cpp + карточка b3c63386 (что вошло в upstream)."""
import json
import urllib.request

UA = {"User-Agent": "strata-pr-audit", "Accept": "application/vnd.github+json"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    out = {}
    for repo in ("Niko1221/Strata", "ggml-org/llama.cpp"):
        try:
            labs = get("https://api.github.com/repos/" + repo + "/labels?per_page=100")
            out["labels_" + repo.split("/")[1]] = [l.get("name") for l in labs]
        except Exception as e:
            out["labels_" + repo.split("/")[1] + "_error"] = str(e)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()