r"""Числа носителей после находок 93-95: репетиция 6/6 -> 7/7, мера ссылок чинит глубину.

Носители для находок 90-92 записаны в 01:05, а в 01:07 репетиция выросла до семи случаев и мера
ссылок переехала в scripts/ с исправленной глубиной обхода. Оставить в отчёте и индексе «6/6» -
это ровно находка 84 (носитель отстаёт от кода), поэтому цифры правятся в тех же блоках, где были
написаны, а в план добавляется отдельное supplement-подтверждение.
"""
import hashlib
import os
import sys

BS = chr(92)
GLM = r"E:" + BS + "eXample" + BS + "Documents" + BS + "Source" + BS + "Github" + BS + "_work_with_llm" + BS + "glm"
SES = os.path.join(GLM, "2026-12-01_session")
MEM = r"C:" + BS + "Users" + BS + "eXample" + BS + ".qoder" + BS + "projects" + BS \
      + "C--Users-eXample-Documents-Qoder-2026-12-01-b90b2011" + BS + "memory"
NOTE = os.path.join(MEM, "project-gta4-unified-build.md")
IDX = os.path.join(MEM, "MEMORY.md")
PLAN = r"C:" + BS + "Users" + BS + "eXample" + BS + ".qoder" + BS + "plans" + BS + "distant-fjord-shrew.md"
REPORT = os.path.join(SES, "gta4_unified_build.md")
NL = chr(10)

NOTE_OLD = "утром: сначала `gta4_acceptance.py --post`, потом любые зонды."
NOTE_NEW = NOTE_OLD + NL + NL + (
    "Находки 93-95 тем же часом (01:07): переиспользуемая мера `gta4_doc_refs.py` лежала в каталоге"
    + NL +
    "сеанса, хотя документ вызывал её из скриптов, - перенесена в `scripts\\` без дубликата (4 312 Б,"
    + NL +
    "md5 `e0c8b0716262`). Там же вскрылся её собственный дефект: `locate()` обходил только уровень 1,"
    + NL +
    "поэтому пресеты из `reshade-shaders\\Presets\\` (уровень 2) попадали в «файла нет ни в scripts, ни"
    + NL +
    "в сеансе, ни в игре» рядом с настоящими поломками. После обхода уровней 1-2 самопроверка даёт"
    + NL +
    "8 форм / 0 расхождений, а счётчики сломанных ссылок упали с 23 до 11 по отчёту и с 26 до 17 по"
    + NL +
    "плану; остаток - системные dll, фикстуры, сокращения прозы (`FusionFix.cfg` вместо"
    + NL +
    "`GTAIV.EFLC.FusionFix.cfg`) и цитаты ложных утверждений, то есть граница меры, а не поломка."
    + NL +
    "Печатная шапка меры теперь произносит границу обхода, чтобы «НЕТ НИГДЕ» не читался как"
    + NL +
    "уверенное утверждение. Третья правка: репетиция `--post` получила седьмой случай"
    + NL +
    "«зонд унёс носитель из корня в сеанс» (зеркальный контроль регистра: `reshade_log_moved_*`"
    + NL +
    "печатается, `gta4_live_AdvancedHookInit.log` - нет), и случай возврата страховки запрещает печать"
    + NL +
    "«носитель переложен» при пустом сеансе; репетиция ПРОЙДЕНА 7/7, расхождений боевого дерева 0.")

REPORT_R1_OLD = (r"`gta4_post_rehearsal.py` - репетиция ПРОЙДЕНА, 6/6 случаев, расхождений" + NL
                 + r"боевого дерева 0 (`w_post_rehearsal_92b.txt`)")
REPORT_R1_NEW = (r"`gta4_post_rehearsal.py` - репетиция ПРОЙДЕНА, 7/7 случаев, расхождений" + NL
                 + r"боевого дерева 0 (`w_displaced_case_95.txt`: седьмой случай - находка 95," + NL
                 + r"«зонд унёс носитель из корня в сеанс»)")
REPORT_R2_OLD = r"(FPS - требует живого запуска). Скрипты:"
REPORT_R2_NEW = (r"(FPS - требует живого запуска). Мера ссылок после правки глубины (находка 94):" + NL
                 + r"`gta4_doc_refs.py --selftest` 8 форм / 0, сломанных ссылок - отчёт 11, план 17;" + NL
                 + r"остаток это граница обхода и сокращения прозы, а не поломка носителя. Скрипты:")
REPORT_R3_OLD = (r"`gta4_d3d9_probe.py` 14 793 Б md5 `159192adce93`, `gta4_post_rehearsal.py` 11 729 Б" + NL
                 + r"md5 `89deb8852f01`. Порядок утром: сначала `--post`, потом любые зонды.")
REPORT_R3_NEW = (r"`gta4_d3d9_probe.py` 14 793 Б md5 `159192adce93`, `gta4_post_rehearsal.py` 13 474 Б" + NL
                 + r"md5 `841ccb7dc686`, `gta4_doc_refs.py` 5 357 Б md5 `117d4121bf2a`" + NL
                 + r"(перенесён в `scripts\` - находка 93). Порядок утром: сначала `--post`, потом" + NL
                 + r"любые зонды.")

IDX_OLD = "`gta4_post_rehearsal.py` 6/6 случаев"
IDX_NEW = "`gta4_post_rehearsal.py` 7/7 случаев (находка 95: случай «зонд унёс носитель»)"

