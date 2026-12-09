import pathlib, hashlib, sys
sys.stdout.reconfigure(encoding='utf-8')

MEM = pathlib.Path(r'C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti/memory/project-strata-log2md-converter.md')
CLOSURE = r'E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-03_session/log2md-g3/memory-block-closure.md'

pairs = [
    ('Событие `letter-to-N-sent` (строка 312)',
     'Событие `letter-to-N-sent` (строка 313, 01:30:12Z)'),
]

s = MEM.read_bytes().decode('utf-8')
for o, n in pairs:
    c = s.count(o)
    print('якорь', repr(o[:40]), 'вхождений', c)
    assert c == 1, o[:40]
    s = s.replace(o, n, 1)

blk = pathlib.Path(CLOSURE).read_text(encoding='utf-8').rstrip() + '\n'
head = blk.splitlines()[0]
assert s.count(head) == 0, 'блок закрытия уже внесён'
s = s.rstrip('\n') + '\n\n' + blk
b = s.encode('utf-8')
MEM.write_bytes(b)
print('память', len(b), 'Б /', len(b.decode('utf-8').splitlines()), 'строк sha', hashlib.sha256(b).hexdigest()[:12])
