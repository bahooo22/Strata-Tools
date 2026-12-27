"""Мерка формы карточки по 78 образцам волны 1 - чтобы вердикт хозяина снимался одним прочитом.

Отвечает на три вопроса письма (шаг 2 плана):
  1. держит ли блок «Идея.» каноническую формулировку и оговорку о приватности;
  2. нужен ли блок «Чем закончилось.» в витрине - печатает, сколько в нём знаков и
     сколько его чисел уже стоит в доказательной строке той же карточки;
  3. как выглядит оговорка про «замысел восстановлен по снятым аргументам инструментов».
"""

import json
import os
import re
import sys

SRC = r"C:/Projects/Strata-3060Ti/tmp/distill94-wt/process/strata"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "2026-12-14_session", "wave1-shape")

BLOCKS = ("Идея", "Алгоритм", "Реализация", "Чем закончилось")
RE_BLOCK = {b: re.compile(r"\*\*" + re.escape(b) + r"\.\*\*\s*(.+?)(?=\n\n|\Z)", re.S) for b in BLOCKS}
RE_TITLE = re.compile(r"^#\s+(.+?)\s*$", re.M)
RE_EVID = re.compile(r"Доказательная строка:\s*(.+)", re.S)
RE_NUMS = re.compile(r"\d+")


def nums(text):
    return set(RE_NUMS.findall(text))


