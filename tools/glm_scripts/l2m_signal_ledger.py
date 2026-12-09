import argparse
import json
import pathlib
import re
import statistics
import sys
from datetime import datetime

sys.stdout.reconfigure(encoding='utf-8')

# Мерка задержки канала supervise по ЕДИНСТВЕННОМУ корректному признаку:
# запись роли user с блоком type=text (tool_result тоже приходит в роли user
# и содержит activeTurnId читаемого сеанса - это ложный хит, а не доставка).
# Порог компактности отделяет сам сигнал (~310-342 Б) от больших контекстов,
# в которые текст сигнала попал как цитата.
# Запуск: python -X utf8 l2m_signal_ledger.py [--session ID.jsonl] [--since 2026-12-03]

CATALOG = pathlib.Path(r'C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti')
ap = argparse.ArgumentParser()
ap.add_argument('--session', default='443fddf1-c6a1-4de1-a762-0b61e5ca941c.jsonl')
ap.add_argument('--since', default='')
ap.add_argument('--top', type=int, default=10)
a = ap.parse_args()

TID = re.compile(r'Turn ID: agent-message:([0-9a-f]{12})')
STAMP = re.compile(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z)')
COMPACT_MAX = 500


def parse(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00'))


def fmt(delta):
    tot = int(delta.total_seconds())
    sign = '-' if tot < 0 else ''
    tot = abs(tot)
    hh, rem = divmod(tot, 3600)
    mm, ss = divmod(rem, 60)
    return f'{sign}{hh}ч{mm:02d}м{ss:02d}с'


rows, contexts = [], 0
path = CATALOG / a.session
for i, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
    try:
        rec = json.loads(line) if (line := line) else None
    except Exception:
        continue
    if rec is None:
        continue
    msg = rec.get('message') or {}
    if msg.get('role') != 'user' or not isinstance(msg.get('content'), list):
        continue
    for blk in msg['content']:
        if blk.get('type') != 'text':
            continue
        text = blk.get('text') or ''
        tid, done = TID.search(text), STAMP.search(text)
        if not (tid and done):
            continue
        if len(text) <= COMPACT_MAX:
            rows.append((i, rec['timestamp'], tid.group(1), done.group(1), len(text)))
        else:
            contexts += 1

rows.sort(key=lambda r: (r[3], r[1]))
seen = {}
first, dup = [], []
for i, arr, tid, done, ln in rows:
    (first if tid not in seen else dup).append((i, arr, tid, done, ln))
    seen.setdefault(tid, (i, arr))

if a.since:
    first = [r for r in first if r[3].startswith(a.since)]
    dup = [r for r in dup if r[3].startswith(a.since)]

print(f'журнал: {a.session}')
print(f'компактных сигналов: {len(rows)} | больших контекстов с цитатой сигнала: {contexts}')
print(f'уникальных ходов (первая доставка): {len(first)} | повторов: {len(dup)}')
if first:
    d = [parse(x[1]) - parse(x[3]) for x in first]
    print(f'задержка первой доставки: минимум {fmt(min(d))} | медиана {fmt(statistics.median(d))} | максимум {fmt(max(d))}')
    print('-top по задержке (первая доставка):')
    for x in sorted(first, key=lambda r: parse(r[1]) - parse(r[3]), reverse=True)[:a.top]:
        print(f'  строка {x[0]} | tid {x[2]} | завершение {x[3]} | доставка {x[1]} | {fmt(parse(x[1]) - parse(x[3]))}')
if dup:
    dd = [parse(x[1]) - parse(x[3]) for x in dup]
    print(f'задержка повторов: минимум {fmt(min(dd))} | максимум {fmt(max(dd))} | число {len(dup)}')
