"""Лаг supervise-сигналов по JSONL получателя: различает сигнал и эхо собственных чтений.

Дискриминатор сигнала (правило сверки с N, запись 356): запись роли user, блок
type==text, начинающийся после ведущих пробелов с ASCII-скобки `[` и заголовка
из четырёх точек U+76D1 U+7763 U+56DE U+8C03 + `]`, и содержащий `Turn ID: agent-message:`.
РАЗМЕР БЛОКА ПРИЗНАКОМ НЕ ЯВЛЯЕТСЯ: сигнал про сеанс `Аналитика Strata-3060ti
(new: common workspace)` = 342 знака, а про сеанс с более коротким названием = 315,
потому что в тело входит имя целевого сеанса. Раньше мера фильтровала по 342 и
теряла сигналы другого размера - дефект меры, исправлен 03.12.

ВСЕГДА-блок (иной префикс, тот же Turn ID) - эхо собственных вызовов read_chat_session
и сводок компакции: сигнал приехал одним блоком вместе с другим содержимым. Дубль
мерить по УНИКАЛЬНЫМ Turn ID, не по числу вхождений.

Запуск:
    python -X utf8 supervise_signal_lag.py --jsonl PATH [--date YYYY-MM-DD] [--all]

Без --all печатаются только сигналы; --all показывает и эхо-блоки.
"""

import argparse
import datetime
import json
import pathlib
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

# Заголовок склеивается конкатенацией, чтобы живые точки не ложились в файл меры.
SIGNAL_PREFIX = '[' + ''.join(chr(c) for c in (0x76D1, 0x7763, 0x56DE, 0x8C03)) + ']'
PAT_TURN = re.compile(r'Turn ID: agent-message:([0-9a-f]+)')
PAT_DONE = re.compile(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3})Z')


def rows(path):
    with open(path, 'rb') as handle:
        for line_no, raw in enumerate(handle, 1):
            if b'Turn ID: agent-message:' not in raw:
                continue
            try:
                rec = json.loads(raw.decode('utf-8', 'replace'))
            except Exception:
                continue
            if (rec.get('message') or {}).get('role') != 'user':
                continue
            for block in (rec.get('message') or {}).get('content') or []:
                if not (isinstance(block, dict) and block.get('type') == 'text'):
                    continue
                text = block.get('text') or ''
                turn, done = PAT_TURN.search(text), PAT_DONE.search(text)
                if not (turn and done):
                    continue
                entered = datetime.datetime.fromisoformat(
                    rec['timestamp'].replace('Z', '+00:00'))
                finished = datetime.datetime.fromisoformat(
                    done.group(1)).replace(tzinfo=datetime.timezone.utc)
                yield {
                    'line': line_no,
                    'turn': turn.group(1)[:12],
                    'entered': entered,
                    'finished': finished,
                    'lag_s': round((entered - finished).total_seconds(), 2),
                    'block_zn': len(text),
                    'is_signal': text.lstrip().startswith(SIGNAL_PREFIX),
                }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--jsonl', required=True)
    ap.add_argument('--date', default='')
    ap.add_argument('--all', action='store_true')
    a = ap.parse_args()
    day = datetime.date.fromisoformat(a.date) if a.date else None
    picked, echo_total = [], 0
    for r in rows(pathlib.Path(a.jsonl)):
        if day and r['entered'].date() != day:
            continue
        if not r['is_signal']:
            echo_total += 1
        if r['is_signal'] or a.all:
            picked.append(r)
    sig = [r for r in picked if r['is_signal']]
    echo = [r for r in picked if not r['is_signal']]
    print(f'файл: {a.jsonl}')
    print(f'дата-фильтр: {a.date or "нет"} | сигнал = блок начинается с `[` + заголовок')
    print(f'сигналов: {len(sig)} | эхо-блоков: {len(echo)}'
          + (f' (всего вне фильтра: {echo_total})' if not a.all else ''))
    for r in picked:
        print(f"  turn {r['turn']}  вход {r['entered'].isoformat()[11:23]}Z  "
              f"финиш {r['finished'].isoformat()[11:23]}Z  лаг {r['lag_s']} с  "
              f"блок {r['block_zn']} зн.  {'СИГНАЛ' if r['is_signal'] else 'ЭХО'}")
    if sig:
        lags = sorted(x['lag_s'] for x in sig)
        sizes = sorted({x['block_zn'] for x in sig})
        print(f"лаг сигналов: мин {lags[0]} с, макс {lags[-1]} с, "
              f"медиана {lags[len(lags) // 2]} с")
        print(f'размеры блоков сигналов: {sizes}')
        print(f'уникальных ходов среди сигналов: {len({x["turn"] for x in sig})} '
              f'при {len(sig)} блоках')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
