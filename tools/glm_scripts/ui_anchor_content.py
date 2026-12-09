#!/usr/bin/env python3
r"""Содержательная сверка якорей ui-compare.md: указывает ли «файл:строка» ровно на тот код,
о котором в этом же абзаце речь.

Что закрывает помимо ui_anchor_coverage.py:
  1) «голые» координаты `:20` и списки `:438,449` - прежняя мерка их не видела вовсе, они
     наследуют файл от ближайшего названного в абзаце; названным считается и `файл:строка`,
     и голое имя в кавычках без координат (`gw/web/style.css` ровно два `@media` - `:76-80`);
  2) строка в диапазоне и непустая - ещё не значит «про это»: здесь по абзацу собираются
     технические токены (идентификаторы, свойства CSS, имена полей) и ищется, попался ли хоть
     один в окне вокруг якоря.

Читается ревизия из задания (engine 72fd5013, harness 9917395); файлы вне этих двух
репозиториев - диск, и это помечено в вердикте. Разрешение путей и чтение ревизий берутся
из ui_anchor_coverage.py, чтобы две меры не разъехались.

Вердикты: ОК (токен в окне), РЯДОМ (токен в файле, но не в окне), НЕТ_ТОКЕНА (ни одного
токена абзаца в файле), НЕ_НАЙДЕНО (нет файла/строки на ревизии), БЕЗ_ТОКЕНА (в абзаце искать
нечего - одни цифры и проза; дефектом не считается, но список печатается).

Запуск: python ui_anchor_content.py [--selftest] [--window 6] [--disk] [--full]
"""
import argparse
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ui_anchor_coverage as cov

DOC = cov.DOC
NUMS = r"\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*"
# `+` в классе имён обязателен: у SvelteKit файлы маршрутов живут как `+page.svelte`,
# и без него якорь `ui/src/routes/search/+page.svelte` оставался бы безымянным
EXPLICIT = re.compile(rf"^([a-zA-Z0-9_./\\+-]+):({NUMS})$")
BARE = re.compile(rf"^:({NUMS})$")
# имя файла без координат: `gw/web/style.css` ровно два @media - `:76-80`. Документ так пишет
# постоянно, и без этого правила голые номера уезжают к предыдущему файлу абзаца.
NAMED = re.compile(r"^([a-zA-Z0-9_./\\+-]+\.[a-zA-Z][a-zA-Z0-9]*)$")
TECH = re.compile(r"[A-Za-z_][A-Za-z0-9_.$-]{2,}")
# имена файлов, движки и слова легенды попадание не доказывают
STOP = {"js", "ts", "css", "html", "py", "md", "json", "svelte", "bat", "ps1", "exe", "get",
        "post", "http", "https", "www", "com", "org", "strata", "llama", "gateway", "harness",
        "engine", "index", "app", "server", "style", "readme", "chat", "chats", "store",
        "settings", "constants", "services", "lib", "src", "tools", "ui", "web", "gw",
        "true", "false", "null", "undefined", "this", "function", "return", "const", "var"}


def named_file(span):
    """Имя файла в кавычках без координат. Одной формы мало: `idb.open` и `llama.cpp` выглядят
    как файл, но файл - только то, что разворачивается в существующий путь."""
    m = NAMED.match(span)
    return m.group(1) if m and cov.resolve(m.group(1))[0] is not None else None


def tokens(sents):
    """Технические токены абзацев: из обратных кавычек, кроме самих координат и имён файлов."""
    out = []
    for s in sents:
        for span in re.findall(r"`([^`]+)`", s):
            if EXPLICIT.match(span) or BARE.match(span) or named_file(span):
                continue
            for t in TECH.findall(span):
                if t.split(".")[0].lower() in STOP or t.isdigit():
                    continue
                out.append(t)
    return out


def parts(spec):
    """`438,449-450` -> [(438,438),(449,450)]."""
    rows = []
    for chunk in spec.split(","):
        a, _, b = chunk.partition("-")
        rows.append((int(a), int(b) if b else int(a)))
    return rows


