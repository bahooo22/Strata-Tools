#!/usr/bin/env python3
"""Разбор первичника kit499: делит «прямые пересечения» на несущие и шумовые.

Шум — ось «наши кванты»: iq3_s / iq4_xs у апстрима обычные кванты и сами по себе
ничего про нас не доказывают. Несущие оси: наше железо, наши флаги и API, 8 ГиБ,
арена экспертов, наш комплект.

Второй шаг — проверить каждое совпадение руками: тело берётся заново, и печатается
РОВНО то слово, которое его дало. Без этого «104 пересечения» — просто число из
собственной фильтрации, а не находка.

Запуск: python -X utf8 kit500_core_split_2026-11-13.py [--verify] [--limit N]
Коды выхода: 0 — раздел состоялся и находок нет, 1 — находки есть,
2 — раздел не состоялся (первичник не читается или записей нет).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com"
NOISY = "наши кванты"
CARRY = ("наше железо (3060 / sm_86 / ga102)", "наши флаги и API",
         "8 ГиБ VRAM", "арена экспертов и оффлоад", "наш комплект и наши артефакты")

# Строго наше: железо и флаги/API, которых в апстриме без нас не бывает. «8 gb»
# и «expert cache» в этот список сознательно не входят — у апстрима это обычные
# слова, они дают ложную ширину совпадения.
STRICT = {"3060", "sm_86", "ga102", "fit_max_tokens", "vram-reserve-mib",
          "vram_reserve_mib", "moe-cache-mib", "moe_cache_mib", "att-mb", "att_mb",
          "mtp-q4", "conf_steps", "mem_large_pages", "partial_pin", "partial-pin",
          "n-cpu-moe", "n_cpu_moe", "draft-vocab", "gpu-infer-kit", "strata-q36.exe",
          "strata_kq", "kit-all", "bahooo22"}


_K499 = None


def kit499():
    """Сама мера kit499: от неё берём и ядро осей, и очистку дайджеста от
    иероглифов. Своя копия любого из них — второй, гарантированно разошедшийся
    носитель."""
    global _K499
    if _K499 is None:
        src = pathlib.Path("E:/tmp/kit499_ours_mentions_and_narrow_filter_2026-11-13.py")
        spec = importlib.util.spec_from_file_location("kit499", src)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _K499 = mod
    return _K499


def load_core_dict():
    return kit499().CORE


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    return ""


TOK = ""
deads: list = []


def get_body(repo: str, number: int):
    global TOK
    if not TOK:
        TOK = token()
    url = "%s/repos/%s/issues/%d" % (API, repo, number)
    req = urllib.request.Request(url, headers={
        "User-Agent": "strata-kit-ci/1.0",
        "Accept": "application/vnd.github+json",
    })
    if TOK:
        req.add_header("Authorization", "token " + TOK)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                obj = json.loads(r.read() or b"null")
            return (obj.get("body") or ""), 200
        except urllib.error.HTTPError as exc:
            if exc.code >= 500 and attempt < 2:
                time.sleep(8)
                continue
            deads.append("%s -> HTTP %s" % (url, exc.code))
            return "", exc.code
        except Exception as exc:                                # noqa: BLE001
            if attempt < 2:
                time.sleep(8)
                continue
            deads.append("%s -> %s" % (url, exc))
            return "", 0
    return "", 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=pathlib.Path,
                    default=pathlib.Path("E:/tmp/upstream-narrow-2026-11-13.json"))
    ap.add_argument("--out", type=pathlib.Path,
                    default=pathlib.Path("E:/tmp/upstream-core-split-2026-11-13.md"))
    ap.add_argument("--verify", action="store_true",
                    help="переснять тела и напечатать слово, давшее совпадение")
    ap.add_argument("--limit", type=int, default=0, help="0 — все несущие записи")
    ap.add_argument("--selftest", action="store_true",
                    help="двусторонний контроль: заведомое совпадение и заведомо отсутствующее слово")
    a = ap.parse_args()

    if a.selftest:
        body, code = get_body("Niko1221/Strata", 5885)
        if code != 200 or not body:
            print("контроль не состоялся: тело Strata#5885 -> HTTP %s" % code)
            return 2
        text = body.lower()
        hit = sorted(set(w for w in STRICT if w in text))
        # Вторая половина контроля: запись, где наших слов быть не должно, обязана
        # дать пусто. Иначе мера, всегда возвращающая «находку», выглядела бы живой.
        ctl_body, ctl_code = get_body("Niko1221/Strata", 5812)
        ctl = sorted(set(w for w in STRICT if w in ctl_body.lower())) if ctl_code == 200 else ["?"]
        print("контроль: тело байт=%d, строгих слов=%d %s; чистая запись 5812 -> %d %s"
              % (len(body), len(hit), hit, len(ctl), ctl))
        ok = bool(hit) and not ctl
        print("ВЕРДИКТ: %s" % ("контроль сработал" if ok else "контроль НЕ сработал"))
        return 2 if ok else 0

    try:
        data = json.loads(a.raw.read_text(encoding="utf-8"))
        rows = data["narrow"]["core"]
    except Exception as exc:                                    # noqa: BLE001
        print("не состоялся: первичник %s не даёт narrow/core: %s" % (a.raw, exc))
        return 2
    if not rows:
        print("не состоялся: в первичнике узких записей 0")
        return 2

    core_axes = load_core_dict()
    other_rows = data["narrow"]["other"]

    carrying = [r for r in rows if any(k in r["core"] for k in CARRY)]
    noisy_only = [r for r in rows if r["core"] == [NOISY]]
    n_strict, n_bodies = 0, 0

    L = ["# Разбор узкого фильтра kit499", "",
         "первичник: %s" % a.raw, "",
         "- узких записей (попало в фильтр): %d" % len(rows),
         "- из них только по квантам (шум): %d" % len(noisy_only),
         "- с несущей осью (железо / флаги / 8 ГиБ / арена / комплект): %d" % len(carrying),
         "- вне узкого фильтра, только по широким темам: %d" % len(other_rows), ""]

    if a.verify:
        order = sorted(carrying, key=lambda r: (r["created"], r["repo"], r["number"]))
        if a.limit:
            order = order[-a.limit:]
        strict_rows, soft_rows = [], []
        for r in order:
            body, code = get_body(r["repo"], r["number"])
            if code != 200:
                deads.append("тело %s#%d -> HTTP %s" % (r["repo"], r["number"], code))
                r["_words"] = "ПРОВЕРКА НЕ СОСТОЯЛСЯ (HTTP %s)" % code
                r["_strict"] = []
                soft_rows.append(r)
                continue
            text = " ".join([r["title"], body, r["author"]]).lower()
            hits = []
            for axis in CARRY:
                ws = sorted(set(w for w in core_axes[axis] if w in text))
                if ws:
                    hits.append("%s: %s" % (axis.split(" (")[0], ", ".join(ws)))
            r["_words"] = " ; ".join(hits)
            r["_strict"] = sorted(set(w for w in STRICT if w in text))
            (strict_rows if r["_strict"] else soft_rows).append(r)
            time.sleep(1.2)

        def emit(rows, cols):
            L.append("| создан | репозиторий | тип | номер | автор | комм. | %s | заголовок |" % cols)
            L.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
            for r in rows:
                cell = ", ".join(r["_strict"]) if cols == "строгие слова" else r["_words"]
                L.append("| %s | %s | %s | [#%d](%s) | %s | %d | %s | %s |"
                         % (r["created"], r["repo"], r["kind"], r["number"], r["url"],
                            r["author"], r["comments"], cell or "—", r["title"]))

        L.append("## Строго наше: железо или наши флаги прямо в тексте (%d)" % len(strict_rows))
        L.append("")
        emit(strict_rows, "строгие слова")
        L.append("")
        L.append("## Проверенные слова по всем несущим осям, включая мягкие «8 gb» / "
                 "«expert cache» (%d)" % (len(strict_rows) + len(soft_rows)))
        L.append("")
        emit(strict_rows + soft_rows, "оси и слова")
        L.append("")
        carrying = strict_rows + soft_rows
        n_strict, n_bodies = len(strict_rows), len(order)

    L.append("## Только кванты (шум): %d" % len(noisy_only))
    L.append("")
    L.append("| создан | репозиторий | тип | номер | заголовок |")
    L.append("| --- | --- | --- | --- | --- |")
    for r in sorted(noisy_only, key=lambda r: (r["created"], r["repo"]))[:40]:
        L.append("| %s | %s | %s | [#%d](%s) | %s |"
                 % (r["created"], r["repo"], r["kind"], r["number"], r["url"], r["title"]))
    L.append("")
    L.append("## Журнал")
    L.append("- переснято тел: %d, несостоявшихся запросов: %d" % (n_bodies, len(deads)))
    for d in deads:
        L.append("- не состоялся: " + d)
    L.append("- заменено последовательностей иероглифов в дайджесте: [cjk-счёт]"
             " (чужие апстримные заголовки; первичник .json не правится)")
    L.append("")
    L.append("## Вердикт")
    L.append("строгих пересечений=%d; несущих пересечений=%d; только-квантовых=%d; "
             "несостоявшихся запросов=%d"
             % (n_strict, len(carrying), len(noisy_only), len(deads)))

    text = "\n".join(L) + "\n"
    text, cjk = kit499().scrub(text)
    text = text.replace("[cjk-счёт]", str(cjk))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(text, encoding="utf-8")
    print("байт=%d строк=%d иероглифов_замен=%d -> %s"
          % (len(text.encode()), text.count("\n") + 1, cjk, a.out))
    print("строгих=%d несущих=%d только-квантов=%d тел=%d несостоявшихся=%d"
          % (n_strict, len(carrying), len(noisy_only), n_bodies, len(deads)))
    if deads:
        return 2
    return 1 if carrying else 0


if __name__ == "__main__":
    sys.exit(main())
