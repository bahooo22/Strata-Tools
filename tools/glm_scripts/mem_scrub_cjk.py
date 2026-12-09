"""Скраб CJK-вкраплений в Markdown-памяти по кодовым точкам: живые символы не набираются.

Запуск:
    python mem_scrub_cjk.py            # только отчёт (dry-run)
    python mem_scrub_cjk.py --apply     # запись

Ключ маппинга - кортеж кодовых точек последовательности. Неизвестная последовательность
блокирует запись: файл остаётся как есть, а находка печатается.
"""
import glob
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
CJK = re.compile('[' + chr(0x3000) + '-' + chr(0x9FFF) + ']+')
DIRS = [
    r"C:/Users/eXample/.qoder/memory",
    r"C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti/memory",
]
# 对象 = «объект» в обрывке машинного вывода; 「 = угловая скобка; 监督回调 = метка сигнала supervise.
MAP = {
    (0x5BF9, 0x8C61): '',
    (0x300C,): ' «',
    (0x76D1, 0x7763, 0x56DE, 0x8C03): 'supervise',
}
# После замены угловой скобки строка «Про  «починку»» двойным пробелом не оставляем.
CLEANUP = [('Про  «', 'Про «'), ('вердикт. ', 'вердикт.')]


def main():
    apply = '--apply' in sys.argv
    unknown = 0
    touched = 0
    for d in DIRS:
        for p in glob.glob(d + '/**/*.md', recursive=True):
            text = open(p, encoding='utf-8').read()
            seqs = CJK.findall(text)
            if not seqs:
                continue
            new = text
            for s in sorted(set(seqs), key=len, reverse=True):
                key = tuple(ord(c) for c in s)
                if key in MAP:
                    new = new.replace(s, MAP[key])
                else:
                    unknown += 1
                    print('НЕМАППИРОВАННАЯ:', p.rsplit('/', 1)[-1], [hex(c) for c in key])
            for a, b in CLEANUP:
                new = new.replace(a, b)
            hits = CJK.findall(new)
            print(('замена' if apply else 'dry-run'), p.replace('C:/Users/eXample/.qoder/', ''),
                  '| до:', len(seqs), '| после:', len(hits), [hex(ord(c)) for h in hits for c in h][:6])
            if apply and not hits and new != text:
                open(p, 'wb').write(new.encode('utf-8'))
                touched += 1
    print('файлов изменено:', touched, '| немаппированных последовательностей:', unknown,
          '| запись:', 'да' if apply else 'нет')
    return 0 if unknown == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