def anchors(text):
    """[(файл, старт, конец, строка_дока, абзац)]; голые `:N` наследуют последний названный
    файл абзаца - как `файл:строка`, так и голое имя `gw/web/style.css` без координат;
    абзац = блок до пустой строки."""
    off = 0
    for para in re.split(r"\n\s*\n", text):
        last = None
        if not para.strip():
            off = text.index(para, off) + len(para) if para else off
            continue
        idx = text.index(para, off)
        base = text.count("\n", 0, idx)
        off = idx + len(para)
        for line_no, line in enumerate(para.splitlines(), 1):
            mdn = base + line_no
            for m in re.finditer(r"`([^`\n]+)`", line):
                span = m.group(1)
                me, mb = EXPLICIT.match(span), BARE.match(span)
                if me:
                    last = me.group(1)
                    for st, en in parts(me.group(2)):
                        yield (last, st, en, mdn, para)
                elif mb and last:
                    for st, en in parts(mb.group(1)):
                        yield (last, st, en, mdn, para)
                else:
                    f = named_file(span)
                    # голое имя задаёт цель только если такой файл реально существует:
                    # иначе `llama.cpp` в прозе утаскивает за собой все соседние `:N`
                    if f:
                        last = f


def check(rel, st, en, sents, pin=True, window=6):
    hit, how = cov.resolve(rel)
    if hit is None:
        return "НЕ_НАЙДЕНО", how, ""
    lines, whence = cov.lines_of(hit, pin)
    if lines is None:
        return "НЕ_НАЙДЕНО", f"{rel} нет на {whence}", ""
    if st > len(lines) or en > len(lines):
        return "НЕ_НАЙДЕНО", f"{hit.name}: на {whence} только {len(lines)} строк", ""
    tk = tokens(sents)
    if not tk:
        return "БЕЗ_ТОКЕНА", f"{how}: в абзаце нет технического токена", lines[st - 1].strip()[:70]
    lo, hi = max(0, st - 1 - window), min(len(lines), en + window)
    win, whole = "\n".join(lines[lo:hi]), "\n".join(lines)
    for t in tk:
        if t in win:
            return "ОК", f"{how} [{whence}] окно {lo+1}-{hi} поймало `{t}`", lines[st - 1].strip()[:70]
    for t in tk:
        if t in whole:
            return "РЯДОМ", (f"{how} [{whence}] в окне {lo+1}-{hi} ни одного токена; "
                             f"`{t}` есть в файле"), lines[st - 1].strip()[:70]
    return "НЕТ_ТОКЕНА", (f"{how} [{whence}] ни одного из {len(tk)} токенов абзаца в файле; "
                          f"первые: {', '.join(tk[:5])}"), lines[st - 1].strip()[:70]


