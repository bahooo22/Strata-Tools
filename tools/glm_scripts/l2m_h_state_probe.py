import json, pathlib, sys
sys.stdout.reconfigure(encoding='utf-8')

P = pathlib.Path(r'C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti') / (sys.argv[1] if len(sys.argv) > 1 else 'b8bd12b8-6374-404d-a27b-d1937edfbc11' + '.jsonl')
SINCE = sys.argv[2] if len(sys.argv) > 2 else '2026-12-03T01:40'
b = P.read_bytes()
lines = b.decode('utf-8', 'replace').splitlines()
print('её JSONL:', len(lines), 'стр /', len(b), 'Б, mtime', __import__('datetime').datetime.fromtimestamp(P.stat().st_mtime, __import__('datetime').timezone.utc).strftime('%H:%M:%S'))

rows = []
for i, ln in enumerate(lines, 1):
    try:
        d = json.loads(ln)
    except Exception:
        continue
    rows.append((i, d))

def texts(d):
    out = []
    for c in (d.get('message', {}) or {}).get('content') or []:
        if isinstance(c, dict):
            if c.get('type') == 'text' and c.get('text'):
                out.append(c['text'])
            elif c.get('type') == 'tool_use':
                out.append('[tool_use ' + str(c.get('name')) + ']')
    return out

tail = [r for r in rows if str(r[1].get('timestamp') or '') >= SINCE]
print('записей после 01:40Z:', len(tail))
for i, d in tail[-14:]:
    role = (d.get('message', {}) or {}).get('role') or d.get('type')
    body = ' | '.join(texts(d))[:220]
    print(' ', i, d.get('timestamp'), role, body)

for i, d in reversed(rows):
    if (d.get('message', {}) or {}).get('role') == 'user':
        t = d.get('timestamp')
        body = ' '.join(texts(d))[:120]
        print('последняя user-метка:', i, t, body)
        break
