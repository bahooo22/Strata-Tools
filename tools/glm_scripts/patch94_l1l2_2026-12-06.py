# -*- coding: utf-8 -*-
"""Патч L1/L2 к docs/distill_jsonl.py: верификатор самоподписи отметки скана и вход леджера.

Якоря — текстовые блоки файла; каждая правка требует ровно одного вхождения.
"""
import hashlib
import pathlib
import sys

P = pathlib.Path('C:/Projects/Strata-3060Ti/docs/distill_jsonl.py')
src = P.read_text(encoding='utf-8')
n0 = len(src.split('\n'))
b0 = hashlib.sha256(src.encode('utf-8')).hexdigest()[:12]

HELPERS = '''def sha256_file(path):
    """Хеш файла по частям: носитель бывает в сотни мегабайт, целиком читать не надо."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for blk in iter(lambda: fh.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def _samefile(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def read_hash_list(path):
    """Строки вида `<sha256>  <путь>`: пары (отпечаток, путь) в порядке файла."""
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            parts = line.split()
            if len(parts) >= 2:
                out.append((parts[0], " ".join(parts[1:]).strip()))
    return out


def scan_origin(scanned_path, hashes_path=None):
    """Происхождение отметки приватного скана: внешний носитель или самоподпись того же прогона.

    Отметка, записанная тем же прогоном, ничего не подтверждает: и `--hashes-out`, и отметка
    считаются по одним и тем же строкам `card` в памяти. Признак — идентичность носителя
    (тот же путь, hardlink или побайтовое равенство), а не время записи.
    """
    st = os.stat(scanned_path)
    rows = read_hash_list(scanned_path)
    sha = sha256_file(scanned_path)
    self_signed = False
    if hashes_path and os.path.isfile(hashes_path):
        self_signed = (os.path.abspath(scanned_path) == os.path.abspath(hashes_path)
                       or _samefile(scanned_path, hashes_path)
                       or sha256_file(hashes_path) == sha)
    return {"path": scanned_path, "rows": len(rows), "sha": sha, "size": st.st_size,
            "mtime": int(st.st_mtime), "self_signed": self_signed}


def verify_scan_root(scanned, hashes_in, root):
    """Сверка отметки скана с карточками на диске.

    Возвращает (итогов, не найдено, расходится, не покрыто отметкой, происхождение отметки).
    Отпечаток берётся с диска, а не из памяти прогона: иначе правка карточки после скана
    осталась бы невидимой.
    """
    mark = {s for s, _ in read_hash_list(scanned)}
    pairs = read_hash_list(hashes_in)
    origin = scan_origin(scanned)
    missing = drifted = unscanned = 0
    for sha, rel in pairs:
        dst = os.path.join(root, rel.replace("/", os.sep))
        if not os.path.isfile(dst):
            missing += 1
            continue
        disk = sha256_file(dst)
        if disk != sha:
            drifted += 1
        elif disk not in mark:
            unscanned += 1
    return len(pairs), missing, drifted, unscanned, origin


def cmd_verify_scan(a):
    """Отдельный режим-верификатор: связь отметки скана с содержимым карточек на диске."""
    if not (a.scanned and a.hashes_in):
        print("ОТКАЗ: --verify-scan требует --scanned <отметка> и --hashes-in <список прогона>")
        return 2
    for path, why in ((a.scanned, "отметка скана"), (a.hashes_in, "список отпечатков")):
        if not os.path.isfile(path):
            print("ОТКАЗ: %s не найдена: %s" % (why, path))
            return 2
    if _samefile(a.scanned, a.hashes_in) or sha256_file(a.scanned) == sha256_file(a.hashes_in):
        print("ОТКАЗ: отметка скана и список прогона - один носитель (%s): верификатор сверял "
              "бы файл с самим собой. Нужна отдельная отметка внешнего скана." % a.scanned)
        return 1
    total, missing, drifted, unscanned, origin = verify_scan_root(
        a.scanned, a.hashes_in, a.out_root)
    print("ВЕРДИКТ:", "ok" if not (missing or drifted or unscanned) else "FAIL")
    print("отметка %s | строк %d | sha256 %s | размер %d | mtime %d"
          % (origin["path"], origin["rows"], origin["sha"][:12], origin["size"], origin["mtime"]))
    print("сверялось карточек %d | не найдено %d | расходится с отпечатком %d | не покрыто "
          "отметкой %d | корень %s" % (total, missing, drifted, unscanned, a.out_root))
    return 0 if not (missing or drifted or unscanned) else 1


'''

