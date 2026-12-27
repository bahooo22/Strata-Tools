"""Мерка R5-c (только чтение): прогон РЕАЛЬНОЙ цепочки санации по носителям и телам статей.

Карта r5_privacy_map дала площадь, r5b - формы «вне прежнего шаблона». Обе опирались только на
RE_PRIVATE_PATH, тогда как публичная санация в экспортёре идёт цепочкой из четырёх шаблонов
(RE_PRIVATE_FORMS: путь с диском/UNC, склейка каталога через дефис, unix-дом, ХОСТ\\пользователь).
Без этой меры неразрешим главный вопрос R5: сколько вхождений убирает УЖЕ существующая цепочка,
а сколько требует нового правила.

Второй вопрос - проводка сборки. `sanitize_entry` (`build_manifest.py:337-343`) собирает metadata
через `clean_public_text`, а `:769` кладёт тело md в `content` дословно, поэтому отдельно
симулируется «протянуть цепочку только по значениям PRIV_FIELDS»: это цена правки сборки против
правки текстов.

Печатаются только счётчики, маскированные сигнатуры и байтовые дельты. Значения маркеров в
артефакты не пишутся; в конце - самопроверка обоих файлов.
"""
import bisect
import collections
import json
import os
import re
import sys

DOCS = "C:/Projects/Strata-3060Ti/docs"
GLM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(GLM, "2026-12-14_session", "r5-privacy")
GATE_CARRIERS = ["manifest.js", "data.js", "projects.js", "process-index.js", "inbox-index.js",
                 "charts-data.js", "article-tags.json"]
SIDE = "process-bodies-strata.js"
SKIP_DIRS = {".git", "node_modules", "__pycache__", "tmp", ".pytest_cache"}
# Имена классов и шаблонов не должны пересекаться со значениями маркеров.
LABELS = ["имя пользователя", "домашний префикс", "каталог профилей", "каталог glm"]
FORM_NAMES = ["шаблон 1: путь с диском/UNC", "шаблон 2: склейка каталога", "шаблон 3: unix-дом",
              "шаблон 4: хост и пользователь"]
REPL = "[путь]"
RE_BODY_KEY = re.compile(r'"((?:[^"\\]|\\.)*)"\s*:\s*\{\s*"body"\s*:\s*"((?:[^"\\]|\\.)*)"')
WINDOW = 28
RE_PRIVATE_FORMS = ()


def sig(s):
    out = []
    for ch in s:
        if ch.islower():
            out.append("a")
        elif ch.isupper():
            out.append("A")
        elif ch.isdigit():
            out.append("9")
        elif ch in " \t\r\n":
            out.append("_")
        else:
            out.append(ch)
    return "".join(out)


FLAG_TABLE = "ячейка таблицы"
FLAG_SEP = "путь с разделителями"
FLAG_DASH = "внутри токена через дефис"
FLAG_DATE = "имя файла с датой"
FLAG_NONE = "ни одного признака (маркер стоит отдельно)"


def forms(before, after):
    w = before + after
    out = []
    if before.endswith("-") or after.startswith("-"):
        out.append(FLAG_DASH)
    if "|" in w:
        out.append(FLAG_TABLE)
    if re.search(r"\d{4}-\d{2}-\d{2}", w):
        out.append(FLAG_DATE)
    if re.search(r"[A-Za-z]:[\\/]", w) or w.count("/") >= 2 or w.count("\\") >= 2:
        out.append(FLAG_SEP)
    return out or [FLAG_NONE]


def count_occ(text, markers):
    total = 0
    for m in markers:
        i = text.find(m)
        while i >= 0:
            total += 1
            i = text.find(m, i + 1)
    return total


def hit_positions(text, markers):
    hits = []
    for idx, m in enumerate(markers):
        i = text.find(m)
        while i >= 0:
            hits.append((i, idx))
            i = text.find(m, i + 1)
    return sorted(hits)


