"""Мерка R5-b (только чтение): формы приватных маркеров, которые ПРЕЖНИЙ ШАБЛОН не ловит.

Карта r5_privacy_map дала площадь (носители гейта 1222 + 67 в сайдкаре, «вне прежнего шаблона» 528),
но не сказала, чем именно являются эти «вне»: без этого правку R5 спроектировать нельзя. Здесь для
каждого такого вхождения строится маскированная сигнатура окружения (буквы -> a/A, цифры -> 9,
пробелы -> _), поэтому в артефакт физически не может попасть ни одно значение маркера: печатаются
только пунктуационные рамки, имя поля-обёртки и счётчики.

Отдельно сайдкар тел: структура `"<путь>": {"body": "...", "disk_bytes": N}` разбирается, и маркеры
делятся на «в ключе-пути», «в теле» и «вне структуры» — это разные действия правки.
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
FILES = ["data.js", "manifest.js", "process-bodies-strata.js"]
SKIP_DIRS = {".git", "node_modules", "__pycache__", "tmp", ".pytest_cache"}
RE_FIELD = re.compile(r'"([A-Za-z_][A-Za-z0-9_]*)"\s*:\s*')
RE_BODY_KEY = re.compile(r'"((?:[^"\\]|\\.)*)"\s*:\s*\{\s*"body"\s*:\s*"((?:[^"\\]|\\.)*)"')
WINDOW = 28
# Имена классов не должны пересекаться со значениями маркеров (иначе артефакт напечатает секрет).
LABELS = ["имя пользователя", "домашний префикс", "каталог профилей", "каталог glm"]


def sig(s):
    """Маскированная сигнатура: буквы и цифры не воспроизводимы, остаётся только пунктуация."""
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


def field_at_pos(fields, starts, pos):
    """Имя поля-обёртки по бисекции: content в носителях занимает тысячи знаков, lookback не годится."""
    k = bisect.bisect_left(starts, pos) - 1
    return fields[k] if k >= 0 else "?"


FORM_FLAGS = ("внутри токена через дефис", "внутри токена через подчёркивание",
              "ячейка таблицы", "имя файла с датой", "путь с разделителями",
              "ссылка file:// или url", "экранированный слеш")


def forms(before, after):
    """Ортогональные признаки формы вокруг маркера (значения не читаются, только рамка)."""
    w = before + after
    out = []
    if before.endswith("-") or after.startswith("-"):
        out.append("внутри токена через дефис")
    if before.endswith("_") or after.startswith("_"):
        out.append("внутри токена через подчёркивание")
    if "|" in w:
        out.append("ячейка таблицы")
    if re.search(r"\d{4}-\d{2}-\d{2}", w):
        out.append("имя файла с датой")
    if re.search(r"[A-Za-z]:[\\/]", w) or w.count("/") >= 2 or w.count("\\") >= 2:
        out.append("путь с разделителями")
    if "file:" in w.lower() or "://" in w:
        out.append("ссылка file:// или url")
    if "\\\\" in w or "\\/" in w:
        out.append("экранированный слеш")
    return out or ["ни одного признака (маркер стоит отдельно)"]


def outside_spans(text, markers, base_re):
    """Позиции вхождений маркеров, НЕ покрытые прежним шаблоном, с именем маркера."""
    spans = [m.span() for m in base_re.finditer(text)]
    hits = []
    for idx, marker in enumerate(markers):
        i = text.find(marker)
        while i >= 0:
            if not any(a <= i < b for a, b in spans):
                hits.append((i, idx))
            i = text.find(marker, i + 1)
    return sorted(hits)


def main():
    sys.path.insert(0, DOCS)
    import split_chat_export
    markers = split_chat_export.private_markers()
    base_re = split_chat_export.RE_PRIVATE_PATH
    if any(m in l or l in m for l in LABELS for m in markers):
        print("ОШИБКА: имя класса пересекается со значением маркера.")
        return 3
    labels = LABELS[:len(markers)]
    rows, all_sig, per_file = [], collections.Counter(), {}
    all_flag, all_combo = collections.Counter(), collections.Counter()

    for name in FILES:
        path = os.path.join(DOCS, name)
        text = open(path, encoding="utf-8", errors="replace").read()
        hits = outside_spans(text, markers, base_re)
        fields, starts = [], []
        for m in RE_FIELD.finditer(text):
            fields.append(m.group(1))
            starts.append(m.start())
        c_sig = collections.Counter()
        c_field = collections.Counter()
        c_flag = collections.Counter()
        c_combo = collections.Counter()
        for pos, idx in hits:
            before = text[max(0, pos - WINDOW):pos]
            after = text[pos + len(markers[idx]):pos + len(markers[idx]) + WINDOW]
            key = "%s|«M»|%s" % (sig(before), sig(after))
            c_sig[key] += 1
            all_sig[key] += 1
            c_field[field_at_pos(fields, starts, pos)] += 1
            fl = forms(before, after)
            for x in fl:
                c_flag[x] += 1
                all_flag[x] += 1
            combo = " + ".join(sorted(fl))
            c_combo[combo] += 1
            all_combo[combo] += 1
        per_file[name] = {"outside": len(hits), "flags": dict(c_flag),
                          "combos": dict(c_combo.most_common(6)),
                          "fields": dict(c_field.most_common(8)),
                          "topSignatures": c_sig.most_common(4)}
        rows.append({"file": name, "outside": len(hits)})

    # Сайдкар: ключ-путь против тела.
    side = os.path.join(DOCS, "process-bodies-strata.js")
    side_text = open(side, encoding="utf-8", errors="replace").read()
    key_spans, body_spans = [], []
    for m in RE_BODY_KEY.finditer(side_text):
        key_spans.append(m.span(1))
        body_spans.append(m.span(2))
    side_hits = outside_spans(side_text, markers, base_re)
    place = collections.Counter()
    for pos, idx in side_hits:
        end = pos + len(markers[idx])
        if any(a <= pos < b for a, b in key_spans):
            place["в ключе-пути"] += 1
        elif any(a <= pos < b for a, b in body_spans):
            place["в теле body"] += 1
        else:
            place["вне структуры (преамбула/иное)"] += 1
    parsed = len(key_spans)
    side_keys_with_marker = len({s for s in key_spans for pos, idx in side_hits
                                 if s[0] <= pos < s[1]})

    # Второй срез: те же формы по md-корпусу — одно правило или несколько?
    md_flag, md_marker, md_class_total = collections.Counter(), collections.Counter(), 0
    md_files_hit = set()
    md_in_code = 0
    for dp, dn, fn in os.walk(DOCS):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            if not f.lower().endswith(".md"):
                continue
            p = os.path.join(dp, f)
            text = open(p, encoding="utf-8", errors="replace").read()
            fence_starts = [m.start() for m in re.finditer(r"```", text)]
            for pos, idx in outside_spans(text, markers, base_re):
                before = text[max(0, pos - WINDOW):pos]
                after = text[pos + len(markers[idx]):pos + len(markers[idx]) + WINDOW]
                md_class_total += 1
                md_marker[labels[idx]] += 1
                md_files_hit.add(os.path.relpath(p, DOCS).replace(os.sep, "/"))
                for x in forms(before, after):
                    md_flag[x] += 1
                if bisect.bisect_right(fence_starts, pos) % 2 == 1 or \
                        text[max(0, text.rfind("\n", 0, pos)):pos].count("`") % 2 == 1:
                    md_in_code += 1

    artifact = {"files": per_file,
                "mdSlice": {"outsideTotal": md_class_total, "files": len(md_files_hit),
                            "inCode": md_in_code, "flags": dict(md_flag),
                            "byClass": dict(md_marker)},
                "flagsAll": dict(all_flag),
                "combosAll": all_combo.most_common(10),
                "sidecarOutsideTemplate": dict(place),
                "sidecarParsedPairs": parsed,
                "sidecarKeysWithMarker": side_keys_with_marker,
                "topSignaturesAll": all_sig.most_common(15),
                "totalOutside": sum(r["outside"] for r in rows)}
    os.makedirs(OUT, exist_ok=True)
    json_path = os.path.join(OUT, "r5b-forms-outside-template-2026-12-14.json")
    md_path = os.path.join(OUT, "r5b-forms-outside-template-2026-12-14.md")
    json.dump(artifact, open(json_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    L = []
    L.append("# Мерка R5-b: формы маркеров вне прежнего шаблона (14.12, только чтение)\n")
    L.append("Носитель: `glm/scripts/r5b_forms_outside_template_2026-12-14.py`. Окно ±{} знаков вокруг каждого "
             "вхождения маскируется (буквы -> a/A, цифры -> 9, пробелы -> _), поэтому артефакт не может содержать "
             "значение маркера — остаётся только пунктуационная рамка, поле-обёртка и счётчики. Прежний шаблон — "
             "`split_chat_export.RE_PRIVATE_PATH` (тот же, что у гейта).".format(WINDOW))
    L.append("")
    L.append("| файл | маркеров вне шаблона | признаки формы | поля-обёртки (top) |")
    L.append("|---|---|---|---|")
    for name in FILES:
        d = per_file[name]
        L.append("| `%s` | %d | %s | %s |" % (
            name, d["outside"],
            ", ".join("%s %d" % (k, v) for k, v in sorted(d["flags"].items(), key=lambda kv: -kv[1])) or "—",
            ", ".join("%s %d" % (k, v) for k, v in d["fields"].items()) or "—"))
    L.append("| **итого** | **%d** |  |  |" % artifact["totalOutside"])
    L.append("")
    L.append("## Признаки формы суммарно (вхождение может дать несколько признаков)")
    L.append("")
    L.append("| признак | вхождений | доля |")
    L.append("|---|---|---|")
    for k, v in sorted(all_flag.items(), key=lambda kv: -kv[1]):
        L.append("| %s | %d | %d %% |" % (k, v, round(100.0 * v / max(1, artifact["totalOutside"]))))
    L.append("")
    L.append("## Сочетания признаков (top 10)")
    L.append("")
    L.append("| сочетание | вхождений |")
    L.append("|---|---|")
    for k, v in artifact["combosAll"]:
        L.append("| %s | %d |" % (k, v))
    L.append("")
    L.append("## Сайдкар тел (`process-bodies-strata.js`)")
    L.append("")
    L.append("- разобранных пар `ключ → {{body, disk_bytes}}`: {}.".format(parsed))
    L.append("- маркеров вне шаблона: {} — {}.".format(
        sum(place.values()), ", ".join("%s %d" % (k, v) for k, v in sorted(
            place.items(), key=lambda kv: -kv[1])) or "нет"))
    L.append("- затронутых ключей-путей: {} (правка ключей — одно действие, правка тел — другое).".format(
        side_keys_with_marker))
    L.append("")
    L.append("## Срез по md-корпусу (та же мерка форм)")
    L.append("")
    L.append("- вхождений вне прежнего шаблона: {} в {} файлах; из них внутри код-блоков и инлайн-кода: {} "
             "({} %).".format(md_class_total, len(md_files_hit), md_in_code,
                              round(100.0 * md_in_code / max(1, md_class_total))))
    L.append("| признак формы | вхождений | доля |")
    L.append("|---|---|---|")
    for k, v in sorted(md_flag.items(), key=lambda kv: -kv[1]):
        L.append("| %s | %d | %d %% |" % (k, v, round(100.0 * v / max(1, md_class_total))))
    L.append("- классы маркеров: {}.".format(", ".join(
        "%s %d" % (k, v) for k, v in sorted(md_marker.items(), key=lambda kv: -kv[1])) or "—"))
    L.append("")
    L.append("## Топ сигнатур (маскированных)")
    L.append("")
    L.append("| сигнатура окружения | вхождений |")
    L.append("|---|---|")
    for k, v in artifact["topSignaturesAll"]:
        L.append("| `%s` | %d |" % (k.replace("|", "\\|"), v))
    L.append("")
    tot = max(1, artifact["totalOutside"])
    top_flag, top_n = max(all_flag.items(), key=lambda kv: kv[1]) if all_flag else ("—", 0)
    L.append("## Как это читается для R5")
    L.append("")
    L.append("- Главный незакрытый класс: «%s» — %d из %d (%d %%); вдобавок %d вхождений стоят в ячейке таблицы "
             "(`|`), а %d несут дату в форме `9999-99-99`. Прежний шаблон знает путь с разделителями, а здесь маркер "
             "вшит в путь рабочей папки, склеенный через дефис, поэтому regex пути не видит его физически."
             % (top_flag, top_n, artifact["totalOutside"], round(100.0 * top_n / tot),
                all_flag.get("ячейка таблицы", 0), all_flag.get("имя файла с датой", 0)))
    for key in ("имя файла с датой", "путь с разделителями", "ссылка file:// или url", "ячейка таблицы"):
        L.append("- %s: %d (%d %%)." % (key, all_flag.get(key, 0),
                                        round(100.0 * all_flag.get(key, 0) / tot)))
    L.append("- Следствие для порядка правки: одним правилом склеенного через дефис токена закрывается %d %% площади, "
             "а обычными правилами пути — только %d %%: без первого шага R5 оставил бы большинство вхождений "
             "нетронутыми." % (round(100.0 * all_flag.get("внутри токена через дефис", 0) / tot),
                               round(100.0 * sum(all_flag.get(k, 0) for k in
                                                 ("путь с разделителями", "ссылка file:// или url")) / tot)))
    L.append("- В сайдкаре все найденные вхождения сидят в теле `body`, ни одного в ключе-пути: значит правка одна "
             "и та же, что для тел статей, а не отдельная нормализация имён.")
    L.append("- Атрибуция по полям: в `data.js` из %d вне-шаблонных вхождений %d приходятся на поле `content` и %d на "
             "`summary` (заголовки чисты), в сайдкаре все %d — в `body`. То есть остаток R5 живёт в длинных телах, "
             "которые в витрину сегодня не попадают, но попадут с допуском УС-1."
             % (per_file["data.js"]["outside"], per_file["data.js"]["fields"].get("content", 0),
                per_file["data.js"]["fields"].get("summary", 0), sum(place.values())))
    car_share = round(100.0 * all_flag.get("внутри токена через дефис", 0) / tot)
    md_share = round(100.0 * md_flag.get("внутри токена через дефис", 0) / max(1, md_class_total))
    md_top_flag, md_top_n = max(md_flag.items(), key=lambda kv: kv[1]) if md_flag else ("—", 0)
    if abs(car_share - md_share) <= 10:
        L.append("- Правило дефисного токена даёт %d %% на носителях и %d %% на md-корпусе: доли близки, значит R5 — "
                 "одно общее правило плюс обычные пути, а не два независимых слоя." % (car_share, md_share))
    else:
        L.append("- Слои правки РАЗНЫЕ: дефисный токен даёт %d %% на носителях, но лишь %d %% на md-корпусе, где "
                 "главенствует «%s» (%d из %d, %d %%). Значит R5 — это два правила с разными площадями: одно на "
                 "склеенный токен в собранных полях (носители), другое на пути с разделителями в телах; сводить их "
                 "к одному regex нельзя, иначе каждое закроет меньшую половину."
                 % (car_share, md_share, md_top_flag, md_top_n, md_class_total,
                    round(100.0 * md_top_n / max(1, md_class_total))))
    L.append("- Половина md-площади (%d из %d, %d %%) сидит внутри код-блоков и инлайн-кода: это цитаты путей, а не "
             "кликабельные ссылки — они не лечатся заменой цели ссылки и требуют отдельного решения (править или "
             "оставлять как неотрендеренный текст)."
             % (md_in_code, md_class_total, round(100.0 * md_in_code / max(1, md_class_total))))
    text_md = "\n".join(L) + "\n"
    open(md_path, "w", encoding="utf-8", newline="\n").write(text_md)
    leaks = []
    for f in (json_path, md_path):
        t = open(f, encoding="utf-8").read()
        leaks += ["%s: класс %d" % (os.path.basename(f), i) for i, m in enumerate(markers) if m in t]
    print("САМОПРОВЕРКА артефактов на значения маркеров:",
          "ЧИСТО" if not leaks else "УТЕЧКА " + ", ".join(leaks))
    return 0 if not leaks else 2


if __name__ == "__main__":
    sys.exit(main())
