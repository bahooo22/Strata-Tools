"""Превращает реестр w25_feature_registry.py в data/registry.js для сайта-борда.

usage: w25_site_data.py <REGISTRY_JSON> <SITE_DIR> [IMPROVEMENT_REGISTRY_MD] [WORKFLOW_STATE_JSON]

Пишет <SITE_DIR>/data/registry.js как `window.REGISTRY = {...}` и добавляет
generated_at из mtime исходного JSON, чтобы на борде было видно дату снимка.
Если задан MD смежного реестра улучшений, разбирает его таблицу и сопоставляет
каждую строку с записями борда по токенам рычагов и имён фич.
Если задан state.json workflow, добавляет грань задач: гейт, вердикт N и число
артефактов, плюс те же сопоставления с фичами.
"""
import json
import os
import re
import sys
import datetime
import io

STOP = {
    'docs', 'md', 'main', 'pr', 'issue', 'done', 'planned', 'status', 'task',
    'id', 'rc', 'test', 'unit', 'gate', 'the', 'and', 'for', 'not', 'run',
    'q35', 'q36', 'q4', 'q7', 'nemo', 'nemotron', 'qwen35moe', 'qwen4exp',
    'ours', 'delta', 'hybrid', 'upstream', 'fork', 'only', 'idea', 'open',
    'review', 'combo', 'owner', 'evidence', 'next', 'action', 'with', 'from',
    'improvements', 'architecture', 'plan', 'wolf', 'session', 'merge',
}
TOKEN = re.compile(r'[A-Za-z][A-Za-z0-9_.-]{2,}')


def tokens(text):
    out = set()
    for raw in TOKEN.findall(text or ''):
        for piece in re.split(r'[._=/-]+', raw.lower()):
            if len(piece) >= 3 and piece not in STOP and not piece.isdigit():
                out.add(piece)
    return out


def record_tokens(rec):
    core = rec.get('name', '').split('.', 1)[-1]
    lever = ' '.join([rec.get('levers', '')] + list(rec.get('levers_code', [])))
    strong = tokens(core) | tokens(lever)
    weak = tokens(rec.get('what', '')) - strong
    return strong, weak


def parse_improvements(path):
    rows = []
    for line in io.open(path, encoding='utf-8'):
        if not line.startswith('|'):
            continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) < 7 or cells[0] in ('ID', '---'):
            continue
        if set(cells[0]) <= set('-: '):
            continue
        rows.append({
            'id': cells[0], 'title': cells[1], 'decision': cells[2],
            'status': cells[3], 'owner': cells[4], 'evidence': cells[5],
            'next': cells[6],
        })
    return rows


def task_text(tasks_dir, tid, limit=131072):
    """Склеенные markdown-артефакты задачи (с лимитом на файл), чтобы мерка видела полные имена фич.

    Идентификатор задачи вроде `W18-Q35ALLPORTS-2026-12-25` лексически не описывает то, что задача
    перенесла, поэтому токенный матч по нему такие задачи пропускает навсегда.
    """
    d = os.path.join(tasks_dir, tid)
    if not os.path.isdir(d):
        return ''
    parts = []
    for fn in sorted(os.listdir(d)):
        if not fn.endswith('.md'):
            continue
        try:
            with io.open(os.path.join(d, fn), encoding='utf-8', errors='replace') as fh:
                parts.append(fh.read(limit))
        except OSError:
            continue
    return '\n'.join(parts)


