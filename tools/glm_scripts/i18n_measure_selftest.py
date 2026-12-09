#!/usr/bin/env python3
"""Саботаж-контроль меры check_gw_i18n_keys.py: зелёный снимок сам по себе ничего не доказывает.

Кладём две известные поломки в копию фронта и проверяем, что мера ловит ОБЕ:
ключ, использованный без словаря, и ключ, который перестали использовать.
rc=0 только если оба срабатывания есть; иначе мера мертва и ей нельзя верить.
"""
from __future__ import annotations

import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
MEASURE = HERE / "check_gw_i18n_keys.py"
WEB = pathlib.Path(sys.argv[1] if len(sys.argv) > 1
                   else r"C:\Projects\Strata-3060Ti\harness\gateway\web")
PY = sys.executable


def run(gateway: pathlib.Path) -> tuple[int, str]:
    """Мера ждёт корень gateway (она сама делает ROOT/'web'/...), а не каталог web."""
    r = subprocess.run([PY, "-X", "utf8", str(MEASURE), str(gateway)],
                       capture_output=True)
    out = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
    return r.returncode, out


def main() -> int:
    if not MEASURE.exists():
        print(f"[FAIL] нет меры: {MEASURE}")
        return 2
    with tempfile.TemporaryDirectory() as td:
        gateway = pathlib.Path(td) / "gw"
        shutil.copytree(WEB, gateway / "web")
        base_rc, base_out = run(gateway)
        appjs = gateway / "web" / "app.js"
        text = appjs.read_text(encoding="utf-8")
        first_key = re.search(r'applyI18n\(document\)', text)
        # поломка 1: обращение к ключу, которого в словаре нет
        text = text.replace("function applyLang(next) {",
                            'function applyLang(next) {\n  t("zz.bogus.key");', 1)
        # поломка 2: убираем реальное использование ключа, который больше нигде не нужен
        html = gateway / "web" / "index.html"
        ht = html.read_text(encoding="utf-8")
        dead = re.search(r'data-i18n="hdr\.export"', ht)
        ht = ht.replace('data-i18n="hdr.export"', 'data-dead="x"', 1)
        if not (first_key and dead):
            print("[FAIL] саботаж не применился: якоря не найдены")
            return 2
        appjs.write_text(text, encoding="utf-8")
        html.write_text(ht, encoding="utf-8")
        rc, out = run(gateway)
        print("--- контроль (сломанная копия) ---")
        print(out.strip())
        bad_missing = "zz.bogus.key" in out
        bad_dead = "hdr.export" in out
        print(f"ловит «без словаря»: {bad_missing}; ловит «мёртвый»: {bad_dead}")
        print("--- снимок боевого дерева ---")
        print(base_out.strip(), f"(rc={base_rc})")
        if not (bad_missing and bad_dead and rc == 1):
            print("[FAIL] мера слепая: её результат нельзя принимать как доказательство")
            return 1
        print("[OK] мера жива: обе поломки пойманы, rc=1")
        return 0 if base_rc == 0 else 3


if __name__ == "__main__":
    raise SystemExit(main())
