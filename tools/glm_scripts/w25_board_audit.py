"""Сверяет носитель борда с данными реестра: JSON <-> MD-таблица <-> inline-DATA в HTML.

usage: w25_board_audit.py <REPO_DIR>

Мерка отвечает на вопрос «борд врёт или нет» без прогона: извлекает inline-снимок
`window.REGISTRY = {...}` из docs/feature-registry-board.html и сравнивает его с
docs/FEATURE-REGISTRY.json по секциям, проверяет, что каждая запись реестра названа
в таблице docs/FEATURE-REGISTRY.md, что связи ведут на существующие фичи и что ни в
одном из четырёх файлов нет машинного пути и внешней ссылки. Секции improvements и
tasks в борда нет в JSON (их добавляет генератор из соседних источников), поэтому они
проверяются структурно, а не на равенство.
RC=0 только когда находок нет; RC=1 — находки; RC=2 — файлы не читаются.
"""
import io
import json
import os
import re
import sys

SCHEMA = 'strata-feature-registry-v1'
REQUIRED = ('name', 'engine', 'default', 'exe', 'sites', 'what')
TABLE_HEADS = ('ledger', 'фича', 'feature', 'id')


def read(path):
    return io.open(path, encoding='utf-8').read()


def inline_data(html):
    m = re.search(r'window\.REGISTRY = (\{.*?\});\n', html, re.S)
    if not m:
        return None, 'нет присваивания window.REGISTRY'
    try:
        return json.loads(m.group(1)), ''
    except ValueError as exc:
        return None, 'inline JSON не разбирается: %s' % exc


def md_names(text):
    out, seen = set(), 0
    for line in text.splitlines():
        if not line.startswith('|'):
            continue
        cells = [c.strip().strip('`') for c in line.strip().strip('|').split('|')]
        if len(cells) < 5 or cells[0].lower() in TABLE_HEADS or set(cells[0]) <= set('-: '):
            continue
        seen += 1
        out.add(cells[0])
    return out, seen


def check_block(inline, key, rows, names, findings):
    if key not in inline:
        findings.append('BOARD: в снимке борда нет секции %s' % key)
        return
    block = inline[key]
    if block.get('count') != len(block.get('rows', [])):
        findings.append('BLOCK: %s: count=%s не равно числу строк %d'
                        % (key, block.get('count'), len(block.get('rows', []))))
    # linked = строки, называющие фичу борда по имени или рычагу (то есть strong);
    # слабые связи по токенам описания в эту мерку не входят — их печатаем отдельно.
    linked = len([r for r in block.get('rows', []) if r.get('features')])
    any_linked = len([r for r in block.get('rows', []) if r.get('features') or r.get('related')])
    if block.get('linked') != linked:
        findings.append('BLOCK: %s: linked=%s не сходится с фактическим %d'
                        % (key, block.get('linked'), linked))
    block['any_linked'] = any_linked
    for row in block.get('rows', []):
        for fname in (row.get('features') or []) + (row.get('related') or []):
            if fname not in names:
                findings.append('LINK: %s -> %s: связи на несуществующую фичу' % (key, fname))


