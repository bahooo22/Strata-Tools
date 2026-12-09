# -*- coding: utf-8 -*-
"""Правка 2 к L1/L2: самоподпись определяется по носителю, а не по побайтовому равенству
(внешний скан законно печатает те же строки), плюс разрешатель леджера-источника и три
канарейки selftest."""
import hashlib
import pathlib
import sys

P = pathlib.Path('C:/Projects/Strata-3060Ti/docs/distill_jsonl.py')
src = P.read_text(encoding='utf-8')
n0 = len(src.split('\n'))
b0 = hashlib.sha256(src.encode('utf-8')).hexdigest()[:12]

# 1) самоподпись = идентичность носителя (путь/hardlink), а не равенство содержимого
OLD1 = '''    self_signed = False
    if hashes_path and os.path.isfile(hashes_path):
        self_signed = (os.path.abspath(scanned_path) == os.path.abspath(hashes_path)
                       or _samefile(scanned_path, hashes_path)
                       or sha256_file(hashes_path) == sha)'''
NEW1 = '''    self_signed = False
    if hashes_path and os.path.isfile(hashes_path):
        # Равенство содержимого признаком не является: внешний скан законно печатает те же
        # пары `sha  путь`. Самоподписана только отметка, лежащая на том же носителе.
        self_signed = (os.path.abspath(scanned_path) == os.path.abspath(hashes_path)
                       or _samefile(scanned_path, hashes_path))'''

OLD2 = '''    if _samefile(a.scanned, a.hashes_in) or sha256_file(a.scanned) == sha256_file(a.hashes_in):
        print("ОТКАЗ: отметка скана и список прогона - один носитель (%s): верификатор сверял "
              "бы файл с самим собой. Нужна отдельная отметка внешнего скана." % a.scanned)
        return 1'''
NEW2 = '''    if _samefile(a.scanned, a.hashes_in) or os.path.abspath(a.scanned) == os.path.abspath(a.hashes_in):
        print("ОТКАЗ: отметка скана и список прогона - один носитель (%s): верификатор сверял "
              "бы файл с самим собой. Нужна отдельная отметка внешнего скана." % a.scanned)
        return 1'''

# 2) разрешатель леджера-источника
OLD3 = '''def cmd_verify_scan(a):'''
NEW3 = '''def ledger_source(ledger_in):
    """Леджер-источник для --adopt: явный --ledger-in, иначе константа модуля.

    Возвращает (путь, причина_отказа). Отсутствующий файл - отдельная причина, а не
    «пустой леджер»: молчаливый старт с нуля терял бы строки уже принятых волн.
    """
    src = ledger_in or LEDGER
    if not os.path.isfile(src):
        return src, "леджер-источник не найден"
    return src, None


def cmd_verify_scan(a):'''

OLD4 = '''        ledger_src = a.ledger_in or LEDGER
        if not os.path.isfile(ledger_src):
            print("ОТКАЗ: леджер-источник не найден: %s" % ledger_src)
            return 2'''
NEW4 = '''        ledger_src, why = ledger_source(a.ledger_in)
        if why:
            print("ОТКАЗ: %s: %s" % (why, ledger_src))
            return 2'''

