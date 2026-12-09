r"""Находка 92 доведена до случая репетиции: приёмка различает «запуска не было» и «зонд унёс носитель».

Само поведение добавлено в `gta4_acceptance.py` (displaced_log_note) и в зонд (give_back), но
репетиция `gta4_post_rehearsal.py` его не разыгрывала: без случая «корня нет, свидетель в сеансе»
печать могла снова разъехаться с кодом незамеченной. Случай зеркальный: имя носителя с `reshade`
в нижнем регистре обязано попасть в печать, а чужой `gta4_live_AdvancedHookInit.log` - не попасть,
и отсутствующий лог не имеет права покрывать шаг 7.1.
"""
import hashlib
import os
import sys

BS = chr(92)
T = r"E:" + BS + "eXample" + BS + "Documents" + BS + "Source" + BS + "Github" + BS \
    + "_work_with_llm" + BS + "glm" + BS + "scripts" + BS + "gta4_post_rehearsal.py"
NL = chr(10)

NEW_CASE = (
    'def case_displaced_probe():' + NL +
    '    """Находка 92: зонд унёс лог живого прогона из корня в сеанс. Приёмка обязана назвать' + NL +
    '    перекладывание, а не отсутствие запуска, и не покрыть гейт отсутствующим носителем.' + NL +
    '    Зеркальность внутри одного случая: имя с reshade в нижнем регистре попадает в печать,' + NL +
    '    а чужой gta4_live_AdvancedHookInit.log - нет."""' + NL +
    '    leftovers = {"asilog.txt": (asi_text("00000000"), OLD)}' + NL +
    '    stage = snap_of(leftovers)' + NL +
    '    build("displaced", dict(leftovers), stage)' + NL +
    '    put(a.SES, "reshade_log_moved_1796160404.log", reshade_text().encode("cp1251", "replace"),' + NL +
    '        NEW)' + NL +
    '    put(a.SES, "gta4_live_AdvancedHookInit.log", hook_text().encode("cp1251", "replace"), NEW)' + NL +
    '    return dict(expect=["НЕТ ФАЙЛА -> игра с ReShade ещё не запускалась",' + NL +
    '                        "носитель переложен мерой: reshade_log_moved_1796160404.log"],' + NL +
    '                forbid=["носитель переложен мерой: gta4_live_AdvancedHookInit.log",' + NL +
    '                        "шаг 7.1 закрыт", "ReShade version"])' + NL +
    NL +
    NL +
    'def case_old_and_probe():'
)

OLD_STR = (
    '    return dict(expect=["страховка 12:42", "НЕТ ФАЙЛА -> игра с ReShade ещё не запускалась",' + NL +
    '                        "НЕТ ФАЙЛА"],' + NL +
    '                forbid=["появился этим прогоном"])'
)
NEW_STR = (
    '    # "носитель переложен мерой" запрещён: каталог сеанса в этом случае пуст, печатать' + NL +
    '    # нечего, и выдуманное подтверждение запуска здесь было бы тем же fail-open (находка 92).' + NL +
    '    return dict(expect=["страховка 12:42", "НЕТ ФАЙЛА -> игра с ReShade ещё не запускалась",' + NL +
    '                        "НЕТ ФАЙЛА"],' + NL +
    '                forbid=["появился этим прогоном", "носитель переложен мерой"])'
)

OLD_CASES = '         ("ReShade.log возвращён при свежем mtime", case_reshade_restored),' + NL
NEW_CASES = OLD_CASES + '         ("зонд унёс носитель из корня в сеанс", case_displaced_probe),' + NL

OLD_HEAD = '    print("Репетиция --post: шесть состояний каталога (боевая (2) только читается)")'
NEW_HEAD = '    print("Репетиция --post: семь состояний каталога (боевая (2) только читается)")'

PAIRS = [
    (T, 'def case_old_and_probe():', NEW_CASE, 'def case_displaced_probe():'),
    (T, OLD_STR, NEW_STR, '"носитель переложен мерой"])'),
    (T, OLD_CASES, NEW_CASES, 'case_displaced_probe),'),
    (T, OLD_HEAD, NEW_HEAD, 'семь состояний каталога'),
]


def md5(path):
    with open(path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()[:12]


def main():
    if not os.path.isfile(T):
        raise SystemExit("носителя нет: " + T)
    before = md5(T)
    with open(T, encoding="utf-8", newline="") as f:
        raw = f.read()
    crlf = chr(13) + NL in raw
    work = raw.replace(chr(13) + NL, NL) if crlf else raw
    touched = 0
    blocked = 0
    for _p, old, new, marker in PAIRS:
        if marker in work:
            print("  пропущено (уже внесено): " + marker[:44])
            continue
        n = work.count(old)
        if n != 1:
            blocked += 1
            print("  ОТКАЗ: якорь встречается %d раз (ожидался 1) <- %s" % (n, marker[:44]))
            continue
        out = work.replace(old, new)
        if out.count(marker) != 1:
            blocked += 1
            print("  ОТКАЗ: маркеров после вставки %d <- %s" % (out.count(marker), marker[:44]))
            continue
        long_lines = [ln for ln in new.split(NL) if len(ln) > 112 and ln not in old.split(NL)]
        if long_lines:
            blocked += 1
            print("  ОТКАЗ: строки шире 112 -> %s" % [len(ln) for ln in long_lines[:4]])
            continue
        work = out
        touched += 1
        print("  внесено: " + marker[:50])
    if touched:
        data = work.replace(NL, chr(13) + NL).encode("utf-8") if crlf else work.encode("utf-8")
        data.decode("utf-8")
        with open(T, "wb") as f:
            f.write(data)
    print("правок применено: %d из %d, заблокировано: %d" % (touched, len(PAIRS), blocked))
    print("  md5 %s -> %s" % (before, md5(T)))
    print("  размер: %d -> %d Б" % (len(raw.encode("utf-8")), os.path.getsize(T)))
    return 1 if blocked else 0


if __name__ == "__main__":
    sys.exit(main())
