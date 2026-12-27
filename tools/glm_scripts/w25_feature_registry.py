"""Собирает единый feature-реестр форка: ledger-записи кода + карта docs/FEATURE-MAP.md.

usage: w25_feature_registry.py <WORKTREE> <OUT_PREFIX>

Пишет <OUT_PREFIX>.json (машинный реестр) и <OUT_PREFIX>.md (человеческая таблица).
Источник имён и условий - вызовы strata::core::feature() в живущих движках;
волна/рычаг/зачем/почему - из таблиц "Волна -> запись ledger" карты FEATURE-MAP.md.
"""
import io
import json
import os
import re
import sys

ENGINES = [
    ('engine/src/qwen35/q36_engine.cu', 'qwen35moe', 'strata-q36.exe'),
    ('engine/src/program/generate.cpp', 'qwen4exp', 'strata.exe'),
    ('engine/src/nemotron/gpu/init.cu', 'nemotron', 'strata-nemotron.exe'),
]

# default state of a record when the engine starts with no flag and no env set
PATTERNS = [
    (re.compile(r'FeatureStatus::On\b(?!\s*:)'), 'on'),
    (re.compile(r'!o\.no_\w+'), 'on'),
    (re.compile(r'std::getenv\('), 'off'),
    (re.compile(r'\w+_on\(\)'), 'off'),
    (re.compile(r'>\s*0'), 'off'),
    (re.compile(r'>\s*1'), 'off'),
    (re.compile(r'!=\s*-1'), 'on'),
    (re.compile(r'==\s*q36fa::k4x32'), 'off'),
]

CALL = re.compile(r'strata::core::feature\(')
NAME = re.compile(r'feature\(\s*"([a-z0-9._-]+)"')


def read(path):
    return io.open(path, encoding='utf-8', errors='replace').read()


def calls(text, path):
    """Every feature() call: name, guard expression, line number."""
    out = []
    for match in CALL.finditer(text):
        depth, i = 0, match.end() - 1
        while i < len(text):
            if text[i] == '(':
                depth += 1
            elif text[i] == ')':
                depth -= 1
                if depth == 0:
                    break
            i += 1
        blob = re.sub(r'\s+', ' ', text[match.start():i + 1])
        named = NAME.search(blob)
        if not named:
            continue
        args = blob[blob.index('"', blob.index('feature(')):]
        args = args[args.index(',') + 1:args.rindex(')')]
        line = text[:match.start()].count('\n') + 1
        out.append({'name': named.group(1), 'guard': args.split(',')[0].strip(), 'text': blob,
                    'file': path.replace('\\', '/'), 'line': line})
    return out


# guard-паттерн молчит, а дефолт известен из чтения кода: имя -> (статус, на чём основано)
DEFAULTS = {
    'q36.fdec-decode': ('off', 'первая ветка вызова: FeatureStatus::Off при unset --fdec'),
    'q36.kv-fp8': ('off', 'KvType по умолчанию не KV_FP8 (q36_engine.cu:282)'),
    'q36.scorer-indexer': ('off', 'E.scorer_gate = false (:1996), true только под STRATA_Q36_SCORER_INDEXER (:4898)'),
    'q36.request-profile': ('off', 'E.profile = false (:1859), ставится из STRATA_Q36_PROFILE (:2231)'),
    'q36.fa-check': ('off', 'E.fa_check = false (:1791), ставится из STRATA_Q36_FA_CHECK (:2299)'),
    # снято живым прогоном 25.12 на q4_lite-сборке W25 (F:/tmp/build-q4lite2/strata.exe, pack qwen4-abiray-iq4)
    'q4.layer-graphs': ('degraded', 'generate.cpp:14328 `!o.no_capture && !native_pack`: при native-паке захват не делается, '
                                    'поэтому при unset --no-capture печатается degraded, а не on'),
    'q4.cpu-expert-pool': ('on', 'generate.cpp:14377 `!o.no_pool`: в снятой команде --no-pool нет, пул поднят (3 воркера)'),
    'q4.l3-prefetch': ('cond', 'registration стоит внутри `want_pf && pool.static_slices()` (generate.cpp:14271-14281), '
                               'а l3_pf_auto_default (low_vram_rules.hpp:139-141) даёт false при VRAM > 13 GiB, hybrid-пуле '
                               'и pool_workers < 8: на 3060 Ti с 3 воркерами строки в баннере без STRATA_L3_PF нет'),
    'q4.native-expert-pack': ('cond', 'expert_layout().native зависит от собранного набора kernel-типов (generate.cpp:6551)'),
    'q4.gpu-stage-split': ('cond', 'multi_gpu требует >1 устройства либо --gpu-stages (generate.cpp:5866)'),
    'nemo.sparse-prefill': ('off', 'STRATA_NEMO_SPARSE unset или 0 (init.cu:660)'),
    'nemo.pinned-expert-cache': ('on', 'hc_mb == hc_want, пока cudaHostAlloc не начал делить запрос пополам'),
    # снято живым прогоном 25.12: PATTERNS читает тернарник как «On», а движок при unset печатает Off
    'q36.fa-variant': ('off', 'q36_engine.cu:2283: unset даёт fa_tile == q36fa::k4x32, и это ветка Off'),
    'q36.super-chunk': ('off', 'q36_engine.cu:2307: super_n > 1 ? On : Off, без --super-chunk super_n == 1'),
    'q36.gdn-checkpoints': ('off', 'q36_engine.cu:2564: при unset STRATA_Q36_CKPT_N исполняется else-ветка Off'),
    # у nemotron эти три рычага включены без env: detail-текст лога говорит «default» прямо
    'nemo.kv-mix': ('on', 'init.cu:640: I.kv8_n > 0 при дефолтном mix (в логе 6 fp8 + 0 fp16 слоёв)'),
    'nemo.async-routing': ('on', 'init.cu:646: route_async_on() истинен без env, STRATA_NEMOTRON_NOSYNC_ROUTING только выключает'),
    'nemo.expert-prefetch': ('on', 'init.cu:649: prefetch_depth() == 8 при unset STRATA_NEMOTRON_PREFETCH'),
}


