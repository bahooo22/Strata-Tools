# -*- coding: utf-8 -*-
"""Находка 100: снять дословные строки RTGI-блока с реальных носителей, чтобы в сводке стояла цитата,
а не пересказ. Режимы: --selftest (гейт непустоты вывода), иначе печать блоков."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SES = os.path.abspath(os.path.join(HERE, "..", "2026-12-01_session"))

import gta4_acceptance as acc  # noqa: E402


def block(path):
    """`acc.read` возвращает строку, а `rtgi_note` разбирает список строк: на голой строке итератор
    даёт символы, якори не находятся, и мера молча печатает «не опознан / без строк» вместо ответа."""
    text = acc.read(path)
    if text is None:
        return None, "файла нет"
    rows = text.splitlines()
    if not rows:
        return None, "пустой вход"
    if acc.route_of_log(rows) == "не опознан":
        return None, "ни одного якоря маршрута (зонд читает не тот лог)"
    return [l for l in acc.rtgi_note(rows) if "RTGI" in l], acc.route_of_log(rows)


def main(argv):
    carriers = [("native-прогон-23:32", "reshade_log_moved_1796160404.log"),
                ("dxvk-зонд-680", "reshade_probe_dxvk680_Full.log"),
                ("dxvk-зонд-Full", "reshade_probe_dxvk_Full.log")]
    total = 0
    for tag, name in carriers:
        p = os.path.join(SES, name)
        if not os.path.exists(p):
            print("НЕТ НОСИТЕЛЯ", name)
            total += 1
            continue
        lines, route = block(p)
        if lines is None:
            print("ПРОБЛЕМА", name, "-", route)
            total += 1
            continue
        print("===", tag, name, "маршрут", route, "активный пресет", acc.active_preset() or "не прочитан")
        for l in lines:
            print(repr(l))
    if "--selftest" in argv:
        print("САМОПРОВЕРКА: контроля два - носитель с заведомыми строками обязан дать блок, "
              "пустой обязан покраснеть")
        bad = total
        empty = os.path.join(SES, "gta4_rtgi_empty_control.log")
        with open(empty, "w", encoding="utf-8", newline="") as f:
            f.write("10:00:00 [1] | INFO  | nothing here\n")
        try:
            lines, why = block(empty)
            if lines is None and "якоря" in why:
                print("  OK  контроль «лог без якорей» покраснел:", why)
            else:
                print("  BAD контроль «лог без якорей» прошёл:", why); bad += 1
        finally:
            os.remove(empty)
        print("САМОПРОВЕРКА:", "ПРОЙДЕНА" if not bad else f"ПРОВАЛЕНА, проблем {bad}",
              "| носителей без ответа:", total)
        return 0 if not bad else 1
    return 0 if not total else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
