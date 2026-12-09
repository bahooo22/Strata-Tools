import json, re, difflib, io, sys

sess = r'C:/Users/eXample/.qoder/projects/C--Users-eXample-Documents-Qoder-2026-09-18-39d08d7a/39d08d7a-8b20-428a-8c82-359643d4aae7.jsonl'
file = r'E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-09-29_session/letter-102-acceptance-merged.txt'

want = io.open(file, encoding='utf-8').read().rstrip('\n')
mark = 'фикстурный тест принят'
if len(sys.argv) > 2:
    file = sys.argv[1]
    mark = sys.argv[2]
    want = io.open(file, encoding='utf-8').read().rstrip('\n')
if len(sys.argv) > 3:
    sess = sys.argv[3]
found = None
pat = re.compile('"prompt":\\s*("(?:[^"\\\\]|\\\\.)*")')

for line in io.open(sess, encoding='utf-8', errors='replace'):
    if 'send_message_to_chat_session' not in line:
        continue
    try:
        obj = json.loads(line)
    except Exception:
        continue
    s = json.dumps(obj, ensure_ascii=False)
    for m in pat.finditer(s):
        try:
            cand = json.loads(m.group(1))
        except Exception:
            continue
        if mark in cand:
            found = cand

if found is None:
    print('DELIVERED PROMPT NOT FOUND')
    sys.exit(0)

a = re.sub(r'\s+', ' ', found).strip()
b = re.sub(r'\s+', ' ', want).strip()
print('equal after ws-normalize:', a == b, 'len', len(a), len(b))
aw, bw = a.split(' '), b.split(' ')
d = [x for x in difflib.ndiff(aw, bw) if x[0] in '+-']
print('diff tokens', len(d))
for x in d[:14]:
    print(' ', ascii(x))
cjk = [c for c in found if 0x3000 <= ord(c) <= 0x30ff or 0x4e00 <= ord(c) <= 0x9fff or 0xac00 <= ord(c) <= 0xd7af]
lat = [c for c in found if 0x0400 <= ord(c) <= 0x04FF and False]
print('CJK in delivered', len(cjk))
print('glue', re.findall('[А-яЁё][A-Za-z]|[A-Za-z][А-яЁё]', found)[:6])
print('delivered lines', found.count(chr(10)) + 1, 'file lines', want.count(chr(10)) + 1)
