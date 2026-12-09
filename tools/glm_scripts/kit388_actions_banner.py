#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Первичник баннера на публичной странице Actions форка: там GitHub пишет ПРИЧУНЫ
# точечного отключения (в API их нет) и ссылку на форму восстановления.
# Берём HTML без модели-пересказчика: grep по сырому телу, печать только найденных строк.
import re
import urllib.request

PAGES = {
    "Strata": "https://github.com/bahooo22/Strata/actions",
    "llama.cpp": "https://github.com/bahooo22/llama.cpp/actions",
    "github_desktop (контроль)": "https://github.com/bahooo22/github_desktop/actions",
    "Strata runs": "https://github.com/bahooo22/Strata/actions/workflows/kit-build.yml",
}
KEYS = ["has been disabled", "disabled for", "not allowed to use", "restore", "contact support",
        "re-enable", "spending", "minutes", "unusual", "abuse", "paused"]


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (kit-ci-diagnosis)",
                                               "Accept": "text/html"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"


def main():
    for name, url in PAGES.items():
        st, html = fetch(url)
        if not isinstance(html, str) or len(html) < 200:
            print(f"=== {name} rc={st}: страница не получена ({str(html)[:120]})")
            continue
        print(f"=== {name} rc={st} длина={len(html)} ===")
        text = re.sub(r"<[^>]+>", " ", html)
        text = re.sub(r"\s+", " ", text)
        hits = 0
        for k in KEYS:
            for m in re.finditer(re.escape(k), text, re.I):
                s = max(0, m.start() - 110)
                frag = text[s:m.end() + 160]
                frag = re.sub(r"[^\x20-\x7E\u0400-\u04FF]", " ", frag)
                print(f"  [{k}] …{frag}…")
                hits += 1
                if hits > 14:
                    break
            if hits > 14:
                break
        if not hits:
            print("  ни одного ключевого слова: страница без баннера отключения")
        for m in re.finditer(r"Kit (build|release)[^<]{0,40}", text):
            print(f"  упоминание: {m.group(0)[:80]}")
            break


main()