def load_tasks(path, rec_toks):
    state = json.loads(io.open(path, encoding='utf-8').read())
    tasks_dir = os.path.join(os.path.dirname(os.path.abspath(path)), 'tasks')
    rows, by_gate, by_verdict = [], {}, {}
    for tid, t in sorted((state.get('tasks') or {}).items()):
        review = t.get('review') or {}
        verdict = review.get('finalVerdict') or review.get('verdict') or 'нет вердикта'
        gate = t.get('gate') or '-'
        hits = tokens(tid)
        text = task_text(tasks_dir, tid)
        named = {rec['name'] for rec, _ in rec_toks if rec.get('name') and rec['name'] in text}
        strong = sorted({rec['name'] for rec, (s, w) in rec_toks if hits & s} | named)
        weak = sorted(rec['name'] for rec, (s, w) in rec_toks
                      if not (hits & s) and rec['name'] not in named and hits & w)
        rows.append({'id': tid, 'gate': gate, 'verdict': verdict,
                     'branch': t.get('branch') or '',
                     'artifacts': len(t.get('artifacts') or {}),
                     'metrics': len(t.get('metrics') or {}),
                     'features': strong[:4], 'related': weak[:3]})
        by_gate[gate] = by_gate.get(gate, 0) + 1
        by_verdict[verdict] = by_verdict.get(verdict, 0) + 1
    return rows, by_gate, by_verdict


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    src, site = sys.argv[1], sys.argv[2]
    imp_md = sys.argv[3] if len(sys.argv) > 3 else ''
    state_json = sys.argv[4] if len(sys.argv) > 4 else ''
    payload = json.loads(io.open(src, encoding='utf-8').read())
    payload['generated_at'] = datetime.datetime.fromtimestamp(
        os.path.getmtime(src)).strftime('%Y-%m-%d %H:%M')

    records = payload.get('records', [])
    rec_toks = [(rec, record_tokens(rec)) for rec in records]
    if imp_md and os.path.exists(imp_md):
        rows = parse_improvements(imp_md)
        for row in rows:
            hits = tokens(row['id'] + ' ' + row['title'])
            strong = sorted(rec['name'] for rec, (s, w) in rec_toks if hits & s)
            weak = sorted(rec['name'] for rec, (s, w) in rec_toks
                          if not (hits & s) and hits & w)
            row['features'] = strong[:6]
            row['related'] = weak[:4]
        payload['improvements'] = {
            'source': 'docs/IMPROVEMENT_REGISTRY.md',
            'count': len(rows),
            'linked': len([r for r in rows if r['features']]),
            'rows': rows,
        }

    if state_json and os.path.exists(state_json):
        trows, by_gate, by_verdict = load_tasks(state_json, rec_toks)
        payload['tasks'] = {
            'source': 'docs/workflow/state.json',
            'count': len(trows), 'by_gate': by_gate, 'by_verdict': by_verdict,
            # linked = «называют фичу по имени или рычагу», как в блоке улучшений: слабые
            # пересечения по токенам описания в счётчик не входят, иначе подпись борда завышает число.
            'linked': len([r for r in trows if r['features']]),
            'rows': trows,
        }

    out_dir = os.path.join(site, 'data')
    os.makedirs(out_dir, exist_ok=True)
    body = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    io.open(os.path.join(out_dir, 'registry.js'), 'w', encoding='utf-8').write(
        # Имя снимка, а не путь: борд коммитится в репозиторий, машинный путь в него попадать не должен.
        '// Сгенерировано glm/scripts/w25_site_data.py из %s; не править руками.\n'
        'window.REGISTRY = %s;\n' % (os.path.basename(src), body))
    imp = payload.get('improvements', {})
    print('WROTE %s records=%d improvements=%s/%s bytes=%d' % (
        os.path.join(out_dir, 'registry.js').replace('\\', '/'), len(records),
        imp.get('linked', 0), imp.get('count', 0), len(body.encode('utf-8'))))
    tasks = payload.get('tasks', {})
    if tasks:
        print('TASKS=%d linked=%d' % (tasks['count'], tasks['linked']))
        print('  gates: ' + '  '.join('%s=%d' % (k, v) for k, v in sorted(tasks['by_gate'].items())))
        print('  verdicts: ' + '  '.join('%s=%d' % (k, v) for k, v in sorted(tasks['by_verdict'].items())))
        for row in tasks['rows']:
            if row['features'] or row['related']:
                print('  %-26s %-16s %-14s %s' % (row['id'], row['gate'], row['verdict'],
                      ', '.join(row['features'] + ['~' + x for x in row['related']])))
    for row in (imp.get('rows') or [])[:40]:
        if row['features'] or row['related']:
            print('  %-22s %-16s %s%s' % (
                row['id'], row['status'], ', '.join(row['features']),
                '  ~ ' + ', '.join(row['related']) if row['related'] else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