# 3) канарейки 39-41 перед итоговым print SELFTEST
OLD5 = '''    print("SELFTEST:", "PASS" if bad == 0 else "FAIL (%d)" % bad)'''
NEW5 = '''    # канарейка 39: отметка, записанная на тот же носитель, что и список отпечатков, -
    # самоподпись; отдельный файл с теми же строками самоподписью НЕ считается.
    dir39 = os.path.join(tmp, "scan39")
    os.makedirs(dir39, exist_ok=True)
    card39 = os.path.join(dir39, "card.md")
    with open(card39, "w", encoding="utf-8", newline="\\n") as fh39:
        fh39.write("тело карточки\\n")
    sha39 = sha256_file(card39)
    h39 = os.path.join(dir39, "hashes.txt")
    ext39 = os.path.join(dir39, "external-mark.txt")
    for f39 in (h39, ext39):
        with open(f39, "w", encoding="utf-8", newline="\\n") as fh39:
            fh39.write("%s  card.md\\n" % sha39)
    o39same = scan_origin(h39, h39)
    o39ext = scan_origin(ext39, h39)
    k39a = o39same["self_signed"] is True and o39same["rows"] == 1
    k39b = o39ext["self_signed"] is False and len(o39ext["sha"]) == 64
    tot39, miss39, drift39, unc39, _o39 = verify_scan_root(ext39, h39, dir39)
    k39c = (tot39, miss39, drift39, unc39) == (1, 0, 0, 0)
    with open(card39, "a", encoding="utf-8", newline="\\n") as fh39:
        fh39.write("довесок после скана\\n")
    _t39, miss39b, drift39b, unc39b, _o39b = verify_scan_root(ext39, h39, dir39)
    k39d = (miss39b, drift39b, unc39b) == (0, 1, 0)
    os.remove(card39)
    _t39c, miss39c, drift39c, unc39c, _o39c = verify_scan_root(ext39, h39, dir39)
    k39e = (miss39c, drift39c, unc39c) == (1, 0, 0)
    ok39 = k39a and k39b and k39c and k39d and k39e
    bad += not ok39
    print("%-12s | канарейка 39: один носитель - самоподпись: %s | отдельный файл с теми же "
          "строками - не самоподпись: %s | сверка с диском чистая: %s | правка карточки после "
          "скана ловится как drift %d: %s | удалённая карточка ловится как missing %d: %s"
          % ("OK" if ok39 else "РАСХОЖДЕНИЕ", "да" if k39a else "НЕТ", "да" if k39b else "НЕТ",
             "да" if k39c else "НЕТ", drift39b, "да" if k39d else "НЕТ", miss39c,
             "да" if k39e else "НЕТ"))

    # канарейка 40: верификатор различает отсутствие аргументов (2), один носитель (1) и чистую
    # сверку (0) - раньше отметка из того же прогона проходила как валидная.
    import argparse as _ap40
    rc40a = cmd_verify_scan(_ap40.Namespace(scanned=None, hashes_in=None, out_root=dir39))
    rc40b = cmd_verify_scan(_ap40.Namespace(scanned=h39, hashes_in=h39, out_root=dir39))
    with open(os.path.join(dir39, "card.md"), "w", encoding="utf-8", newline="\\n") as fh40:
        fh40.write("тело карточки\\n")
    rc40c = cmd_verify_scan(_ap40.Namespace(scanned=ext39, hashes_in=h39, out_root=dir39))
    ok40 = (rc40a, rc40b, rc40c) == (2, 1, 0)
    bad += not ok40
    print("%-12s | канарейка 40: без аргументов %d, один носитель %d, чистая сверка %d "
          "(ожидались 2, 1, 0): %s"
          % ("OK" if ok40 else "РАСХОЖДЕНИЕ", rc40a, rc40b, rc40c, "да" if ok40 else "НЕТ"))

    # канарейка 41: --ledger-in задаёт источник, отсутствие флага оставляет константу модуля,
    # а отсутствующий файл - отдельная причина отказа, а не пустой леджер.
    ls41a = ledger_source(None)
    with open(os.path.join(dir39, "led.json"), "w", encoding="utf-8", newline="\\n") as fh41:
        fh41.write('{"rows": []}\\n')
    ls41b = ledger_source(os.path.join(dir39, "led.json"))
    ls41c = ledger_source(os.path.join(dir39, "net-such-ledger.json"))
    ok41 = (ls41a == (LEDGER, None) and ls41b[1] is None
            and ls41b[0].endswith("led.json") and ls41c[1] == "леджер-источник не найден")
    bad += not ok41
    print("%-12s | канарейка 41: без флага - константа модуля: %s | явный вход принят: %s | "
          "отсутствующий файл даёт причину %r, а не пустой леджер: %s"
          % ("OK" if ok41 else "РАСХОЖДЕНИЕ", "да" if ls41a == (LEDGER, None) else "НЕТ",
             "да" if ls41b[1] is None else "НЕТ", ls41c[1],
             "да" if ls41c[1] else "НЕТ"))

    print("SELFTEST:", "PASS" if bad == 0 else "FAIL (%d)" % bad)'''

for old, new in ((OLD1, NEW1), (OLD2, NEW2), (OLD3, NEW3), (OLD4, NEW4), (OLD5, NEW5)):
    c = src.count(old)
    if c != 1:
        print("ЯКОРЬ НЕ ОДИН (%d): %r" % (c, old[:70]))
        sys.exit(2)
    src = src.replace(old, new)

P.write_text(src, encoding='utf-8', newline='\n')
n1 = len(src.split('\n'))
b1 = hashlib.sha256(src.encode('utf-8')).hexdigest()[:12]
print('строк %d -> %d (+%d) | sha12 %s -> %s' % (n0, n1, n1 - n0, b0, b1))
