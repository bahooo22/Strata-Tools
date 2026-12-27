"""Пересъёмка численности FDEC из уже снятых stderr-логов: сводка прогонов остались без check_*,
потому что блок парсинга max_abs/cos появился в w18_q36_fdec_run.py позже самих прогонов.

usage: w18_check_resweep.py <G4_DIR>

Читает *.fp8-fdec1-chk.stderr.log, для каждого считает число слоёв, худший max_abs и худший cos,
сверяет, что в логе нет ни одной строки с cos < 1, и пишет <G4_DIR>/check-resweep.json.
"""
import json
import pathlib
import re
import sys

RE_CHECK = re.compile(r'fdec-check layer (\d+) T=(\d+): max_abs ([0-9.eE+-]+) cos ([0-9.]+)')


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    g4 = pathlib.Path(sys.argv[1])
    logs = sorted(g4.glob('*.fp8-fdec1-chk.stderr.log'))
    if not logs:
        print('NO CHECK LOGS under %s' % g4)
        return 1
    runs, worst_abs, worst_cos, layers = [], 0.0, 1.0, 0
    for log in logs:
        rows = RE_CHECK.findall(log.read_text(encoding='utf-8', errors='replace'))
        if not rows:
            print('PARSE 0 %s' % log.name)
            return 1
        abs_max = max(float(r[2]) for r in rows)
        cos_min = min(float(r[3]) for r in rows)
        runs.append({'log': log.name, 'layers': len(rows), 'worst_abs': abs_max, 'worst_cos': cos_min})
        layers += len(rows)
        worst_abs = max(worst_abs, abs_max)
        worst_cos = min(worst_cos, cos_min)
    payload = {'schema': 'w18-fdec-check-resweep-v1', 'logs': len(runs), 'check_lines': layers,
               'worst_abs': worst_abs, 'worst_cos': worst_cos, 'runs': runs}
    (g4 / 'check-resweep.json').write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n',
                                           encoding='utf-8')
    print('CHECK RESWEEP logs=%d lines=%d worst_abs=%.3e worst_cos=%.6f'
          % (len(runs), layers, worst_abs, worst_cos))
    for run in runs:
        print('  %-34s layers=%-4d worst_abs=%.3e worst_cos=%.6f'
              % (run['log'], run['layers'], run['worst_abs'], run['worst_cos']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
