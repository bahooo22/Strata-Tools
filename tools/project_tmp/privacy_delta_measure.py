"""Съём: откуда снялись 2 маркера приватности при пересборке data.js (#94, перенос r27+r28+r29).

Сравнивает старый снимок каталога (страховка перед пересборкой) и живой data.js:
суммарное число маркеров и маркеры внутри content-поля записи distill_jsonl.py.
"""
import io
import re
import sys

BAK = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-04_session/log-distill-94/r27-r29-transfer/prebuild/data.js.bak"
LIVE = "C:/Projects/Strata-3060Ti/docs/data.js"
MARK = re.compile("eXample|_work_with_llm|Users")
NULL = "null"


def entry_segment(text, name):
    i = text.find('"%s"' % name)
    if i < 0:
        return None
    a = text.rfind("{", 0, i)
    b = text.find('\n{ "', i)
    return text[a:b if b > 0 else len(text)]


def field(seg, key):
    m = re.search('"%s": ' % key, seg)
    if not m:
        return None
    rest = seg[m.end():]
    if rest.startswith(NULL):
        return NULL
    if rest[0] != '"':
        return "<не строка>"
    j = 1
    while j < len(rest):
        if rest[j] == "\\":
            j += 2
            continue
        if rest[j] == '"':
            return rest[1:j]
        j += 1
    return "<не закрыто>"


def report(tag, text):
    print("%s: всего байт %d | маркеров %d" % (tag, len(text.encode("utf-8")), len(MARK.findall(text))))
    seg = entry_segment(text, "distill_jsonl.py")
    if seg is None:
        print("  запись distill_jsonl.py: ОТСУТСТВУЕТ")
        return
    inline = field(seg, "inline")
    content = field(seg, "content")
    lines = field(seg, "lines")
    size = field(seg, "bytes")
    title = field(seg, "title") or ""
    print("  запись distill_jsonl.py: inline=%s lines=%s bytes=%s" % (inline, lines, size))
    if content in (None, NULL):
        print("  content: null -> маркеров 0")
    else:
        print("  content: %d знаков | маркеров %d" % (len(content), len(MARK.findall(content))))
        for m in list(MARK.finditer(content))[:4]:
            print("    контекст: %s" % re.sub(r"\s+", " ", content[max(0, m.start() - 70):m.start() + 45]))
    print("  title: %d знаков" % len(title))


def main():
    old = io.open(BAK, encoding="utf-8", errors="replace").read()
    live = io.open(LIVE, encoding="utf-8", errors="replace").read()
    report("СТРАХОВКА (до пересборки)", old)
    report("ЖИВОЙ (после пересборки)", live)
    print("дельта маркеров по файлу: %d" % (len(MARK.findall(live)) - len(MARK.findall(old))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