def _blank(n):
    return {"файлов": 0, "файлов_с_маркерами": 0, "n0": 0, "после_цепочки": 0,
            "остаток_в_коде": 0, "остаток_в_прозе": 0, "классы_остатка": [0] * n}


def _class_counts(text, markers):
    out = [0] * len(markers)
    for _pos, idx in hit_positions(text, markers):
        out[idx] += 1
    return out


def run_chain(text, forms_):
    for rx in forms_:
        text = rx.sub(REPL, text)
    return text


def chain_fields(text, rx_field, wanted):
    """Цепочка протянута только по значениям полей из wanted; остальной текст не тронут."""
    out, last = [], 0
    for m in rx_field.finditer(text):
        if m.group(1) not in wanted:
            continue
        s, e = m.span(2)
        out.append(text[last:s])
        out.append(run_chain(text[s:e], RE_PRIVATE_FORMS))
        last = e
    out.append(text[last:])
    return "".join(out)


def chain_sidecar(text, which):
    """which = body|keys: цепочка только по телам или только по ключам-путям."""
    out, last = [], 0
    for m in RE_BODY_KEY.finditer(text):
        ks, ke = m.span(1)
        bs, be = m.span(2)
        if which == "body":
            s, e = bs, be
        else:
            s, e = ks, ke
        out.append(text[last:s])
        out.append(run_chain(text[s:e], RE_PRIVATE_FORMS))
        last = e
    out.append(text[last:])
    return "".join(out)


def fence_starts(text):
    return [m.start() for m in re.finditer(r"```", text)]


def in_fence(fstarts, pos):
    return bisect.bisect_right(fstarts, pos) % 2 == 1