# рычаг, который не назван в тексте вызова feature(), но именно он выбирает ветку (снималось живым прогоном)
EXTRA_LEVERS = {
    'q4.layer-graphs': ['--pack'],   # native-пак выключает захват графов (generate.cpp:14328)
}


def default_state(name, guard):
    if name in DEFAULTS:
        return DEFAULTS[name][0]
    for pattern, state in PATTERNS:
        if pattern.search(guard):
            return state
    return 'cond'


def map_rows(worktree):
    """FEATURE-MAP.md: engine section -> rows of the wave table."""
    path = os.path.join(worktree, 'docs', 'FEATURE-MAP.md')
    if not os.path.exists(path):
        return {}
    sections, current = {}, None
    for line in read(path).split('\n'):
        head = re.match(r'^### (.+)$', line)
        if head:
            current = head.group(1).strip()
            sections[current] = []
            continue
        if not current or not line.startswith('|'):
            continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) < 6 or cells[0].startswith('---') or cells[0] in ('волна', ':---'):
            continue
        if set(cells[0]) <= set('-: '):
            continue
        wave = cells[0].strip('* ')
        ledger = cells[-1]
        names = re.findall(r'`([a-z0-9._-]+)`', ledger)
        lever = cells[-2] if len(cells) >= 7 else ''
        what = cells[2] if len(cells) >= 7 else cells[2] if len(cells) > 2 else ''
        why = cells[3] if len(cells) >= 7 else ''
        how = cells[4] if len(cells) >= 7 else ''
        sections[current].append({'wave': wave, 'commits': cells[1], 'what': what,
                                  'why': why, 'why_so': how, 'levers': lever,
                                  'ledger_names': names, 'ledger_raw': ledger})
    return sections


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    worktree, out_prefix = sys.argv[1], sys.argv[2]
    parent = os.path.dirname(os.path.abspath(out_prefix))
    if parent:
        os.makedirs(parent, exist_ok=True)
    records, seen = [], {}
    for rel, engine, exe in ENGINES:
        path = os.path.join(worktree, rel)
        if not os.path.exists(path):
            print('MISSING %s' % rel)
            continue
        for call in calls(read(path), rel):
            site = '%s:%d' % (call['file'], call['line'])
            key = (engine, call['name'])
            if key in seen:
                if site not in seen[key]['sites']:
                    seen[key]['sites'].append(site)
                continue
            record = {'name': call['name'], 'engine': engine, 'exe': exe,
                      'guard': call['guard'],
                      'default': default_state(call['name'], call['guard']),
                      'default_basis': DEFAULTS.get(call['name'], ('', 'по паттерну условия'))[1],
                      'levers_code': sorted(set(re.findall(r'--[a-z][\w-]*|STRATA_[A-Z0-9_]+', call['text']))
                                            | set(EXTRA_LEVERS.get(call['name'], []))),
                      'sites': [site]}
            records.append(record)
            seen[key] = record

    sections = map_rows(worktree)
    section_engine = {'qwen35moe / `strata-q36.exe`': 'qwen35moe',
                      'qwen4exp / `strata.exe`': 'qwen4exp', 'nemotron': 'nemotron'}
    rows_by_engine = {}
    for title, rows in sections.items():
        engine = section_engine.get(title)
        if engine:
            rows_by_engine.setdefault(engine, []).extend(rows)
    for record in records:
        hits = []
        for row in rows_by_engine.get(record['engine'], []):
            if record['name'] in row['ledger_names'] or record['name'] in row['ledger_raw']:
                hits.append(row)
        record['waves'] = [h['wave'] for h in hits]
        wave_levers = sorted({l.strip().strip('`') for h in hits
                              for l in re.split(r'[,;]', h['levers'])
                              if l.strip() and l.strip() != '—'})
        record['levers_wave'] = wave_levers
        record['levers'] = '; '.join(record['levers_code'] or wave_levers)
        record['what'] = ' / '.join(dict.fromkeys(h['what'] for h in hits))
        record['why'] = ' / '.join(dict.fromkeys(h['why'] for h in hits))
        record['why_so'] = ' / '.join(dict.fromkeys(h['why_so'] for h in hits))

    named = {r['name'] for r in records}
    mapped = {n for rows in rows_by_engine.values() for row in rows for n in row['ledger_names']}
    payload = {
        'schema': 'strata-feature-registry-v1',
        # Имя дерева, а не путь: снимок коммитится в репозиторий, машинный путь в него попадать не должен.
        'source_worktree': os.path.basename(worktree.rstrip('/\\')),
        'record_count': len(records),
        'per_engine': {e: sum(1 for r in records if r['engine'] == e) for _, e, _ in ENGINES},
        'in_code_not_in_map': sorted(named - mapped),
        'in_map_not_in_code': sorted(n for n in mapped if n not in named and '.' in n),
        'records': records,
    }
    io.open(out_prefix + '.json', 'w', encoding='utf-8').write(
        json.dumps(payload, ensure_ascii=False, indent=1) + '\n')

    intro = ('Записей: %d (%s). `статус` - что печатает баннер '
             '`[feature] <имя>: on|off|degraded` при запуске без флагов и env; `degraded` возможен '
             'только когда рычаг задан, но маршрут не вооружён. Прогон-снимок добавляется в колонку '
             '`на прогоне` вручную после G4.') % (payload['record_count'],
             ', '.join('%s: %d' % (k, v) for k, v in payload['per_engine'].items()))
    lines = ['# FEATURE-REGISTRY - единый реестр фич форка', '',
             '<!-- СГЕНЕРИРОВАНО glm/scripts/w25_feature_registry.py; источник: вызовы',
             '     strata::core::feature() в движках + таблицы docs/FEATURE-MAP.md. Не править руками. -->',
             '', intro, '']
    for engine in ('qwen35moe', 'qwen4exp', 'nemotron'):
        subset = [r for r in records if r['engine'] == engine]
        if not subset:
            continue
        lines += ['', '## %s' % engine, '',
                  '| ledger | волна | рычаг | по умолчанию | что включается | где зарегистрировано | на прогоне |',
                  '| --- | --- | --- | --- | --- | --- | --- |']
        for rec in subset:
            lines.append('| `%s` | %s | %s | %s | %s | %s |  |' % (
                rec['name'], ', '.join(rec['waves']) or '—', rec['levers'] or '—',
                rec['default'], (rec['what'] or '—')[:160], ', '.join(rec['sites'])))
    lines += ['', '## Сверка кода и карты', '',
              '- в коде, но не названы в карте: %s' % (', '.join(payload['in_code_not_in_map']) or 'нет'),
              '- названы в карте, но нет вызова: %s' % (', '.join(payload['in_map_not_in_code']) or 'нет'), '']
    io.open(out_prefix + '.md', 'w', encoding='utf-8').write('\n'.join(lines))
    print('RECORDS %d per_engine %s' % (payload['record_count'], payload['per_engine']))
    print('CODE_NOT_MAP %s' % (payload['in_code_not_in_map'] or 'none'))
    print('MAP_NOT_CODE %s' % (payload['in_map_not_in_code'] or 'none'))
    print('WROTE %s.json / %s.md' % (out_prefix, out_prefix))
    return 0


if __name__ == '__main__':
    sys.exit(main())