def selftest():
    """Саботаж: голый `:N` наследует последний названный файл абзаца, списки `:438,449`
    разворачиваются в отдельные координаты, токен вне окна даёт РЯДОМ, а не ОК, окно
    действительно узкое, а чужого файла хватает НЕ_НАЙДЕНО."""
    bad = 0
    rows = [(f, st, en) for f, st, en, _, _ in anchors(
        "Страта: IndexedDB `web/chatstore.js:17`, стор `chats` `:20`, поиск `:41-45`\n"
        "и группы `web/history.js:32-39`, `:41`\n\nвторой абзац `:99` без файла\n")]
    if rows != [("web/chatstore.js", 17, 17), ("web/chatstore.js", 20, 20),
                ("web/chatstore.js", 41, 45), ("web/history.js", 32, 39),
                ("web/history.js", 41, 41)]:
        print(f"selftest: разбор якорей дал {rows}"); bad += 1
    # имя файла без координат задаёт цель; не-файл (`llama.cpp` как имя проекта) - нет
    named = [(f, st, en) for f, st, en, _, _ in anchors(
        "в `gw/web/style.css` два @media - `:76-80`, у `llama.cpp` голое `:5`\n")]
    if named != [("gw/web/style.css", 76, 80), ("gw/web/style.css", 5, 5)]:
        print(f"selftest: голое имя файла дало {named}"); bad += 1
    if cov.resolve("llama.cpp")[0] is not None:
        print("selftest: `llama.cpp` разворачивается в файл - контроль перестал различать"); bad += 1
    if named_file("idb.open") or named_file("llama.cpp"):
        print("selftest: вызов или имя проекта принят за файл"); bad += 1
    if named_file("gw/web/style.css") != "gw/web/style.css":
        print("selftest: настоящее имя файла без координат не распознано"); bad += 1
    if named_file("ui/src/routes/search/+page.svelte") != "ui/src/routes/search/+page.svelte":
        print("selftest: svelte-маршрут с `+` в имени не распознан"); bad += 1
    if parts("438,449-450") != [(438, 438), (449, 450)]:
        print("selftest: список координат разворачивается неверно"); bad += 1
    if tokens(["`idb.open(\"strata\", 1)` и `web/chatstore.js:17`"]) != ["idb.open"]:
        print(f"selftest: токены извлеклись как {tokens(['`idb.open(`'])}"); bad += 1
    v, why, _ = check("web/chatstore.js", 17, 17, ["`idb.open`"], pin=False, window=0)
    if v != "ОК":
        print(f"selftest: chatstore.js:17 c idb.open ожидали ОК, получили {v} ({why})"); bad += 1
    v, why, _ = check("web/chatstore.js", 1, 1, ["`net_takogo_predmeta`"], pin=False)
    if v != "НЕТ_ТОКЕНА":
        print(f"selftest: несуществующий токен дал {v} ({why})"); bad += 1
    v, why, _ = check("net-takogo.js", 1, 1, ["`idb.open`"], pin=False)
    if v != "НЕ_НАЙДЕНО":
        print("selftest: выдуманный файл дал не НЕ_НАЙДЕНО"); bad += 1
    # заголовок файла: токен есть в файле, но не в нулевом окне - ОК быть не должно
    v, _, _ = check("web/history.js", 1, 1, ["`groupedByDay`"], pin=False, window=0)
    if v == "ОК":
        print("selftest: window=0 даёт ОК на дальней строке - окно не ограничено"); bad += 1
    print("selftest: OK, наследование голых координат, списки, токены и узкое окно проверены"
          if bad == 0 else f"selftest: ПРОВАЛ кейсов {bad}")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--window", type=int, default=6)
    ap.add_argument("--disk", action="store_true", help="читать диск вместо пинных ревизий")
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    text = DOC.read_text(encoding="utf-8")
    seen = {}
    for rel, st, en, mdn, para in anchors(text):
        e = seen.setdefault((rel, st, en), {"md": [], "para": {}})
        e["md"].append(mdn)
        e["para"][para] = None
    order = {"ОК": 0, "БЕЗ_ТОКЕНА": 1, "РЯДОМ": 2, "НЕТ_ТОКЕНА": 3, "НЕ_НАЙДЕНО": 4}
    res = []
    for (rel, st, en), e in seen.items():
        v, why, row = check(rel, st, en, list(e["para"]), not a.disk, a.window)
        res.append((v, rel, st, en, e["md"], why, row))
    res.sort(key=lambda r: (order[r[0]], r[1], r[2]))
    counts = {}
    for r in res:
        counts[r[0]] = counts.get(r[0], 0) + 1
    print(f"координат (с голыми и списками): {len(res)}   " +
          "   ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda x: order[x[0]])) +
          f"   [{'ревизии: engine 72fd5013, harness 9917395' if not a.disk else 'диск'}]")
    for v, rel, st, en, mds, why, row in res:
        if v == "ОК" and not a.full:
            continue
        rng = f"{st}" if st == en else f"{st}-{en}"
        print(f"  {v:<11} {rel}:{rng}  md:{','.join(map(str, mds[:4]))}\n"
              f"              {why}\n              строка: {row}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
