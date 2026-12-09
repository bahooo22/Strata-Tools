#!/usr/bin/env python3
"""Мерка покрытия i18n gateway: ключи словаря против ключей, которые реально используют HTML и app.js.

Использование: python check_gw_i18n_keys.py [путь к harness/gateway]
Вывод: неиспользуемые ключи словаря и используемые, но отсутствующие в словаре.
rc=1 если есть хотя бы один из двух списков.
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else
                    r"C:\Projects\Strata-3060Ti\harness\gateway")


def dict_keys(text: str) -> set[str]:
    m = re.search(r"const DICT = \{(?P<body>.*)\n\};", text, re.S)
    if not m:
        raise SystemExit("DICT не найден")
    return set(re.findall(r'"([^"]+)"\s*:', m.group("body")))


def used_keys(files, keys: set[str]) -> set[str]:
    """Ключи, которые фронт реально достает: атрибуты разметки, вызовы t("...") и ключевые слова
    в JS-таблицах (ROLE = {user: "log.user", ...}).

    Для JS перебираем сами ключи и ищем их как отдельную строку в кавычках: парсить кавычки
    регуляркой нельзя — в app.js есть шаблонные строки, и наивный поиск по `"` склеивает
    куски кода в один «мнимый» литерал, из-за чего реальные ключи ложно падают в мёртвые.
    """
    out: set[str] = set()
    for f in files:
        t = f.read_text(encoding="utf-8")
        for attr in ("data-i18n", "data-i18n-title", "data-i18n-ph"):
            out |= set(re.findall(rf'{attr}="([^"]+)"', t))
        out |= set(re.findall(r'\bt\(\s*"([^"]+)"', t))
        if f.suffix == ".js":
            out |= {k for k in keys if re.search(r'["\']' + re.escape(k) + r'["\']', t)}
    return out


def main() -> int:
    i18n = (ROOT / "web" / "i18n.js").read_text(encoding="utf-8")
    keys = dict_keys(i18n)
    used = used_keys([ROOT / "web" / "index.html", ROOT / "web" / "admin.html",
                      ROOT / "web" / "app.js", ROOT / "web" / "md.js"], keys)
    unused = sorted(keys - used)
    missing = sorted(used - keys)
    print(f"ключей в словаре: {len(keys)}")
    print(f"используется: {len(used & keys)}")
    print(f"мёртвых ключей: {len(unused)} {unused}")
    print(f"использовано без словаря: {len(missing)} {missing}")
    ru = len(re.findall(r'"[^"]+"\s*:', re.search(r"ru: \{(?P<b>.*?),\n  \},", i18n, re.S).group("b")))
    en = len(re.findall(r'"[^"]+"\s*:', re.search(r"en: \{(?P<b>.*?),\n  \},", i18n, re.S).group("b")))
    print(f"парность словарей: ru={ru} en={en}")
    return 1 if unused or missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
