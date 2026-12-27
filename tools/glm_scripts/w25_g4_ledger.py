"""Сверка ledger-строк запуска с реестром FEATURE-REGISTRY.json (мера приёмки G4 для W25).

usage: w25_g4_ledger.py <REGISTRY_JSON> <OUT_MD> [--log ФАЙЛ ...] [--cmd СТРОКА]

Читает stderr-логи движков (строки `[feature] <имя>: on|off|degraded - <деталь>`,
engine/src/core/feature_ledger.cpp:45) и сверяет их с реестром:
- MISSING  - запись есть в реестре, баннера нет: при запуске этот вызов `feature()` не исполняется;
- EXTRA    - баннер есть, в реестре имени нет: генератор реестра пропустил место регистрации;
- DIFF     - статус не совпал с колонкой `по умолчанию`;
- COND     - в реестре `cond`: расхождением не считается, статус сверяется глазами;
- DEGRADED - `degraded` при рычаге, которого нет в снятой команде запуска.

Без `--log` мерка только печатает, какие строки реестра должны появиться в логе, и не
выносит вердикт. Запуски движков делает человек/следующий ход: скрипт GPU не трогает.
"""
import io
import json
import os
import re
import sys

LINE = re.compile(r'^\[feature\]\s+([a-z0-9._-]+):\s+(on|off|degraded)\b(?:\s+-\s+(.*))?\s*$')
LEVER = re.compile(r'(--[a-z][\w-]*|STRATA_[A-Z0-9_]+)')
# Часть рычагов печатается не в ledger-формате: prefill/gemm.cu:2581 сообщает о W8A8-кэше строкой
# `prefill gemm: ...`. В вердикт они не входят, но терять их нельзя: прогон обязан показать, что
# маршрут включился.
AUX = re.compile(r'^(prefill gemm|q36|serve|nemotron)[^:\n]{0,40}:\s+(.+)$')


def read(path):
    return io.open(path, encoding='utf-8', errors='replace').read()


def parse_logs(paths):
    seen = {}
    order = []
    aux = []
    for path in paths:
        for num, raw in enumerate(read(path).split('\n'), 1):
            match = LINE.search(raw)
            if not match:
                auxm = AUX.match(raw.strip())
                if auxm and len(aux) < 40:
                    aux.append('%s:%d %s' % (os.path.basename(path), num, auxm.group(0)[:150]))
                continue
            name, status, detail = match.group(1), match.group(2), match.group(3) or ''
            if name not in seen:
                order.append(name)
            seen[name] = {'status': status, 'detail': detail.strip(),
                          'site': '%s:%d' % (os.path.basename(path), num)}
    return seen, order, aux


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    registry_path, out_md = sys.argv[1], sys.argv[2]
    logs, cmd = [], ''
    args = sys.argv[3:]
    while args:
        flag = args.pop(0)
        if flag == '--log':
            logs.append(args.pop(0))
        elif flag == '--cmd':
            cmd = args.pop(0)
        else:
            print('UNKNOWN FLAG %s' % flag)
            return 2
    registry = json.loads(read(registry_path))
    records = registry.get('records', [])

    printed, order, aux = parse_logs(logs) if logs else ({}, [], [])
    levers_in_cmd = set(LEVER.findall(cmd)) if cmd else set()

    missing, extra, diff, degraded, cond = [], [], [], [], []
    for rec in records:
        if not logs:
            break
        hit = printed.get(rec['name'])
        if hit is None:
            missing.append((rec['engine'], rec))
            continue
        expected = rec.get('default')
        if expected not in ('on', 'off', 'degraded'):
            cond.append((rec['engine'], rec, hit['status']))
        elif hit['status'] != expected:
            diff.append((rec['engine'], rec, hit['status'], 'реестр ждёт `%s`' % expected))
        if hit['status'] == 'degraded':
            known = set(rec.get('levers_code') or []) | set(rec.get('levers_wave') or [])
            if cmd and not (known & levers_in_cmd):
                degraded.append((rec['engine'], rec, hit['detail']))
    known_all = {r['name'] for r in records}
    for name in order:
        if name not in known_all:
            extra.append(name)

    lines = ['# G4-сверка ledger с FEATURE-REGISTRY', '',
             'Реестр: `%s` (%d записей). Логи: %s. Команда запуска: %s' % (
                 os.path.basename(registry_path), len(records),
                 ', '.join('`%s`' % os.path.basename(p) for p in logs) or 'не сняты',
                 '`%s`' % cmd if cmd else 'не задана'), '']
    if not logs:
        lines += ['Логи не переданы: ниже только то, что ОБЯЗАНО напечатать каждый движок при',
                  'старте без флагов и env. Вердикт по этому прогону не выносится.', '']
    lines += ['| движок | ledger | ждём | в логе | деталь лога | вердикт |',
              '| --- | --- | --- | --- | --- | --- |']
    for rec in records:
        hit = printed.get(rec['name'])
        verdict = ('лог не снят' if not logs else
                   'MISSING' if hit is None else
                   'DIFF' if any(r[1]['name'] == rec['name'] for r in diff) else
                   'COND' if any(r[1]['name'] == rec['name'] for r in cond) else
                   'OK')
        lines.append('| %s | `%s` | %s | %s | %s | %s |' % (
            rec['engine'], rec['name'], rec.get('default'),
            hit['status'] if hit else '—',
            (hit['detail'][:90] if hit else '—').replace('|', '\\|'), verdict))
    lines += ['', '## Находки', '',
              '- MISSING (в реестре есть, баннера нет): %s' % (
                  ', '.join('`%s`' % r['name'] for _, r in missing) or 'нет'),
              '- EXTRA (баннер есть, в реестре нет): %s' % (', '.join('`%s`' % n for n in extra) or 'нет'),
              '- DIFF (статус не совпал с ожиданием): %s' % (
                  '; '.join('`%s` лог=%s, %s' % (r['name'], got, why) for _, r, got, why in diff) or 'нет'),
              '- DEGRADED без рычага в команде: %s' % (
                  '; '.join('`%s` (%s)' % (r['name'], d[:60]) for _, r, d in degraded) or 'нет'),
              '- COND (в реестре статус предсказать нельзя, сверяется глазами): %s' % (
                  ', '.join('`%s`=%s' % (r['name'], got) for _, r, got in cond) or 'нет'), '']
    if aux:
        lines += ['', '## Строки вне ledger-формата (в вердикт не входят)', '']
        lines += ['- `%s`' % a.replace('|', '\\|') for a in aux]
        lines += ['']
    if logs:
        clean = not (missing or extra or diff or degraded)
        lines += ['## Итог', '', 'VERDICT: %s' % ('G4 LEDGER OK' if clean else 'G4 LEDGER FINDINGS'), '']
        lines += ['Строки для колонки «на прогоне»:', '', '```']
        for rec in records:
            hit = printed.get(rec['name'])
            lines.append('%s = %s' % (rec['name'], hit['status'] if hit else 'не напечатано'))
        lines += ['```', '']
    parent = os.path.dirname(os.path.abspath(out_md))
    if parent:
        os.makedirs(parent, exist_ok=True)
    io.open(out_md, 'w', encoding='utf-8').write('\n'.join(lines))
    print('RECORDS %d LOGS %d MISSING %d EXTRA %d DIFF %d DEGRADED %d COND %d AUX %d' % (
        len(records), len(logs), len(missing), len(extra), len(diff), len(degraded), len(cond), len(aux)))
    print('WROTE %s' % out_md)
    if not logs:
        return 0
    return 0 if not (missing or extra or diff or degraded) else 1


if __name__ == '__main__':
    sys.exit(main())
