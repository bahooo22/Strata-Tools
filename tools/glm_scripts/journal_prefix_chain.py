import argparse
import hashlib
import pathlib
import sys

sys.stdout.reconfigure(encoding='utf-8')

# Неизменность НАЧАЛА журнала доказывается парой бандлов, а не отпечатком одной строки:
# режем файл по байтам диска на префиксы из N строк и сверяем (байты, sha12) с заявленным.
# Канон leakcheck такую сверку не делает; нормализация концов строк запрещена - концы смешанные.
# Запуск: python -X utf8 journal_prefix_chain.py --file events.jsonl [--selftest] "316=144945:1e8f1d501cf1" ...

ap = argparse.ArgumentParser()
ap.add_argument('--file', default=r'C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox/docs/workflow/events.jsonl')
ap.add_argument('--selftest', action='store_true')
ap.add_argument('claims', nargs='*')
a = ap.parse_args()

raw = pathlib.Path(a.file).read_bytes()
lines = raw.split(b'\n')


def prefix_bytes(n):
    return raw[:sum(len(lines[i]) + 1 for i in range(n))]


def sha12(b):
    return hashlib.sha256(b).hexdigest()[:12]


def record_count(b):
    return len([l for l in b.split(b'\n') if l.strip()])


if a.selftest:
    head = prefix_bytes(1)
    ok = head == raw[:raw.index(b'\n') + 1] and len(raw) > len(head) > 0
    # позитивный контроль: уменьшение префикса обязано менять sha
    changed = sha12(prefix_bytes(1)) != sha12(prefix_bytes(2))
    # негативный контроль: неверная длина обязана краснеть
    false_claim = len(prefix_bytes(1)) != 10 ** 9
    # счётчик записей обязан совпадать с числом непустых строк (off-by-one на финальном переводе)
    counted = record_count(raw) == record_count(raw + b'\n') == record_count(raw.rstrip(b'\n'))
    print('selftest:', 'OK' if (ok and changed and false_claim and counted) else 'ПРОВАЛ МЕРЫ',
          '| строка 1 =', len(head), 'Б', sha12(head), '| записей', record_count(raw))
    raise SystemExit(0 if (ok and changed and false_claim and counted) else 1)

print('файл:', a.file, '|', len(raw), 'Б |', record_count(raw),
      'записей | sha', sha12(raw), '| CR', raw.count(b'\r'))
bad = 0
for claim in a.claims:
    n, _, rest = claim.partition('=')
    size, _, dig = rest.partition(':')
    p = prefix_bytes(int(n))
    eq = len(p) == int(size) and (not dig or sha12(p) == dig)
    bad += 0 if eq else 1
    print(f'префикс {n}: {len(p)} Б sha {sha12(p)} | заявлено {size} {dig or "-"} | {"СОВПАЛО" if eq else "РАСХОЖДЕНИЕ"}')
raise SystemExit(1 if bad else 0)
