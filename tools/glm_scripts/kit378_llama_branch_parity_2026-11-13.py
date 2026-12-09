#!/usr/bin/env python3
"""Две поверхности, которые мерка ещё не разделяла.

1) Какой ref форка llama.cpp подставляет релизный workflow Страты: комплект обязан
   собираться из ветки с нашими патчами, а не из master, синхронного с апстримом.
2) Чем отличается kit-build-cuda.yml в master и в kit-all-sync. Правку «только по
   требованию» я делала в master, а пуш-прогоны сборки шли из kit-all-sync; если файлы
   различаются ещё и по составу сборки, значит в двух ветках живут разные скрипты, и
   «компиляция по требованию» проверялась не на том коде, который собирается.

Коды: 0 - различение снято; 2 - проверка не состоялась (нет токена, HTTP != 200).
"""
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
LLAMA = "bahooo22/llama.cpp"
WF_PATH = ".github/workflows/kit-build-cuda.yml"


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=30)
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    return None


def raw(repo, ref, path):
    u = "https://raw.githubusercontent.com/%s/%s/%s" % (repo, ref, path)
    try:
        with urllib.request.urlopen(urllib.request.Request(
                u, headers={"User-Agent": "llama-branch-parity"}), timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    st, rel = raw("bahooo22/Strata", "main", ".github/workflows/kit-release.yml")
    if st != 200:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: kit-release.yml HTTP %s" % st)
        return 2
    print("== что релизный workflow говорит про форк llama.cpp ==")
    lines = rel.splitlines()
    hits = [i for i, l in enumerate(lines) if "llama" in l.lower()
            and re.search(r"ref|repository|uses: *actions/checkout", l)]
    for i in hits[:25]:
        print("  %4d %s" % (i + 1, lines[i].strip()[:110]))
    # Блок checkout форка llama: ищем - uses: actions/checkout с последующими repository/ref
    for i, l in enumerate(lines):
        if "actions/checkout" in l:
            blk = [x.strip() for x in lines[i:i + 7] if re.search(r"repository:|ref:|path:", x)]
            print("  checkout@строка %d: %s" % (i + 1, " | ".join(blk)))
    print()
    print("== kit-build-cuda.yml: master против kit-all-sync ==")
    a_st, a = raw(LLAMA, "master", WF_PATH)
    b_st, b = raw(LLAMA, "kit-all-sync", WF_PATH)
    if a_st != 200 or b_st != 200:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: HTTP %s / %s" % (a_st, b_st))
        return 2
    print("master:       байт=%d строк=%d" % (len(a.encode()), a.count("\n") + 1))
    print("kit-all-sync: байт=%d строк=%d" % (len(b.encode()), b.count("\n") + 1))
    la, lb = a.splitlines(), b.splitlines()
    import difflib
    d = list(difflib.unified_diff(la, lb, "master", "kit-all-sync", lineterm="", n=1))
    print("строк различий (unified diff): %d" % len(d))
    for l in d[:70]:
        print("  " + l[:130])
    if len(d) > 70:
        print("  ... ещё %d строк diff" % (len(d) - 70))
    # Ключевые выключатели состава: архитектуры, цели cmake, флаги
    for key in ("CMAKE_CUDA_ARCHITECTURES", "arch", "-DGGML", "timeout-minutes",
                "workflow_dispatch", "push"):
        ca = sum(1 for l in la if key in l)
        cb = sum(1 for l in lb if key in l)
        print("  %-26s master=%-3d kit-all-sync=%-3d %s"
              % (key, ca, cb, "ОДИНАКОВО" if ca == cb else "РАЗНОЕ ЧИСЛО УПОТРЕБЛЕНИЙ"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