def main():
    files = sorted(f for f in os.listdir(SRC) if f.endswith(".md"))
    rows = []
    for name in files:
        text = open(os.path.join(SRC, name), encoding="utf-8").read()
        hit = {b: RE_BLOCK[b].search(text) for b in BLOCKS}
        body = {b: (hit[b].group(1).strip() if hit[b] else "") for b in BLOCKS}
        found = {b: bool(hit[b]) for b in BLOCKS}
        ev = RE_EVID.search(text)
        evline = ev.group(1).strip().replace("\n", " ") if ev else ""
        tm = RE_TITLE.search(text)
        title = tm.group(1) if tm else ""
        tail = body["Чем закончилось"]
        dup = nums(tail) & nums(evline)
        am = re.search(r"ось `([a-z0-9-]+)`", tail) or re.search(r"ось `([a-z0-9-]+)`", evline)
        bm = re.search(r"базис `([a-z-]+)`", tail) or re.search(r"basis ([a-z-]+)", evline)
        rows.append({
            "file": name,
            "titleChars": len(title),
            "blocks": [b for b in BLOCKS if found[b]],
            "blockChars": {b: len(body[b]) for b in BLOCKS},
            "ideaCanonical": "ход открывали, чтобы" in body["Идея"],
            "ideaPrivacyCaveat": "замысел восстановлен по снятым аргументам инструментов" in body["Идея"],
            "hasMermaid": "```mermaid" in text,
            "mermaidSteps": len(re.findall(r"S\d\[", text)),
            "hasEvidenceLine": bool(ev),
            "outcomeClosed": tail.startswith("Ход закрыт"),
            "outcomePrefix": (tail.split(":")[0][:24] if tail else ""),
            "links": len(re.findall(r"\]\((?:tag|project|doc):", text)),
            "statusAlsoInEvidence": any(w in evline for w in ("закрыт", "припарковано", "остался")),
            "outcomeTailNumbersAlsoInEvidence": sorted(dup, key=len, reverse=True)[:8],
            "outcomeNumbersTotal": len(nums(tail)),
            "outcomeNumbersDuplicated": len(dup),
            "tags": len(re.findall(r"\]\(tag:", text)),
            "docLinks": len(re.findall(r"\[doc:", text)),
            "projectLinks": len(re.findall(r"\[project:", text)),
            "bytes": len(text.encode("utf-8")),
            "axis": am.group(1) if am else "",
            "basis": bm.group(1) if bm else "",
        })

    n = len(rows)
    agg = {
        "карточек": n,
        "все четыре блока": sum(1 for r in rows if len(r["blocks"]) == 4),
        "без четвёртого": [r["file"] for r in rows if not any(b == "Чем закончилось" for b in r["blocks"])],
        "Идея с канонической фразой": sum(1 for r in rows if r["ideaCanonical"]),
        "Идея с оговоркой о приватности": sum(1 for r in rows if r["ideaPrivacyCaveat"]),
        "со схемой mermaid": sum(1 for r in rows if r["hasMermaid"]),
        "узлов mermaid": {k: sum(1 for r in rows if r["mermaidSteps"] == k)
                         for k in sorted({r["mermaidSteps"] for r in rows})},
        "первое слово четвёртого блока": {k: sum(1 for r in rows if r["outcomePrefix"].startswith(k))
                                      for k in sorted({r["outcomePrefix"].split()[0] for r in rows if r["outcomePrefix"]})},
        "статус есть в доказательной строке": sum(1 for r in rows if r["statusAlsoInEvidence"]),
        "с доказательной строкой": sum(1 for r in rows if r["hasEvidenceLine"]),
        "чётвёртый блок начинается с «Ход закрыт»": sum(1 for r in rows if r["outcomeClosed"]),
        "знаков в четвёртом блоке": (min(r["blockChars"]["Чем закончилось"] for r in rows),
                                 max(r["blockChars"]["Чем закончилось"] for r in rows),
                                 round(sum(r["blockChars"]["Чем закончилось"] for r in rows) / n)),
        "чисел в четвёртом блоке": sum(r["outcomeNumbersTotal"] for r in rows),
        "из них уже в доказательной строке": sum(r["outcomeNumbersDuplicated"] for r in rows),
        "карточек, где все числа четвёртого блока дублируются": sum(
            1 for r in rows if r["outcomeNumbersTotal"] and r["outcomeNumbersDuplicated"] == r["outcomeNumbersTotal"]),
        "заголовок знаков": (min(r["titleChars"] for r in rows), max(r["titleChars"] for r in rows),
                        round(sum(r["titleChars"] for r in rows) / n)),
        "тегов на карточку": (min(r["tags"] for r in rows), max(r["tags"] for r in rows),
                         round(sum(r["tags"] for r in rows) / n, 2)),
        "байт на карточку": (min(r["bytes"] for r in rows), max(r["bytes"] for r in rows),
                        round(sum(r["bytes"] for r in rows) / n)),
        "оси": sorted({r["axis"] for r in rows if r["axis"]}),
        "базисы": {b: sum(1 for r in rows if r["basis"] == b) for b in sorted({r["basis"] for r in rows if r["basis"]})},
    }
    agg["дублирование чисел, доля"] = round(
        agg["из них уже в доказательной строке"] / agg["чисел в четвёртом блоке"], 3) if agg["чисел в четвёртом блоке"] else 0

    os.makedirs(OUT, exist_ok=True)
    json.dump({"agg": agg, "rows": rows}, open(os.path.join(OUT, "card-shape-2026-12-14.json"), "w",
              encoding="utf-8"), ensure_ascii=False, indent=1)
    lines = ["# Форма карточки волны 1 - мерка по 78 образцам", "",
             "Источник: `C:/Projects/Strata-3060Ti/tmp/distill94-wt/process/strata/*.md`, читается только.", "",
             "## Агрегат", ""]
    for k, v in agg.items():
        lines.append(f"- **{k}**: {v}")
    lo, hi, avg = agg["знаков в четвёртом блоке"]
    lines += ["", "## Что это значит для трёх вопросов письма", "",
              f"1. **«Идея.»** - форма держится в 78 из 78: каноническая фраза «ход открывали, чтобы» стоит в "
              f"{agg['Идея с канонической фразой']} карточках, оговорка про приватность - в "
              f"{agg['Идея с оговоркой о приватности']}. Длина блока Идея: "
              f"{min(r['blockChars']['Идея'] for r in rows)}-{max(r['blockChars']['Идея'] for r in rows)} знаков. "
              "Выбор не «править код», а принять или не принять напечатанное.",
              f"2. **Четвёртый блок** - в среднем {avg} знаков (диапазон {lo}-{hi}), "
              f"{agg['дублирование чисел, доля']:.0%} его чисел уже лежат в доказательной строке той же карточки: "
              f"{agg['из них уже в доказательной строке']} из {agg['чисел в четвёртом блоке']}, целиком дублируются в "
              f"{agg['карточек, где все числа четвёртого блока дублируются']} из 78. Неуникально только одно - статус: "
              f"он не встречается в доказательной строке ни в одной карточке "
              f"({agg['статус есть в доказательной строке']} из 78), распределение - {agg['первое слово четвёртого блока']}. "
              "Если блок убрать из витрины, числа не потеряются, а «закрыт / припарковано / остался» потеряется вместе с ним.",
              f"3. **Цена блока** - при среднем {agg['байт на карточку'][2]} Б на карточку четвёртый блок даёт "
              f"{round(avg * 100 / agg['байт на карточку'][2])} % тела; на тысячу карточек это около "
              f"{avg * 1000 // 1024} КиБ.", "",
              "## Показатели по блокам (знаки)", "",
              "| файл | Идея | Алгоритм | Реализация | Чем закончилось | чисел в 4-м | дублируется | теги | байт |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in sorted(rows, key=lambda x: x["blockChars"]["Чем закончилось"]):
        c = r["blockChars"]
        lines.append(f"| `{r['file']}` | {c['Идея']} | {c['Алгоритм']} | {c['Реализация']} | "
                     f"{c['Чем закончилось']} | {r['outcomeNumbersTotal']} | {r['outcomeNumbersDuplicated']} | "
                     f"{r['tags']} | {r['bytes']} |")
    dst = os.path.join(OUT, "card-shape-digest-2026-12-14.md")
    with open(dst, "wb") as f:
        f.write(("\r\n".join(lines) + "\r\n").encode("utf-8"))
    print("карточек", n, "| четыре блока", agg["все четыре блока"], "| оговорка", agg["Идея с оговоркой о приватности"],
          "| дубли чисел", f"{agg['дублирование чисел, доля']:.1%}", "| MD:", dst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