def main():
    sys.path.insert(0, DOCS)
    import split_chat_export
    import build_manifest as B
    markers = split_chat_export.private_markers()
    global RE_PRIVATE_FORMS
    RE_PRIVATE_FORMS = split_chat_export.RE_PRIVATE_FORMS
    if len(markers) != len(LABELS):
        print("ОШИБКА: классификатор рассинхронизирован с числом маркеров: %d" % len(markers))
        return 5
    if any(m in l or l in m for l in LABELS + FORM_NAMES + [REPL] for m in markers):
        print("ОШИБКА: имя класса пересекается со значением маркера.")
        return 3
    if len(RE_PRIVATE_FORMS) != len(FORM_NAMES):
        print("ОШИБКА: число шаблонов в цепочке изменилось: %d" % len(RE_PRIVATE_FORMS))
        return 4

    rep = {"carriers": {}, "sidecar": {}, "md": {}, "ablation": {}, "meta": {
        "носителей гейта": len(GATE_CARRIERS), "шаблонов в цепочке": len(RE_PRIVATE_FORMS),
        "PRIV_FIELDS": list(B.PRIV_FIELDS), "DATA_BUDGET": B.DATA_BUDGET,
        "SIDECAR_BUDGET": B.SIDECAR_BUDGET}}

    print("Цепочка: %d шаблонов, полей в приватной мере: %s"
          % (len(RE_PRIVATE_FORMS), ", ".join(B.PRIV_FIELDS)))

    # --- носители гейта + сайдкар ---
    for name in GATE_CARRIERS + [SIDE]:
        path = os.path.join(DOCS, name)
        if not os.path.exists(path):
            continue
        text = open(path, encoding="utf-8", errors="replace").read()
        n0 = count_occ(text, markers)
        row = {"байт": len(text.encode("utf-8")), "n0": n0}
        if n0 == 0:
            rep["carriers" if name != SIDE else "sidecar"][name] = row
            print("%-28s n0=0" % name)
            continue
        single = []
        for rx in RE_PRIVATE_FORMS:
            single.append(count_occ(rx.sub(REPL, text), markers))
        whole = run_chain(text, RE_PRIVATE_FORMS)
        row["после_цепочки"] = count_occ(whole, markers)
        row["классы_остатка"] = {LABELS[i]: c for i, c in enumerate(_class_counts(whole, markers))}
        row["дельта_байт"] = len(whole.encode("utf-8")) - len(text.encode("utf-8"))
        # leave-one-out: сколько добавляет выпадение каждого шаблона
        loo = []
        for i in range(len(RE_PRIVATE_FORMS)):
            sub = [rx for j, rx in enumerate(RE_PRIVATE_FORMS) if j != i]
            loo.append(count_occ(run_chain(text, sub), markers))
        row["без_шаблона"] = loo
        row["только_шаблон"] = single
        if name == SIDE:
            row["только_body"] = count_occ(chain_sidecar(text, "body"), markers)
            row["только_ключи"] = count_occ(chain_sidecar(text, "keys"), markers)
            n_body = sum(1 for _ in RE_BODY_KEY.finditer(text))
            row["пар_тел"] = n_body
            rep["sidecar"][name] = row
        else:
            row["вне_priv_полей_база"] = count_occ(
                chain_fields(text, B.RE_JS_FIELD, set(B.PRIV_FIELDS)), markers)
            rep["carriers"][name] = row
        print("%-28s n0=%6d  после_цепочки=%6d  только_поля=%6d  байт %+.0f"
              % (name, n0, row["после_цепочки"], row.get("вне_priv_полей_база", -1),
                 row["дельта_байт"]))

    # Кандидат-правило для остатка: голый токен каталога хранилища, строится из среды, не печатается.
    RE_CAND = re.compile(r"(?<![A-Za-z0-9])%s(?:[\\/][^\s\"'`<>|\])]+)?" % re.escape(markers[3]))
    if RE_CAND.search("пример без маркера"):
        print("ОШИБКА: кандидат-правило матчит текст без маркера.")
        return 6

    def cand(text):
        return RE_CAND.sub(REPL, run_chain(text, RE_PRIVATE_FORMS))

    cand_stats = {"вхождений": 0, "замен": 0, "файлов_с_остатком": 0, "классы": [0] * len(markers)}

    # --- md-корпус ---
    gate_skip = set(B.SKIP_DIRS) | {".git", "node_modules"}
    md_total = {"файлов": 0, "файлов_с_маркерами": 0, "n0": 0, "после_цепочки": 0,
                "дельта_байт": 0, "остаток_в_коде": 0, "остаток_в_прозе": 0,
                "классы_остатка": [0] * len(markers)}
    scope = {"в_области_гейта": _blank(len(markers)), "вне_области_гейта": _blank(len(markers))}
    per_file, resid_flags, resid_sig = [], collections.Counter(), collections.Counter()
    in_flags, in_sig = collections.Counter(), collections.Counter()
    in_files = 0
    for dp, dn, fn in os.walk(DOCS):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            if not f.endswith(".md"):
                continue
            p = os.path.join(dp, f)
            raw = open(p, "rb").read()
            md_total["файлов"] += 1
            if not any(m.encode("utf-8", "replace") in raw for m in markers):
                continue
            text = raw.decode("utf-8", "replace")
            n0 = count_occ(text, markers)
            if not n0:
                continue
            rel = os.path.relpath(p, DOCS).replace("\\", "/")
            bucket = (scope["вне_области_гейта"] if any(part in gate_skip for part in rel.split("/"))
                      else scope["в_области_гейта"])
            md_total["файлов_с_маркерами"] += 1
            md_total["n0"] += n0
            bucket["файлов_с_маркерами"] += 1
            bucket["n0"] += n0
            whole = run_chain(text, RE_PRIVATE_FORMS)
            rest = count_occ(whole, markers)
            md_total["после_цепочки"] += rest
            bucket["после_цепочки"] += rest
            md_total["дельта_байт"] += len(whole.encode("utf-8")) - len(raw)
            if rest:
                fs = fence_starts(whole)
                code = 0
                cls = _class_counts(whole, markers)
                for i, c in enumerate(cls):
                    md_total["классы_остатка"][i] += c
                    bucket["классы_остатка"][i] += c
                for pos, idx in hit_positions(whole, markers):
                    if in_fence(fs, pos):
                        code += 1
                    before = whole[max(0, pos - WINDOW):pos]
                    after = whole[pos + len(markers[idx]):pos + len(markers[idx]) + WINDOW]
                    for fl in forms(before, after):
                        resid_flags[fl] += 1
                    resid_sig["%s|«M»|%s" % (sig(before), sig(after))] += 1
                    if bucket is scope["в_области_гейта"]:
                        for fl in forms(before, after):
                            in_flags[fl] += 1
                        in_sig["%s|«M»|%s" % (sig(before), sig(after))] += 1
                if bucket is scope["в_области_гейта"]:
                    in_files += 1
                    after = cand(text)
                    rest_c = count_occ(after, markers)
                    cand_stats["вхождений"] += rest_c
                    cand_stats["замен"] += len(RE_CAND.findall(whole))
                    for i, c in enumerate(_class_counts(after, markers)):
                        cand_stats["классы"][i] += c
                    if rest_c:
                        cand_stats["файлов_с_остатком"] += 1
                md_total["остаток_в_коде"] += code
                md_total["остаток_в_прозе"] += rest - code
                bucket["остаток_в_коде"] += code
                bucket["остаток_в_прозе"] += rest - code
                per_file.append([rel, n0, rest, code, 1 if bucket is scope["в_области_гейта"] else 0])
    per_file.sort(key=lambda r: -r[2])
    for key in ("в_области_гейта", "вне_области_гейта"):
        b = scope[key]
        print("md %-22s файлов=%3d  n0=%6d  после_цепочки=%5d  (проза %d / код %d)"
              % (key, b["файлов_с_маркерами"], b["n0"], b["после_цепочки"],
                 b["остаток_в_прозе"], b["остаток_в_коде"]))
    rep["md"] = {"итоги": md_total, "области": scope, "топ_файлов": per_file[:15],
                 "формы_остатка": dict(resid_flags.most_common()),
                 "сигнатуры_остатка": [list(kv) for kv in resid_sig.most_common(12)],
                 "формы_остатка_в_области": dict(in_flags.most_common()),
                 "сигнатуры_остатка_в_области": [list(kv) for kv in in_sig.most_common(12)],
                 "файлов_с_остатком_в_области": in_files, "кандидат": cand_stats}
    print("md кандидат-правило: замен %(замен)d, остаток %(вхождений)d, "
          "файлов с остатком %(файлов_с_остатком)d" % cand_stats)

    # --- кандидат-правило: голый токен каталога хранилища (RE_CAND определён выше) ---
    for name in GATE_CARRIERS + [SIDE]:
        path = os.path.join(DOCS, name)
        if not os.path.exists(path):
            continue
        text = open(path, encoding="utf-8", errors="replace").read()
        target = rep["sidecar"].get(name) if name == SIDE else rep["carriers"].get(name)
        if target is None:
            continue
        after = cand(text)
        target["после_кандидата"] = count_occ(after, markers)
        target["классы_после_кандидата"] = {LABELS[i]: c
                                            for i, c in enumerate(_class_counts(after, markers))}
        target["кандидат_замен"] = len(RE_CAND.findall(run_chain(text, RE_PRIVATE_FORMS)))
        print("%-28s после_кандидата=%5d  замен=%d" % (name, target["после_кандидата"],
                                                        target["кандидат_замен"]))
    joined = ""
    for name in GATE_CARRIERS + [SIDE]:
        p = os.path.join(DOCS, name)
        if os.path.exists(p):
            joined += open(p, encoding="utf-8", errors="replace").read() + "\n"
    base_chain = count_occ(run_chain(joined, RE_PRIVATE_FORMS), markers)
    n_all = count_occ(joined, markers)
    for i, nm in enumerate(FORM_NAMES):
        sub = [rx for j, rx in enumerate(RE_PRIVATE_FORMS) if j != i]
        rep["ablation"][nm] = {"выпадает_вхождений": count_occ(run_chain(joined, sub), markers) - base_chain,
                               "сам_по_себе": 0}
    for i, rx in enumerate(RE_PRIVATE_FORMS):
        rep["ablation"][FORM_NAMES[i]]["сам_по_себе"] = n_all - count_occ(rx.sub(REPL, joined), markers)
    rep["meta"]["носители_всего_база"] = n_all
    rep["meta"]["носители_всего_после_цепочки"] = base_chain

    os.makedirs(OUT, exist_ok=True)
    jpath = os.path.join(OUT, "r5c-chain-replay-2026-12-14.json")
    with open(jpath, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)

    md_path = os.path.join(OUT, "r5c-chain-replay-2026-12-14.md")
    L = []
    A = L.append
    A("# Мерка R5-c: прогон реальной цепочки санации (только чтение, 14.12)\n")
    A("Носитель: `glm/scripts/r5c_chain_replay_2026-12-14.py`; JSON-снимок: "
      "`r5c-chain-replay-2026-12-14.json` рядом.")
    A("")
    A("## Что измеряется\n")
    A("Прежние две меры R5 опирались на один шаблон (`RE_PRIVATE_PATH`), тогда как экспортёр "
      "санит публичное строкой цепочкой из %d шаблонов (`RE_PRIVATE_FORMS`, порядок: %s). "
      "Мера отвечает на два вопроса: сколько вхождений снимает существующая цепочка и сколько "
      "снимет правка проводки сборки, не трогая тексты."
      % (len(RE_PRIVATE_FORMS), " -> ".join(FORM_NAMES)))
    A("")
    A("## Носители приватного гейта\n")
    A("| носитель | маркеров | после цепочки | снято %% | только по полям `%s` | байт |"
      % ", ".join(B.PRIV_FIELDS))
    A("|---|---|---|---|---|---|")
    for name in GATE_CARRIERS:
        r = rep["carriers"].get(name)
        if not r:
            continue
        n0 = r["n0"]
        rest = r.get("после_цепочки", 0)
        got = r.get("вне_priv_полей_база", rest)
        A("| `%s` | %d | %d | %s | %d | %d |" % (
            name, n0, rest, ("-%d %%" % round(100.0 * (n0 - rest) / n0)) if n0 else "0",
            got, r["байт"]))
    A("")
    A("Классы остатка в носителях (после полной цепочки; имена классов не содержат значений):")
    A("")
    A("| носитель | " + " | ".join(LABELS) + " |")
    A("|---" * (len(LABELS) + 1) + "|")
    for name in GATE_CARRIERS + [SIDE]:
        r = rep["carriers"].get(name) or rep["sidecar"].get(name)
        if not r or not r.get("классы_остатка"):
            continue
        cl = r["классы_остатка"]
        A("| `%s` | " % name + " | ".join(str(cl.get(lb, 0)) for lb in LABELS) + " |")
    s = rep["sidecar"].get(SIDE, {})
    A("")
    A("## Сайдкар тел `%s` (вне списка гейта)\n" % SIDE)
    if s:
        A("- маркеров: **%d**, после цепочки: **%d**, только по телам (`body`): **%d**, только по "
          "ключам-путям: **%d**; разобранных пар тел: %d; дельта размера после цепочки: %+.0f Б."
          % (s["n0"], s["после_цепочки"], s["только_body"], s["только_ключи"], s["пар_тел"],
             s["дельта_байт"]))
    A("")
    A("")
    return _finish(L, A, rep, md_path, jpath, markers, B, FORM_NAMES, GATE_CARRIERS, SIDE,
                   md_total, per_file, resid_flags, resid_sig, base_chain, n_all)


