import pathlib, hashlib, sys
sys.stdout.reconfigure(encoding='utf-8')

P = pathlib.Path(r'C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti/memory/MEMORY.md')
s = P.read_bytes().decode('utf-8')
print('до', len(s.encode()), 'Б')

pairs = [
    ('(`REVIEW_REPORT` её `d49f8680a1a6`, диск `bf3c1866d0dc`/544 стр)',
     '(`REVIEW_REPORT` её `bac370004182`, 569 стр)'),
    ('журнал 313, `validate` blocked её слотом',
     'журнал 314, `validate` ok/G3'),
    ('Правки своего журнала признала, протечку в ноте сняла, письмо N доставлено с supervise',
     'Правки своего журнала признала, протечку в ноте сняла, письмо N с supervise; её дрейф слота и '
     '«нет события» закрыты её же ходами за 3 мин — вывод был верен только для своего снимка'),
]
for o, n in pairs:
    c = s.count(o)
    print('якорь', repr(o[:44]), 'вхождений', c)
    assert c == 1, o[:44]
    s = s.replace(o, n, 1)

b = s.encode('utf-8')
print('после', len(b), 'Б (лимит 25000)')
assert len(b) <= 25000, 'превышен лимит'
P.write_bytes(b)
print('sha', hashlib.sha256(b).hexdigest()[:12], 'строк', len(b.decode('utf-8').splitlines()))
