"""Таблица пинов таксономии: словарь, STRATA_TAGS и живые носители снятых ключей.

Для каждого пина канона печатает: число ключей в блоке `tags` словаря `tag-catalog.json`, число
ключей в `STRATA_TAGS` собранного `data.js` и разницы между ними; по каждому снятому ключу -
сколько строк реестра `article-tags.json` его назначают, сколько документов `data.js` его держат и
сколько файлов `.md` упоминают его буквально. Печатает корень разрешения и HEAD, чтобы строку
таблицы можно было приложить к письму вместо пересъёмки чужого базиса.

Запуск: python plan94_r33_pin_table.py [пин ...]
"""
import json
import re
import subprocess
import sys

ROOT = "C:/Projects/Strata-3060Ti"
DOCS = ROOT + "/docs"
REMOVED = ("topic:inbox", "topic:srp", "topic:xswitcher")
DEFAULT_PINS = ("b23a7d7^", "b23a7d7", "29e824f", "1290496", "71b1ea9", "HEAD")


def blob(pin, path):
    r = subprocess.run(["git", "-C", DOCS, "show", "%s:%s" % (pin, path)], capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def block(data_text, name):
    """Блок window.STRATA_* из data.js: массив или объект, терминатор - закрывающая скобка строки."""
    m = re.search(r"%s\s*=\s*(\[.*?\n\]|\{.*?\n\});" % name, data_text, re.S)
    return json.loads(m.group(1)) if m else None


def main():
    pins = sys.argv[1:] or DEFAULT_PINS
    print("корень разрешения: %s | DOCS: %s" % (ROOT, DOCS))
    print("HEAD: %s" % subprocess.run(["git", "-C", DOCS, "log", "--oneline", "-1"],
                                       capture_output=True, text=True).stdout.strip())
    print("%-11s %7s %7s %7s %7s | снятые ключи" % ("пин", "словарь", "STRATA", "строк", "докум."))
    for pin in pins:
        try:
            keys = set(json.loads(blob(pin, "tag-catalog.json")).get("tags") or {})
        except Exception as exc:
            print("%-11s словарь не разобран: %s" % (pin, exc))
            continue
        data = blob(pin, "data.js")
        skeys = set(block(data, "STRATA_TAGS") or {})
        docs = block(data, "STRATA_DOCS") or []
        try:
            rows = json.loads(blob(pin, "article-tags.json")).get("tags") or {}
        except Exception:
            rows = {}
        parts = []
        for k in REMOVED:
            reg_rows = sum(1 for v in rows.values() if k in (v or []))
            n_docs = sum(1 for d in docs if k in (d.get("tags") or []))
            md = subprocess.run(["git", "-C", DOCS, "grep", "-l", "-F", k, pin, "--", "*.md"],
                                capture_output=True, text=True).stdout.splitlines()
            parts.append("%s: реестр %d, документов %d, .md %d" % (k.split(":")[1], reg_rows, n_docs, len(md)))
        print("%-11s %7d %7d %7d %7d | %s" % (pin, len(keys), len(skeys), len(rows), len(docs), " | ".join(parts)))
        print("%-11s разницы: только в словаре %s | только в STRATA_TAGS %s"
              % ("", sorted(keys - skeys) or "нет", sorted(skeys - keys) or "нет"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
