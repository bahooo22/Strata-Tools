"""Один прогон стенда ради ledger-баннера: старт -> ждём `[feature]`-строки и READY -> гасим процесс.

usage: w25_ledger_run.py --exe PATH --arg АРГУМЕНТ [--arg ...] --window 32k
                         --out-prefix PATH --repeat N [--idle-timeout СЕК]

Замеры (в отличие от бенча генерации) не трогают скорость токенов: пишутся
`first_feature_ms` (старт -> первая `[feature]`-строка) и `ready_ms` (старт -> READY/ошибка выхода).
Для задачи W25 это и есть G4-мера: правка добавляет вызов `feature()` в секцию инициализации,
поэтому проверяется, что баннер печатается целиком и что инициализация не стала медленнее.

stdout JSON-ом: одна строка на повтор (path, rc, counts, timings) + сводка по медиане.
"""
import io
import json
import os
import re
import statistics
import subprocess
import sys
import time

FEATURE = re.compile(r'^\[feature\]\s+[a-z0-9._-]+:\s+(on|off|degraded)')
READY = re.compile(r'(READY|listen|serving on|feature banner complete|session is up)', re.I)
FAIL = re.compile(r'(failed|error|abort|panic|CUDA out of memory|invalid)', re.I)


def read_lines(pipe, sink, t0, marks):
    for raw in iter(pipe.readline, ''):
        sink.write(raw)
        sink.flush()
        line = raw.rstrip('\r\n')
        if FEATURE.match(line.strip()):
            marks.setdefault('first_feature_ms', int((time.monotonic() - t0) * 1000))
            marks['feature_lines'] = marks.get('feature_lines', 0) + 1
        elif READY.search(line):
            marks.setdefault('ready_ms', int((time.monotonic() - t0) * 1000))
        elif FAIL.search(line):
            marks.setdefault('fail_line', line[:160])
            marks['fail_ms'] = int((time.monotonic() - t0) * 1000)


def one(exe, args, window, prefix, idx, idle_timeout):
    out_err = '%s.r%d.stderr.log' % (prefix, idx)
    out_out = '%s.r%d.stdout.log' % (prefix, idx)
    cmd = [exe] + args
    t0 = time.monotonic()
    marks = {'window': window, 'cmd': ' '.join(cmd), 'repeat': idx}
    with io.open(out_err, 'w', encoding='utf-8', errors='replace') as fe, \
            io.open(out_out, 'w', encoding='utf-8', errors='replace') as fo:
        try:
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace',
                                    bufsize=1, cwd=os.path.dirname(os.path.abspath(exe)))
        except OSError as exc:
            marks.update(rc=-1, error=str(exc)[:160], elapsed_ms=int((time.monotonic() - t0) * 1000))
            return marks, out_err, out_out
        deadline = t0 + idle_timeout
        while proc.poll() is None and time.monotonic() < deadline:
            if marks.get('feature_lines') and (marks.get('ready_ms') or marks.get('fail_ms')):
                break
            time.sleep(0.25)
        # дочитываем то, что уже в буфере, и глушим стенд
        for pipe, sink in ((proc.stderr, fe), (proc.stdout, fo)):
            try:
                read_lines(pipe, sink, t0, marks)
            except Exception:  # noqa: BLE001 - стенд уже убит, хвост лога не критичен
                pass
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=15)
            marks['killed'] = True
        marks.update(rc=proc.returncode, elapsed_ms=int((time.monotonic() - t0) * 1000),
                     feature_lines=marks.get('feature_lines', 0))
    return marks, out_err, out_out


def main():
    exe, args, window, prefix, repeat, idle = None, [], '32k', None, 1, 420
    todo = sys.argv[1:]
    while todo:
        flag = todo.pop(0)
        if flag == '--exe':
            exe = todo.pop(0)
        elif flag == '--arg':
            args.append(todo.pop(0))
        elif flag == '--window':
            window = todo.pop(0)
        elif flag == '--out-prefix':
            prefix = todo.pop(0)
        elif flag == '--repeat':
            repeat = int(todo.pop(0))
        elif flag == '--idle-timeout':
            idle = int(todo.pop(0))
        else:
            print('UNKNOWN FLAG %s' % flag)
            return 2
    if not exe or not prefix:
        print(__doc__)
        return 2
    runs, files = [], []
    for idx in range(1, repeat + 1):
        marks, err, out = one(exe, args, window, prefix, idx, idle)
        files.append(err)
        runs.append(marks)
        print(json.dumps({k: marks[k] for k in sorted(marks) if k != 'cmd'}, ensure_ascii=False))
        sys.stdout.flush()
    feats = [r['feature_lines'] for r in runs]
    firsts = [r['first_feature_ms'] for r in runs if r.get('first_feature_ms')]
    readys = [r['ready_ms'] for r in runs if r.get('ready_ms')]
    summary = {'exe': os.path.basename(exe), 'window': window, 'repeats': len(runs),
               'feature_lines': feats, 'feature_lines_min': min(feats),
               'median_first_feature_ms': statistics.median(firsts) if firsts else None,
               'median_ready_ms': statistics.median(readys) if readys else None,
               'spans': [r.get('elapsed_ms') for r in runs]}
    io.open('%s.runs.json' % prefix, 'w', encoding='utf-8').write(
        json.dumps({'summary': summary, 'runs': runs}, ensure_ascii=False, indent=1))
    print('SUMMARY ' + json.dumps(summary, ensure_ascii=False))
    return 0 if summary['feature_lines_min'] > 0 else 1


if __name__ == '__main__':
    sys.exit(main())
