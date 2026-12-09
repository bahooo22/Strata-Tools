import json, pathlib, sys
sys.stdout.reconfigure(encoding='utf-8')

P = pathlib.Path(r'C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti/b8bd12b8-6374-404d-a27b-d1937edfbc11.jsonl')
out = []
with P.open('rb') as fh:
    for i, raw in enumerate(fh, 1):
        if i < 55150:
            continue
        try:
            d = json.loads(raw.decode('utf-8', 'replace'))
        except Exception:
            continue
        if str(d.get('timestamp') or '') < '2026-12-03T01:42':
            continue
        msg = d.get('message', {}) or {}
        if msg.get('role') != 'assistant':
            continue
        for c in msg.get('content') or []:
            if isinstance(c, dict) and c.get('type') == 'text' and c.get('text'):
                out.append((i, d.get('timestamp'), c['text']))
print('assistant-текстов после 01:42Z:', len(out))
for i, t, x in out:
    print('=== строка', i, t)
    print(x)