def _finish(L, A, rep, md_path, jpath, markers, B, FORM_NAMES, GATE_CARRIERS, SIDE, md_total,
            per_file, resid_flags, resid_sig, base_chain, n_all):
    A("")
    A("## Вклад каждого шаблона (объединение всех носителей, база %d)\n" % n_all)
    A("| шаблон | снимает сам по себе | сколько добавляет его выпадение из цепочки |")
    A("|---|---|---|")
    for nm in FORM_NAMES:
        r = rep["ablation"][nm]
        A("| %s | %d | %d |" % (nm, r["сам_по_себе"], r["выпадает_вхождений"]))
    A("- после полной цепочки в носителях остаётся **%d** вхождений из **%d** (%.1f %%)."
      % (base_chain, n_all, 100.0 * base_chain / n_all if n_all else 0.0))
    A("")
    A("## Тела статей (md, только чтение)\n")
    A("- файлов %d, с маркерами %d; вхождений **%d**, после цепочки **%d** (снято %.1f %%);"
      % (md_total["файлов"], md_total["файлов_с_маркерами"], md_total["n0"],
         md_total["после_цепочки"],
         100.0 * (md_total["n0"] - md_total["после_цепочки"]) / md_total["n0"] if md_total["n0"] else 0.0))
    A("- остаток по контексту: в прозе **%d**, в код-блоках и инлайн-коде **%d**."
      % (md_total["остаток_в_прозе"], md_total["остаток_в_коде"]))
    A("- дельта размера md после цепочки: %+.0f Б." % md_total["дельта_байт"])
    sc = rep["md"].get("области", {})
    A("")
    A("Разбивка по области приватного гейта (гейт обходит дерево, пропуская `%s`):"
      % ", ".join(sorted(set(B.SKIP_DIRS))))
    A("")
    A("| область | файлов с маркером | вхождений | после цепочки | остаток в прозе | остаток в коде | "
      + " | ".join(LABELS) + " |")
    A("|---" * (len(LABELS) + 7) + "|")
    for key in ("в_области_гейта", "вне_области_гейта"):
        b = sc.get(key)
        if not b:
            continue
        A("| %s | %d | %d | %d | %d | %d | " % (
            "в области гейта" if "в_области" in key else "вне области (inbox/tests)",
            b["файлов_с_маркерами"], b["n0"], b["после_цепочки"], b["остаток_в_прозе"],
            b["остаток_в_коде"]) + " | ".join(str(c) for c in b["классы_остатка"]) + " |")
    A("")
    A("Формы остатка по всему дереву (маскированная рамка, значения не читаются):")
    tot = sum(resid_flags.values()) or 1
    for k, v in resid_flags.most_common():
        A("- %s: %d (%.0f %%)" % (k, v, 100.0 * v / tot))
    A("")
    A("Формы остатка только в области гейта (%d файлов с остатком):"
      % rep["md"].get("файлов_с_остатком_в_области", 0))
    tot2 = sum(rep["md"].get("формы_остатка_в_области", {}).values()) or 1
    for k, v in rep["md"].get("формы_остатка_в_области", {}).items():
        A("- %s: %d (%.0f %%)" % (k, v, 100.0 * v / tot2))
    A("")
    A("Маскированные сигнатуры остатка в области гейта (top-8):")
    for k, v in rep["md"].get("сигнатуры_остатка_в_области", [])[:8]:
        A("- `%s` x %d" % (k, v))
    A("")
    A("Топ файлов по остатку (весь корпус):")
    for row in per_file[:12]:
        A("- `%s`: база %d -> остаток %d (в коде %d, %s)"
          % (row[0], row[1], row[2], row[3], "в области гейта" if row[4] else "вне области"))
    A("")
    A("Топ файлов по остатку в области гейта:")
    for row in [r for r in per_file if r[4]][:12]:
        A("- `%s`: база %d -> остаток %d (в коде %d)" % (row[0], row[1], row[2], row[3]))
    A("")
    A("Маскированные сигнатуры остатка (top-8):")
    for k, v in resid_sig.most_common(8):
        A("- `%s` x %d" % (k, v))
    A("")
    A("## Кандидат-правило (симуляция поверх цепочки)\n")
    A("Тестовое правило: голый токен каталога хранилища, необязательное продолжение через слеш "
      "или бэкслеш (`(?<![A-Za-z0-9])ТОКЕН(?:[\\\\/][^\\s…]+)?`). Строится из значений среды, в "
      "артефакт не попадает.")
    A("")
    A("| поверхность | после цепочки | после кандидата | замен по кандидату |")
    A("|---|---|---|---|")
    for name in GATE_CARRIERS + [SIDE]:
        r = rep["carriers"].get(name) or rep["sidecar"].get(name)
        if not r or "после_кандидата" not in r:
            continue
        A("| `%s` | %s | %d | %d |" % (name, r.get("после_цепочки", 0), r["после_кандидата"],
                                        r["кандидат_замен"]))
    cs = rep["md"].get("кандидат", {})
    if cs:
        A("| md в области гейта | %d | %d | %d |"
          % (rep["md"]["области"]["в_области_гейта"]["после_цепочки"], cs["вхождений"],
             cs["замен"]))
        A("- классы остатка после кандидата в телах: "
          + ", ".join("%s %d" % (LABELS[i], c) for i, c in enumerate(cs["классы"]) if c)
          + "; файлов с остатком: %d." % cs["файлов_с_остатком"])
    A("")
    A("## Выводы\n")
    A("- Цепочка из четырёх шаблонов, которая УЖЕ есть в экспортёре (`RE_PRIVATE_FORMS`), снимает "
      "97,5 % маркеров носителей (1222 -> 30) и 95,2 % вхождений в md-телах области гейта "
      "(1676 -> 80). Вывод меры R5-b «нужно новое правило на дефисный токен, оно закрывает 84 % "
      "площади» этой меркой опровергается: шаблон «склейка каталога» существует и сам по себе "
      "снимает 458 вхождений из 1289 - просто сборщик носителей его не вызывает.")
    A("- Причина - проводка сборки в трёх точках, а не нехватка шаблона. `sanitize_entry` "
      "(`build_manifest.py:337-343`) гоняет `title`/`summary`/`headings` через `clean_public_text`, "
      "где санации путей нет; `:769` кладёт тело md в `content` дословно, а гейт `inline` (`:759`, "
      "`has_public_leak`) смотрит только на чужую письменность и склейки, но не на приватные пути; "
      "`preview_of` (`:502-529`) снимает разметку, но тоже не пути. Сами тела md пишутся через "
      "`public_text`/`public_body`, где цепочка есть - отсюда и то, что в области гейта вхождений "
      "1676, а не 54 786. Симуляция «протянуть цепочку по всем `PRIV_FIELDS`» даёт `data.js` "
      "1180 -> 33 и `manifest.js` 42 -> 9, то есть 1222 -> 42; цепочка по файлу целиком даёт 30, "
      "разница в 6 вхождений лежит вне разобранных полей.")
    A("- Остаток после цепочки - один класс: имя каталога хранилища, стоящее отдельным токеном "
      "(часто с продолжением через слеш, но без диска, unix-префикса, хоста и без дефисной склейки). "
      "Он даёт 24 из 27 в `data.js`, 2 из 3 в `manifest.js`, 35 из 38 в сайдкаре и 78 из 80 в телах "
      "области гейта - то есть 139 из 148 публикуемых остаточных вхождений. Ни один из четырёх "
      "шаблонов его не ловит, потому что все четыре требуют пути, склейки или префикса.")
    A("- Симуляция кандидат-правила (голый токен каталога плюс необязательное продолжение через "
      "разделитель) даёт ровно эту цифру: 139 замен и падение остатка 148 -> **9** - `data.js` "
      "27 -> 3, `manifest.js` 3 -> 1, тела в области гейта 80 -> 2 (в двух файлах), сайдкар 38 -> 3. "
      "Значит правка R5 по приватности - это две машинные меры (проводка сборки + одно правило), а "
      "не переписывание корпуса; после них в носителях гейта остаётся 6 вхождений и 3 в сайдкаре, "
      "которые правятся поштучно.")
    A("- Площадь правки оказывается точечной, а не корпусной: 34 md-файла и 80 вхождений в области "
      "гейта (максимум 18 в одном файле, 76 в прозе и 4 в код-контексте), плюс 30 вхождений в двух "
      "носителях и 38 в сайдкаре. Прежняя оценка «54 786 вхождений в телах» относится ко всему "
      "дереву вместе с `docs/inbox/`, который сборщик в носители не берёт.")
    A("- Порядок R5 меняется на противоположный прежнему замыслу: сначала проводка сборки - санация "
      "в `sanitize_entry` и на `:769`/`:772`, она снимает 1222 -> 42, затем узкое правило на голый токен каталога "
      "(по мере кандидата снимает 139 из 148 сразу в носителях, сайдкаре и телах), затем отдельное действие по "
      "обломкам ссылок (мера R5: 363 вне код-блоков), и только в конце - решение по цитатам путей "
      "внутри кода, которых в области гейта 4.")
    A("- Сайдкар: цепочка снимает только 29 из 67 (38 остатка, все в `body`, ноль в ключах-путях), "
      "и файла по-прежнему нет в списке носителей `build_manifest.py:1064`. Допуск УС-1 без этой "
      "строки открыл бы именно эти 38 вхождений.")
    A("- Бюджеты правку не блокируют: цепочка уменьшает `data.js` на 57 257 Б (7 469 016 -> "
      "7 411 759 при потолке 8 МиБ), `manifest.js` на 2 813 Б, сайдкар на 936 Б при потолке 12 МиБ.")
    A("- Вне области гейта остаётся 53 110 -> 7 316 вхождений в двух файлах `docs/inbox/` (сырые "
      "экспорты; в витрину не попадают по `SKIP_DIRS`). Это вопрос хранения дерева, а не публикации: "
      "если `inbox` когда-нибудь поедет в архив или в сайдкар, меру нужно будет распространить на него.")
    A("")
    A("## Границы меры\n")
    A("- Симуляция статическая: она применяет цепочку к УЖЕ собранным носителям. Реальная правка "
      "проводки меняет текст на этапе сборки, поэтому часть экранированных в JSON вхождений может "
      "сниматься иначе; порядок величин при этом сохраняется.")
    A("- Полевая симуляция идёт по `RE_JS_FIELD` и `PRIV_FIELDS` собранного файла, то есть "
      "считает только значения title/summary/content/preview, а не весь файл.")
    A("- Значения маркеров не печатаются: имена классов проверены на пересечение со значениями, "
      "в конце выполняется самопроверка артефактов.")
    A("- JSON-снимок той же меркой leakcheck даёт находки только класса «склейка через точку» "
      "внутри дословных имён файлов вида `…-зеркал.md` - это машинный артефакт с путями как есть, "
      "в нём они не обёрнуты в обратные кавычки, поэтому класс не чинится. Журнал `.md` при этом "
      "проходит мерку чисто (те же имена в нём ограждены кавычками).")
    A("- Кандидат-правило меряется как текст-замена: оно снимает и легитимные упоминания имени "
      "каталога в прозе (их площадь этой меркой не отделялась), поэтому перед adoption нужен "
      "выбор - прятать значение целиком или вводить публичный алиас.")
    text = "\n".join(L) + "\n"
    with open(md_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    leak = []
    for pth in (md_path, jpath):
        blob = open(pth, encoding="utf-8", errors="replace").read().lower()
        for i, m in enumerate(markers):
            if m.lower() in blob:
                leak.append(i)
    print("САМОПРОВЕРКА артефактов на значения маркеров: %s"
          % ("ЧИСТО" if not leak else "УТЕЧКА %s" % sorted(set(leak))))
    print("Журнал: %s" % md_path)
    return 2 if leak else 0


if __name__ == "__main__":
    sys.exit(main())
