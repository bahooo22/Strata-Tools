import io
import sys

P = 'docs/changelog-2026-09-30.md'
s = io.open(P, encoding='utf-8', newline='').read()

OLD = (
    "app-контейнеров подняты, `grep -E ' (ERR|FTL) \\|'` по их логам за всю жизнь = 0 у каждого; у\r\n"
    "publishing в стартовом логе только два предупреждения про DataProtection-Keys."
)

NEW = (
    "app-контейнеров подняты, `ERR`/`FTL` за текущий прогон (`docker logs --since 20m`) = 0 у каждого;\r\n"
    "у publishing в стартовом логе только два предупреждения про DataProtection-Keys.\r\n"
    "За ВСЮ жизнь контейнеров картина другая: `identity` 62, `core` 41, `aiservice` 62, `moderation` 63,\r\n"
    "`sources` 66, `botgate` 54, `analytics` 72, и только `publishing` с `workflow` — 0, потому что эти\r\n"
    "два пересобраны и их логи начаты заново. Прежние ошибки — `An error occurred using the connection\r\n"
    "to database ... on server 'tcp://postgres:5432'` из подъёмов, где сервис стартовал раньше, чем база\r\n"
    "стала healthy, к #108 они не относятся.\r\n"
    "Про сам подсчёт отдельным абзацем, потому что это мой же defect: первая версия строки была написана\r\n"
    "по grep-шаблону `' (ERR|FTL) \\|'`, а Serilog печатает уровень в квадратных скобках — `[18:10:49 ERR]`.\r\n"
    "Неверный шаблон дал ложный ноль сразу по девяти контейнерам, и я успела записать «за всю жизнь = 0»;\r\n"
    "правильный — `grep -cE ' (ERR|FTL)\\]'`. Разделение «текущий прогон / вся жизнь» обязательно: у\r\n"
    "непересобранных контейнеров логи переживают перезапуск, и ноль в них ничего не значит."
)

if OLD not in s:
    sys.exit('pattern not found')

io.open(P, 'w', encoding='utf-8', newline='').write(s.replace(OLD, NEW, 1))

d = open(P, 'rb').read()
print('CRLF', d.count(b'\r\n'), 'LF', d.count(b'\n'), 'CRCRLF', d.count(b'\r\r\n'))