ANCHOR = 'def cmd_boundaries(a):'
GATE_OLD = '''    known = set()
    if a.scanned and os.path.exists(a.scanned):'''
GATE_NEW = '''    if a.scanned and a.hashes_out and _samefile(a.scanned, a.hashes_out):
        print("ОТКАЗ: --scanned и --hashes-out указывают на один носитель (%s): отметка "
              "самоподписана этим же прогоном и ничего не подтверждает. Прогоните приватный "
              "скан отдельно и дайте --scanned его файл." % a.scanned)
        return 1
    if a.scanned and os.path.isfile(a.scanned):
        o = scan_origin(a.scanned, a.hashes_out)
        print("происхождение отметки: %s | строк %d | sha256 %s | размер %d Б | mtime %d | "
              "самоподпись: %s" % (o["path"], o["rows"], o["sha"][:12], o["size"], o["mtime"],
                                   "ЕСТЬ (тот же носитель, что и --hashes-out)"
                                   if o["self_signed"] else "нет"))
        if o["self_signed"]:
            print("ОТКАЗ: отметка выдана тем же прогоном, который записал отпечатки, - "
                  "проверять ей нечего")
            return 1
    known = set()
    if a.scanned and os.path.exists(a.scanned):'''

LEDGER_OLD = '''    if a.ledger_out:
        data = json.load(open(LEDGER, encoding="utf-8"))'''
LEDGER_NEW = '''    if a.ledger_out:
        ledger_src = a.ledger_in or LEDGER
        if not os.path.isfile(ledger_src):
            print("ОТКАЗ: леджер-источник не найден: %s" % ledger_src)
            return 2
        data = json.load(open(ledger_src, encoding="utf-8"))
        print("леджер прочитан из: %s (строк %d)" % (ledger_src, len(data.get("rows") or [])))'''

ARGS_OLD = '''    ap.add_argument("--ledger-out")'''
ARGS_NEW = '''    ap.add_argument("--ledger-out")
    ap.add_argument("--ledger-in", help="леджер-источник для --adopt (по умолчанию - константа модуля)")
    ap.add_argument("--hashes-in", help="список отпечатков прогона для --verify-scan")'''

MODES_OLD = '''    for name in ("preflight", "selftest", "scan", "rank", "card", "adopt", "report", "check",'''
MODES_NEW = '''    for name in ("preflight", "selftest", "scan", "rank", "card", "adopt", "verify-scan",
                 "report", "check",'''

DISPATCH_OLD = '''    if a.rank or a.card or a.adopt or a.check_titles:'''
DISPATCH_NEW = '''    if a.verify_scan:
        return cmd_verify_scan(a)
    if a.rank or a.card or a.adopt or a.check_titles:'''

steps = ((ANCHOR, HELPERS + ANCHOR), (GATE_OLD, GATE_NEW), (LEDGER_OLD, LEDGER_NEW),
         (ARGS_OLD, ARGS_NEW), (MODES_OLD, MODES_NEW), (DISPATCH_OLD, DISPATCH_NEW))
for old, new in steps:
    c = src.count(old)
    if c != 1:
        print("ЯКОРЬ НЕ ОДИН (%d): %r" % (c, old[:70]))
        sys.exit(2)
    src = src.replace(old, new)

P.write_text(src, encoding='utf-8', newline='\n')
n1 = len(src.split('\n'))
b1 = hashlib.sha256(src.encode('utf-8')).hexdigest()[:12]
print('строк %d -> %d (+%d) | sha12 %s -> %s' % (n0, n1, n1 - n0, b0, b1))