def main():
    repo = sys.argv[1] if len(sys.argv) > 1 else '.'
    jp = os.path.join(repo, 'docs', 'FEATURE-REGISTRY.json')
    mp = os.path.join(repo, 'docs', 'FEATURE-REGISTRY.md')
    hp = os.path.join(repo, 'docs', 'feature-registry-board.html')
    ap = os.path.join(repo, 'docs', 'FEATURE-MAP.md')
    missing = [p for p in (jp, mp, hp, ap) if not os.path.exists(p)]
    if missing:
        print('MISSING: ' + '  '.join(missing))
        return 2
    disk = json.loads(read(jp))
    html = read(hp)
    findings = []
    inline, err = inline_data(html)
    if inline is None:
        findings.append('BOARD: ' + err)
        inline = {}
    if disk.get('schema') != SCHEMA:
        findings.append('SCHEMA: docs/FEATURE-REGISTRY.json: schema=%r, ждали %r'
                        % (disk.get('schema'), SCHEMA))
    records = disk.get('records', [])
    names = [r.get('name', '') for r in records]
    if disk.get('record_count') != len(records):
        findings.append('COUNT: record_count=%s не равно len(records)=%d'
                        % (disk.get('record_count'), len(records)))
    by_engine = {}
    for r in records:
        by_engine[r.get('engine', '')] = by_engine.get(r.get('engine', ''), 0) + 1
    if disk.get('per_engine') != by_engine:
        findings.append('COUNT: per_engine=%s не сходится с фактическим %s'
                        % (json.dumps(disk.get('per_engine')), json.dumps(by_engine)))
    for key in ('in_code_not_in_map', 'in_map_not_in_code'):
        if disk.get(key):
            findings.append('MAP: %s непустой (%d записей) — реестр и карта разошлись'
                            % (key, len(disk[key])))
    dups = sorted({n for n in names if names.count(n) > 1})
    if dups:
        findings.append('DUP: повторные имена записей: ' + ', '.join(dups))
    for rec in records:
        lack = [k for k in REQUIRED if not rec.get(k)]
        if lack:
            findings.append('FIELDS: %s: пустые обязательные поля %s' % (rec.get('name', '?'), ','.join(lack)))
        if not rec.get('levers') and not rec.get('levers_code'):
            findings.append('FIELDS: %s: нет ни одного рычага (ни levers, ни levers_code)' % rec.get('name'))
    # Общие секции обязаны совпадать побайтово; improvements/tasks борд дополняет сам.
    for key in sorted(set(disk) & set(inline) - {'improvements', 'tasks', 'generated_at'}):
        if json.dumps(disk[key], sort_keys=True, ensure_ascii=False) != \
           json.dumps(inline[key], sort_keys=True, ensure_ascii=False):
            findings.append('DRIFT: секция %s расходится между JSON и inline-снимком борда' % key)
    if [r.get('name') for r in inline.get('records', [])] != names:
        findings.append('DRIFT: список имён records в борде не совпадает с JSON')
    table, md_rows = md_names(read(mp))
    not_in_md = sorted(n for n in names if n and n not in table)
    if not_in_md:
        findings.append('MD: %d записей реестра нет в таблице: %s'
                        % (len(not_in_md), ', '.join(not_in_md[:6])))
    extra_md = sorted(t for t in table if t not in set(names))
    if extra_md:
        findings.append('MD: %d строк таблицы не из реестра: %s'
                        % (len(extra_md), ', '.join(extra_md[:6])))
    for key in ('improvements', 'tasks'):
        check_block(inline, key, inline.get(key, {}).get('rows', []), set(names), findings)
    for path in (jp, mp, hp, ap):
        text = read(path)
        leaked = re.findall(r'(?<![A-Za-z0-9])[A-Za-z]:[/\\]{1,2}[A-Za-z0-9_.\-/\\]*', text)
        if leaked:
            findings.append('HYGIENE: %d машинных путей в %s (пример: %s)'
                            % (len(leaked), os.path.basename(path), leaked[0][:48]))
    if re.findall(r'https?://', html):
        findings.append('HYGIENE: в борде есть внешние ссылки — носителю полагаться на сеть нельзя')
    if 'w25_site_data.py' not in html:
        findings.append('PROVENANCE: борд не называет свой генератор в шапке снимка')
    print('records=%d per_engine=%s md_rows=%d' % (len(records),
          '  '.join('%s=%d' % kv for kv in sorted(by_engine.items())), md_rows))
    print('inline_bytes=%d html_bytes=%d' % (len(json.dumps(inline, ensure_ascii=False).encode('utf-8')),
                                             os.path.getsize(hp)))
    for key in ('improvements', 'tasks'):
        b = inline.get(key, {})
        print('%s=%s/%s (любых связей %s)' % (key, b.get('linked', 0), b.get('count', 0),
                                              b.get('any_linked', '?')))
    if findings:
        print('FINDINGS=%d' % len(findings))
        for f in findings:
            print('  ' + f)
        return 1
    print('BOARD OK (записей=%d, строк MD=%d, находок=0)' % (len(records), md_rows))
    return 0


if __name__ == '__main__':
    sys.exit(main())