PLAN_OLD = "Порядок утром: `--post` до любых зондов."
PLAN_NEW = PLAN_OLD + NL + NL + r"""## Пятьдесят четвёртое дополнение: перенос меры, глубина обхода и седьмой случай (находки 93-95)

### Что найдено: цифра в носитителе устаревает в том же часе, когда написана носитель

Три правки после находок 90-92, каждая со своим контролем:

- **93** - переиспользуемая мера `gta4_doc_refs.py` лежала в каталоге сеанса, хотя вызывалась из
  каталога скриптов: `python gta4_doc_refs.py` из `scripts\` давал «No such file». Перенесена в
  `scripts\` без дубликата (4 312 Б, md5 `e0c8b0716262` совпал до и после переноса).
- **94** - `locate()` меры обходил только уровень 1 (`GAME/*/name`), поэтому существующие
  `CompleteRT_Screenshot.ini` (1 147 Б) и `iMMERSE_D3D9_Safe.ini` (1 423 Б) из
  `reshade-shaders\Presets\` попадали в «файла нет нигде». После обхода уровней 1-2 самопроверка -
  8 форм / 0 расхождений, счётчики сломанных ссылок: отчёт 23 -> 11, план 26 -> 17. Остаток -
  системные dll, фикстуры, сокращения прозы (`FusionFix.cfg` вместо `GTAIV.EFLC.FusionFix.cfg`) и
  цитаты ложных утверждений вроде `gta4_tree_alpha_verdict.py`: это граница меры, и она теперь
  печатается в шапке вывода, чтобы «НЕТ НИГДЕ» не читался как утверждение о диске.
- **95** - репетиция `--post` получила седьмой случай «зонд унёс носитель из корня в сеанс»:
  фикстура кладёт в подставной сеанс и `reshade_log_moved_1796160404.log`, и
  `gta4_live_AdvancedHookInit.log`, поэтому один случай меряет обе половины фильтра - печатается
  только нижнерегистровое `reshade`. Случай возврата страховки запрещает печать «носитель переложен»
  при пустом сеансе, иначе выдуманное подтверждение запуска вернулось бы тем же fail-open.

Итог прогонов: `gta4_post_rehearsal.py` - ПРОЙДЕНА 7/7 случаев, расхождений боевого дерева 0;
`gta4_acceptance.py --selftest` rc=0; `gta4_doc_refs.py --selftest` 8 форм / 0;
`gta4_plan_audit.py` - PASS 14 из 15 (открыт шаг 7.2). Скрипты: `gta4_post_rehearsal.py` 13 474 Б
md5 `841ccb7dc686`, `gta4_doc_refs.py` 5 357 Б md5 `117d4121bf2a`."""

PAIRS = [
    (NOTE, NOTE_OLD, NOTE_NEW, "Находки 93-95 тем же часом"),
    (REPORT, REPORT_R1_OLD, REPORT_R1_NEW, "7/7 случаев"),
    (REPORT, REPORT_R2_OLD, REPORT_R2_NEW, "находка 94"),
    (REPORT, REPORT_R3_OLD, REPORT_R3_NEW, "841ccb7dc686"),
    (IDX, IDX_OLD, IDX_NEW, "7/7 случаев (находка 95"),
    (PLAN, PLAN_OLD, PLAN_NEW, "## Пятьдесят четвёртое дополнение"),
]


def md5(path):
    with open(path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()[:12]


def main():
    for path in sorted({p for p, _, _, _ in PAIRS}):
        if not os.path.isfile(path):
            raise SystemExit("носителя нет: " + path)
    before = {p: md5(p) for p, _, _, _ in PAIRS}
    touched = 0
    blocked = 0
    for path, old, new, marker in PAIRS:
        with open(path, encoding="utf-8", newline="") as f:
            raw = f.read()
        crlf = chr(13) + NL in raw
        work = raw.replace(chr(13) + NL, NL) if crlf else raw
        if marker in work:
            print("  пропущено (уже внесено): " + os.path.basename(path) + " <- " + marker[:30])
            continue
        n = work.count(old)
        if n != 1:
            blocked += 1
            print("  ОТКАЗ: " + os.path.basename(path) + ": якорь встречается %d раз <- %s"
                  % (n, marker[:30]))
            print("        первые 60 символов якоря: " + old[:60].replace(NL, "<NL>"))
            continue
        out = work.replace(old, new)
        if out.count(marker) != 1:
            blocked += 1
            print("  ОТКАЗ: " + os.path.basename(path) + ": маркеров %d <- %s"
                  % (out.count(marker), marker[:30]))
            continue
        long_lines = [ln for ln in new.split(NL) if len(ln) > 112 and ln not in old.split(NL)]
        if long_lines:
            blocked += 1
            print("  ОТКАЗ: " + os.path.basename(path) + ": строки шире 112 -> %s"
                  % [len(ln) for ln in long_lines[:4]])
            continue
        data = out.replace(NL, chr(13) + NL).encode("utf-8") if crlf else out.encode("utf-8")
        data.decode("utf-8")
        with open(path, "wb") as f:
            f.write(data)
        print("  " + os.path.basename(path) + ": %d -> %d Б" % (len(raw.encode("utf-8")), len(data)))
        touched += 1
    print("правок применено: %d из %d, заблокировано: %d" % (touched, len(PAIRS), blocked))
    for path in sorted({p for p, _, _, _ in PAIRS}):
        tag = "без изменений" if md5(path) == before[path] else "изменён"
        print("  md5 " + tag + ": " + os.path.basename(path) + " " + md5(path))
    return 1 if blocked else 0


if __name__ == "__main__":
    sys.exit(main())
